#!/usr/bin/env python3
"""Score every early block for the Patoshi pattern from header and coinbase data alone. Spending is never an input.

    python3 tools/score.py --chain data/chain_0_55000.csv.gz --lists inputs/calibration.csv \
                           --status data/coinbase_status.csv.gz --out data/scores_1_54316.csv.gz

Every block from 1 to 54,316 gets the same readings. Each reading is calibrated on two populations the reading did not
help to choose:

  agreed   the blocks that three lists carried on 2026-12-30 (mine, Conor Grogan's main list, Wicked's updated list),
           each read leave-one-out: its own extra nonce is never one of the neighbors it is judged against
  other    the blocks on no list whose nonce is outside every Patoshi lane: other miners' by construction

  COUNTER  the extra nonce sits where the pattern's counter allows: between the nearest agreed blocks on either side, or
           past an edge when the counter restarted between them. The chance rate is local: the share of the 400 nearest
           "other" blocks on each side whose extra nonce would have been accepted by the same interval. It is not read
           where no agreed block is within 150 heights, nor inside the restart cluster (COUNTER_NOT_READ).
  RUN      a run-mate is a block on no list with the same start height (height minus extra nonce), which is how the
           stock client's counter looks. One process has one start height and one hash rate, so a run whose blocks never
           imply more than a third of this block's rate (floor 1 MH/s) cannot have produced it: that match is two
           counters crossing and is not counted. The reading is binned together with the SIZE of the extra nonce
           (20 or less, 21 to 100, over 100): a small extra nonce is what a client shows just after it starts.
  RATE     the nonce divided by the seconds since the parent block: the hash rate a client that starts every block at
           nonce zero would have needed. Pattern nonces are spread over the whole range, so most pattern blocks imply a
           rate no 2009 machine had. A block whose clock is not after its parent's gets its own bin.
  TXS      the block carries transactions beside its coinbase.

Each reading becomes a likelihood ratio (agreed over other) from counts in the block's own period. They multiply onto a
prior taken from the lane densities: how many of the not-agreed blocks in an active lane must be pattern blocks for the
lanes to be as full as they are. The prior is never taken below 1% or above 95%. `score` is that product. `score_cautious` takes every reading that favors the pattern at
the upper bound of the other miners' rate, drops TXS, and uses the lower prior.

A block whose nonce is outside every lane, or in a lane after it was retired, gets its readings but no score.

The check is the spend status, which the score never sees: it is printed as a table when --status is given.

Python 3.9+ standard library only.
"""
import argparse
import bisect
import collections
import csv
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import btc  # noqa: E402
from btc import LANE_LAST, LANE_SPAN, PATTERN_END  # noqa: E402

ERAS = ((1, 1_999), (2_000, 18_015), (18_016, 25_735), (25_736, 40_000), (40_001, 54_316))
NEAR = 400                 # "other" blocks on each side that make the local chance rate
FAR = 150                  # no agreed block this close on a side: the counter says nothing
LANE_FRAC, OUT_FRAC = 2500 / 65536, 1 - 5 * 2500 / 65536
SURE = 0.9                 # a cautious score at or above this joins the counter line for the second pass
# Where the counter is NOT read. From block 26,794 to block 26,818 the pattern's counter starts again at least four times
# (243 at block 26,793, then 19 at 26,796, 12 at 26,798, 14 at 26,815 and 6 at 26,819), so the two line blocks that
# bracket this stretch say nothing about a block inside it. Block 26,819, the first block after the last restart, is read
# as usual. (Until version 1.1 these blocks were scored as counter misses: issue #1, Eli Nagar.)
COUNTER_NOT_READ = ((26_794, 26_818),)
PRIOR_FLOOR, PRIOR_CAP = 0.01, 0.95                         # the prior is never taken below 1% or above 95%: see METHODOLOGY.md
RATE_BINS = ("clock", "lt5.5", "lt6", "lt6.3", "lt6.6", "lt7", "lt7.5", "ge7.5")
OUT_COLUMNS = ["height", "group", "period", "lane", "lane_status", "extranonce", "start_height", "interval_s",
               "implied_mhs", "counter", "counter_fit", "counter_chance", "counter_width", "run_mate", "run_mates_100",
               "run_mates_100_any_rate", "run_top_mhs", "txs", "clock_back", "lr_counter", "lr_run", "lr_rate", "lr_txs",
               "prior", "score", "score_cautious", "pass1_score", "pass1_cautious"]



def era(h):
    return next(i for i, (a, b) in enumerate(ERAS) if a <= h <= b)


def rate_bin(rate):
    if not rate:                                              # clock not after the parent's, or a zero nonce
        return "clock"
    lg = math.log10(max(rate, 1))
    return ("lt5.5" if lg < 5.5 else "lt6" if lg < 6 else "lt6.3" if lg < 6.3 else "lt6.6" if lg < 6.6
            else "lt7" if lg < 7 else "lt7.5" if lg < 7.5 else "ge7.5")


def load_blocks(chain_rows):
    """{height: block} for heights 1 to 54,316 from the chain table"""
    B = {}
    for r in chain_rows:
        h = int(r["height"])
        if h == 0 or h > PATTERN_END:
            continue
        nonce = int(r["nonce"])
        n = int.from_bytes(nonce.to_bytes(4, "little"), "big") // LANE_SPAN
        lane = n if n in LANE_LAST else None
        B[h] = dict(h=h, t=int(r["time"]), en=int(r["extranonce"]), nonce=nonce, tx_count=int(r["tx_count"]), lane=lane,
                    active=lane is not None and h <= LANE_LAST[lane], k=h - int(r["extranonce"]))
    for h, b in B.items():
        # block 1 came five days after the genesis block, which is not a mining interval: it gets a nominal ten minutes
        dt = b["t"] - B[h - 1]["t"] if h - 1 in B else 600
        b["dt"] = dt
        b["back"] = dt < 0
        b["rate"] = b["nonce"] / dt if dt > 0 else None
        b["rate_bin"] = rate_bin(b["rate"])
    return B


def load_lists(rows, B):
    """(mine, grogan main, grogan borderline, wicked) as sets of heights, from inputs/calibration.csv"""
    mine, gh, gb, wu = set(), set(), set(), set()
    for r in rows:
        h = int(r["height"])
        if h not in B:
            continue
        if r["mine"] == "1":
            mine.add(h)
        if r["grogan"] in ("high", "med"):
            gh.add(h)
        elif r["grogan"] == "borderline":
            gb.add(h)
        if r["wicked"] == "1":
            wu.add(h)
    return mine, gh, gb, wu


def run(B, mine, gh, gb, wu, one_pass=False):
    """All readings and scores. Returns a dict with the per-block features F, scores SC (plain: (ratios, score)) and
    SCC (cautious), the first-pass scores, the populations and the calibration tables."""
    listed = mine | gh | gb | wu
    core = sorted(mine & gh & wu)
    coreset = set(core)
    out = sorted(h for h, b in B.items() if h not in listed and b["lane"] is None)
    out_en = [B[h]["en"] for h in out]
    byk = collections.defaultdict(list)
    for h in sorted(B):
        if h not in listed:
            byk[B[h]["k"]].append(h)
    state = dict(line=list(core))

    def neighbors(h, k):
        """the k nearest line blocks before and after h, h itself left out"""
        line = state["line"]
        i = bisect.bisect_left(line, h)
        prev = [x for x in line[max(0, i - k - 1):i] if x != h][-k:]
        j = i + 1 if i < len(line) and line[i] == h else i
        return prev, line[j:j + k]

    def accept(h):
        """the extra-nonce intervals the counter allows at h, from the line blocks around it; None when they are too far"""
        if any(a <= h <= b for a, b in COUNTER_NOT_READ):
            return None, "cluster"
        k = 3 if h < 2_000 else 1                               # two counters ran side by side in January 2009
        prev, nxt = neighbors(h, k)
        prev = [p for p in prev if h - p <= FAR]
        nxt = [n for n in nxt if n - h <= FAR]
        if not prev or not nxt:
            return None, "far"
        iv = [(B[p]["en"], B[n]["en"]) for p in prev for n in nxt if B[p]["en"] <= B[n]["en"]]
        if iv:
            return iv, "between"
        p, n = prev[-1], nxt[0]                                 # the counter restarted between them: past either edge
        return [(-1, B[n]["en"]), (B[p]["en"], 10 ** 9)], "edge"

    def chance(h, iv, cons=False):
        i = bisect.bisect_left(out, h)
        lo, hi = max(0, i - NEAR), min(len(out), i + NEAR)
        hit = sum(1 for e in out_en[lo:hi] if any(a <= e <= b for a, b in iv))
        return (hit + 3) / (hi - lo + 3) if cons else (hit + 1) / (hi - lo + 2)

    def mate(h):
        """(nearest run-mate one machine could share with h, those within 100, every run-mate within 100, the run's top rate)"""
        m = [x for x in byk.get(B[h]["k"], ()) if x != h]
        top = max((B[x]["rate"] for x in m if B[x]["rate"]), default=None)
        same = B[h]["rate"] is None or top is None or B[h]["rate"] <= max(3 * top, 1e6)
        near = [x for x in m if abs(x - h) <= 100]
        d = min((abs(x - h) for x in m), default=None) if same else None
        return d, (near if same else []), near, top

    def features(h):
        b = B[h]
        iv, kind = accept(h)
        if iv is None:
            fit, p_ch, p_ch_c, width = None, None, None, None
        else:
            fit = any(a <= b["en"] <= c for a, c in iv)
            p_ch = chance(h, iv)
            p_ch_c = chance(h, iv, True)
            width = min((c - a for a, c in iv if a <= b["en"] <= c), default=None) if kind == "between" else None
        d, near, near_all, top = mate(h)
        return dict(h=h, kind=kind, fit=fit, p_ch=p_ch, p_ch_c=p_ch_c, width=width, mate=d, mates=near,
                    mates_all=near_all, run_top=top,
                    mate_bin="le25" if d is not None and d <= 25 else "le100" if d is not None and d <= 100 else "none",
                    en_bin="en_le20" if b["en"] <= 20 else "en_le100" if b["en"] <= 100 else "en_gt100",
                    rate_bin=b["rate_bin"], txs=b["tx_count"] > 1, back=b["back"])

    # the prior: how many not-agreed blocks in an active lane the lane densities say are pattern blocks
    act = sorted(h for h, b in B.items() if b["active"] and h not in coreset)
    exp_other = collections.Counter()
    n_act = collections.Counter(era(h) for h in act)
    for h in out:
        m = sum(1 for ln, last in LANE_LAST.items() if h <= last)
        exp_other[era(h)] += m * LANE_FRAC / OUT_FRAC
    raw_prior = {e: 1 - exp_other[e] / n_act[e] for e in n_act}
    # the cautious prior: other miners' expected count two standard deviations high
    raw_prior_low = {e: 1 - (exp_other[e] + 2 * math.sqrt(exp_other[e])) / n_act[e] for e in n_act}
    prior = {e: min(PRIOR_CAP, max(PRIOR_FLOOR, v)) for e, v in raw_prior.items()}
    prior_low = {e: min(PRIOR_CAP, max(PRIOR_FLOOR, v)) for e, v in raw_prior_low.items()}

    F, SC, SCC, T = {}, {}, {}, {}

    def table(key):
        t = collections.defaultdict(lambda: [collections.Counter(), collections.Counter()])
        for pop, hs in ((0, core), (1, out)):
            for h in hs:
                t[era(h)][pop][key(F[h])] += 1
        return t

    def lr(t, e, v, nv, cons=False):
        """agreed's share over other's share for value v, half a count added to each of the nv bins. cons: a reading that
        favors the pattern is taken with other's share at its upper bound (three more than counted: the rule of three
        for a count of zero) and agreed's as counted; a reading against the pattern is taken at face value either way"""
        p, o = t[e]
        plain = ((p[v] + 0.5) / (sum(p.values()) + 0.5 * nv)) / ((o[v] + 0.5) / (sum(o.values()) + 0.5 * nv))
        if not cons or plain <= 1:
            return plain
        return max(1.0, (max(p[v], 0.5) / sum(p.values())) / ((o[v] + 3) / (sum(o.values()) + 3)))

    def lr_counter(f, e, cons=False):
        """agreed's side is the agreed blocks' own leave-one-out fit rate in the period; other's is the local chance"""
        if f["fit"] is None:
            return 1.0
        p = T["fit"][e][0]
        n_fit = sum(c for (kind, fit), c in p.items() if fit)
        n_all = sum(c for (kind, fit), c in p.items() if fit is not None)
        p_fit = (n_fit + 0.5) / (n_all + 1)
        if f["fit"]:
            return max(1.0, p_fit / f["p_ch_c"]) if cons else p_fit / f["p_ch"]
        return (1 - p_fit) / (1 - f["p_ch"])

    def score(h, cons=False):
        f, e = F[h], era(h)
        L = dict(counter=lr_counter(f, e, cons), run=lr(T["mate"], e, (f["mate_bin"], f["en_bin"]), 9, cons),
                 rate=lr(T["rate"], e, f["rate_bin"], 8, cons),
                 txs=1.0 if cons else lr(T["txs"], e, f["txs"], 2))
        pr = min(prior[e], prior_low[e]) if cons else prior[e]
        odds = pr / (1 - pr)
        for v in L.values():
            odds *= v
        return L, odds / (1 + odds)

    def build(line):
        """every reading, calibration table and score, with the counter read against `line`"""
        state["line"] = sorted(line)
        F.clear()
        F.update({h: features(h) for h in B})
        T["mate"] = table(lambda f: (f["mate_bin"], f["en_bin"]))
        T["rate"] = table(lambda f: f["rate_bin"])
        T["txs"] = table(lambda f: f["txs"])
        T["back"] = table(lambda f: f["back"])
        T["fit"] = table(lambda f: (f["kind"], f["fit"]))
        SC.clear()
        SC.update({h: score(h) for h in act + core})
        SCC.clear()
        SCC.update({h: score(h, True)[1] for h in act + core})

    build(core)
    pass1 = {h: (SC[h][1], SCC[h]) for h in SC}
    # pass 2: these join the line the counter is read against. A block inside the restart cluster never does: its own
    # counter was not read, so it is not used to read anyone else's
    sure = sorted(h for h in act if SCC[h] >= SURE and not any(a <= h <= b for a, b in COUNTER_NOT_READ))
    if not one_pass:
        build(coreset | set(sure))
    return dict(B=B, F=F, SC=SC, SCC=SCC, pass1=pass1, sure=sure, core=core, coreset=coreset, out=out, outset=set(out),
                listed=listed, act=act, prior=prior, prior_low=prior_low, raw_prior=raw_prior, raw_prior_low=raw_prior_low,
                exp_other=exp_other, n_act=n_act, T=T,
                line=list(state["line"]))


def group(R, h):
    return "agreed" if h in R["coreset"] else "listed" if h in R["listed"] else "other" if h in R["outset"] else "unlisted"


def rows(R):
    """one output row per block, heights ascending"""
    B, F, SC, SCC = R["B"], R["F"], R["SC"], R["SCC"]
    for h in sorted(B):
        b, f = B[h], F[h]
        lane = "" if b["lane"] is None else f"S{b['lane']}"
        status = "outside" if b["lane"] is None else "active" if b["active"] else "retired"
        scored = h in SC
        L = SC[h][0] if scored else None
        yield [h, group(R, h), era(h) + 1, lane, status, b["en"], b["k"], b["dt"],
               "" if b["rate"] is None else round(b["rate"] / 1e6, 3), f["kind"],
               "" if f["fit"] is None else int(f["fit"]), "" if f["p_ch"] is None else round(f["p_ch"], 4),
               "" if f["width"] is None else f["width"], "" if f["mate"] is None else f["mate"], len(f["mates"]),
               len(f["mates_all"]), "" if f["run_top"] is None else round(f["run_top"] / 1e6, 3), int(f["txs"]),
               int(f["back"]),
               *([round(L[k], 4) for k in ("counter", "run", "rate", "txs")] if scored else ["", "", "", ""]),
               round(R["prior"][era(h)], 4) if scored else "",
               round(SC[h][1], 5) if scored else "", round(SCC[h], 5) if scored else "",
               round(R["pass1"][h][0], 5) if scored else "", round(R["pass1"][h][1], 5) if scored else ""]


def report(R, spent=None):
    """the calibration tables and, when spend status is given, the check"""
    B, SC, SCC, T = R["B"], R["SC"], R["SCC"], R["T"]
    core, out, act = R["core"], R["out"], R["act"]
    lines = []
    p = lines.append
    p(f"counter read against {len(R['line']):,} blocks: {len(core):,} agreed + {len(R['line']) - len(core)} that the first "
      f"pass scored {SURE} or more (cautious)")
    p(f"agreed {len(core):,} | other (no list, outside every lane) {len(out):,} | not-agreed blocks in an active lane {len(act):,}")
    p("")
    p("PERIODS. prior = the share of not-agreed active-lane blocks that the lane densities say are pattern blocks,")
    p(f"         never taken below {PRIOR_FLOOR} or above {PRIOR_CAP} (\"as computed\" is the value before that floor)")
    for e, (a, b_) in enumerate(ERAS):
        p(f"  {e + 1}  blocks {a:>6,} to {b_:>6,}   not-agreed in an active lane {R['n_act'][e]:5d}   "
          f"expected from other miners {R['exp_other'][e]:7.1f}   prior {R['prior'][e]:.3f} (as computed {R['raw_prior'][e]:+.3f})   "
          f"cautious {min(R['prior'][e], R['prior_low'][e]):.3f} (as computed {R['raw_prior_low'][e]:+.3f})")
    p("")
    p("THE RUN READING is binned with the size of the extra nonce. For a block with NO run-mate, agreed's share over other's:")
    for e in range(len(ERAS)):
        pp, oo = T["mate"][e]

        def ratio(v):
            return ((pp[v] + 0.5) / (sum(pp.values()) + 4.5)) / ((oo[v] + 0.5) / (sum(oo.values()) + 4.5))
        p(f"  {e + 1}  extra nonce 20 or less x{ratio(('none', 'en_le20')):.2f}   21 to 100 x{ratio(('none', 'en_le100')):.2f}   "
          f"over 100 x{ratio(('none', 'en_gt100')):.2f}")
    p("")
    p("CALIBRATION. share of agreed / share of other, per period 1 to 5")
    names = {"counter fits (leave-one-out)": ("fit", lambda v: v[1] is True),
             "counter judged (a neighbor within 150)": ("fit", lambda v: v[1] is not None),
             "run-mate within 25": ("mate", lambda v: v[0] == "le25"),
             "run-mate within 100": ("mate", lambda v: v[0] != "none"),
             "carries transactions": ("txs", lambda v: v),
             "clock behind the parent's": ("back", lambda v: v),
             "implied rate 4 MH/s or more": ("rate", lambda v: v in ("lt7", "lt7.5", "ge7.5")),
             "implied rate 10 MH/s or more": ("rate", lambda v: v in ("lt7.5", "ge7.5")),
             "implied rate below 1 MH/s": ("rate", lambda v: v in ("lt5.5", "lt6"))}
    for nm, (key, pred) in names.items():
        cells = []
        for e in range(len(ERAS)):
            pp, oo = T[key][e]
            cells.append(f"{sum(c for v, c in pp.items() if pred(v)) / max(1, sum(pp.values())):6.1%}/"
                         f"{sum(c for v, c in oo.items() if pred(v)) / max(1, sum(oo.values())):6.1%}")
        p(f"  {nm:40s} " + "  ".join(cells))
    if spent is None:
        return "\n".join(lines)
    bins = ((0, .01), (.01, .1), (.1, .5), (.5, .9), (.9, .99), (.99, 1.01))
    p("")
    p("THE CHECK. spend status was never an input. Not-agreed blocks in an active lane, by score:")
    for lo, hi in bins:
        hs = [h for h in act if lo <= SC[h][1] < hi]
        un = sum(1 for h in hs if not spent[h])
        p(f"  score    {lo:4.2f} to {min(hi, 1):4.2f}: {len(hs):5d} blocks, unspent {un:5d} ({un / max(1, len(hs)):6.1%})")
    p("  the same blocks by the cautious score:")
    for lo, hi in bins:
        hs = [h for h in act if lo <= SCC[h] < hi]
        un = sum(1 for h in hs if not spent[h])
        p(f"  cautious {lo:4.2f} to {min(hi, 1):4.2f}: {len(hs):5d} blocks, unspent {un:5d} ({un / max(1, len(hs)):6.1%})")
    p("  the agreed blocks, scored the same way (leave-one-out):")
    for lo, hi in bins:
        hs = [h for h in core if lo <= SC[h][1] < hi]
        un = sum(1 for h in hs if not spent[h])
        p(f"  score    {lo:4.2f} to {min(hi, 1):4.2f}: {len(hs):5d} blocks, unspent {un:5d} ({un / max(1, len(hs)):6.1%})")
    p("  base rate: other miners' blocks unspent, per period:")
    for e, (a, b_) in enumerate(ERAS):
        hs = [h for h in out if a <= h <= b_]
        p(f"  {e + 1}  blocks {a:>6,} to {b_:>6,}: {sum(1 for h in hs if not spent[h]) / max(1, len(hs)):6.1%} of {len(hs):,}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chain", required=True)
    ap.add_argument("--lists", required=True)
    ap.add_argument("--status", help="coinbase_status.csv(.gz): prints the check")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", help="also write the printed tables to this file")
    ap.add_argument("--one-pass", action="store_true", help="skip the second pass (for comparison)")
    ap.add_argument("--drop-wicked", action="store_true",
                    help="sensitivity: calibrate on two lists (mine and Grogan's main list) instead of three")
    a = ap.parse_args()
    with btc.open_in(a.chain) as f:
        B = load_blocks(csv.DictReader(f))
    with btc.open_in(a.lists) as f:
        mine, gh, gb, wu = load_lists(csv.DictReader(f), B)
    if a.drop_wicked:
        wu = mine & gh                                          # agreed = mine and Grogan's; his list alone names nothing
    R = run(B, mine, gh, gb, wu, a.one_pass)
    with btc.open_out(a.out) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(OUT_COLUMNS)
        w.writerows(rows(R))
    spent = None
    if a.status:
        with btc.open_in(a.status) as f:
            spent = {int(r["height"]): r["unspent"] != "1" for r in csv.DictReader(f)}
    text = report(R, spent)
    print(text)
    if a.report:
        with open(a.report, "w") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    main()
