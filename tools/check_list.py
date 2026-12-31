#!/usr/bin/env python3
"""Three checks on the list that the score cannot make, because they read spending or a whole stretch of the chain.

    python3 tools/check_list.py                 # a few seconds; writes data/check_list.txt

All three are Dale Powell's, from issue #2 (https://github.com/intangiblecoins/satoshi-blocks/issues/2), where he ran
them on version 1.1.0. The variations beside each are mine. None of them feeds the score.

  1. TWO COUNTERS. From block 1,400 to 1,915 the pattern ran two extra-nonce counters side by side. A counter only
     rises, so the listed blocks of that stretch must fall onto two strictly rising lines, and a block that is not
     the pattern's should break the pair when it is put in. The stretch was chosen after looking at the data, and the
     listed blocks define the pair, so that all of them fit proves nothing about any one of them. The tests that can
     fail: the blocks that are NOT on the list, put in one at a time; and the listed blocks that Conor Grogan's main
     list lacks, put in one at a time beside the blocks it carries.
  2. THE RUN RULE, MEASURED. The rule keeps a listed block that sits on another miner's run when that run's other
     blocks were spent. How often is another miner's block itself unspent when the rest of its run was spent? Counted
     on blocks outside every lane, which the list treats as other miners'. Then the same screens are turned on the
     blocks in a lane in use that are not on the list, against what those outside blocks say chance would give.
  3. HOW MANY ARE STILL MISSING. Blocks in a lane in use, not on the list and unspent, against the number other
     miners' unspent blocks outside every lane say should be there by chance. It says how many, not which.

Python 3.9+ standard library only.
"""
import argparse
import bisect
import collections
import csv
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import btc  # noqa: E402
import build_data  # noqa: E402

STRETCH = (1_400, 1_915)       # his, chosen after looking: past 1,915 a counter starts again
WIDER = ((1_400, 1_921), (1_403, 1_921))      # six blocks further; and the stretch the README's example uses
WITHIN = 100                   # heights on either side in which a run's other blocks are counted
AT_LEAST = 3                   # the issue's screen: this many blocks with the same start height


def lines_needed(values):
    """the fewest strictly rising lines that hold every value, taken in order: the longest run that never rises"""
    tails = []
    for x in values:
        i = bisect.bisect_right(tails, -x)
        tails[i:i + 1] = [-x]
    return len(tails)


def most_on(values, k):
    """the most values that k strictly rising lines can hold between them (the first k rows of the insertion tableau)"""
    table = []
    for x in values:
        for row in table:
            i = bisect.bisect_left(row, x)
            if i == len(row):
                row.append(x)
                x = None
                break
            row[i], x = x, row[i]
        if x is not None:
            table.append([x])
    return sum(len(row) for row in table[:k])


def heights(hs):
    return ", ".join(f"{h:,}" for h in sorted(hs)) or "none"


def build(root=ROOT):
    """the text of data/check_list.txt, from the files under root"""
    def table(*parts):
        with btc.open_in(os.path.join(root, *parts)) as f:
            return {int(r["height"]): r for r in csv.DictReader(f)}
    chain, status = table("data", "chain_0_55000.csv.gz"), table("data", "coinbase_status.csv.gz")
    S, lst, cal = table("data", "scores_1_54316.csv.gz"), table("inputs", "list.csv"), table("inputs", "calibration.csv")
    H = sorted(S)
    listed = set(lst)
    en = {h: int(chain[h]["extranonce"]) for h in H}
    spent = {h for h in H if status[h]["unspent"] != "1"}
    grogan = {h for h, r in cal.items() if r["grogan"] in ("high", "med")}
    in_lane = {h for h in H if S[h]["lane_status"] == "active"}
    outside = {h for h in H if S[h]["lane_status"] == "outside"}
    other = {h for h in H if S[h]["group"] == "other"}
    assert listed <= in_lane and not other & in_lane
    lines = []
    p = lines.append

    # ── 1. two counters ─────────────────────────────────────────────────────────────────────────────────────────────────
    lo, hi = STRETCH
    stretch = [h for h in H if lo <= h <= hi]
    on = [h for h in stretch if h in listed]
    off = [h for h in stretch if h not in listed]
    base = [h for h in on if h in grogan]
    held = [h for h in on if h not in grogan]
    need = lambda hs: lines_needed([en[h] for h in sorted(hs)])   # noqa: E731
    keeps = lambda ref, hs: [h for h in hs if need(set(ref) | {h}) <= 2]   # noqa: E731
    p(f"1. TWO COUNTERS, blocks {lo:,} to {hi:,}. A line is strictly rising: two blocks with one extra nonce are on different lines.")
    p(f"  on the list: {len(on)} blocks. One rising line holds at most {most_on([en[h] for h in on], 1)}; lines needed for all: {need(on)}")
    p(f"  of them on Conor Grogan's main list: {len(base)}; lines needed: {need(base)}. The other {len(held)}, put in one at a time beside those "
      f"{len(base)}: {len(keeps(base, held))} of {len(held)} keep it at two")
    for name, ref in (("the listed blocks", on), (f"the {len(base)} alone", base)):
        ok = keeps(ref, off)
        p(f"  not on the list: {len(off)} blocks. Put in one at a time beside {name}, {len(off) - len(ok)} break the pair; keeping it at two: "
          + (", ".join(f"{h:,} ({'spent' if h in spent else 'unspent'}, {'in a lane in use' if h in in_lane else 'not in a lane in use'})" for h in ok) or "none"))
    dis_on = [h for h in on if S[h]["group"] == "disputed"]
    dis_off = [h for h in off if S[h]["group"] == "disputed"]
    oth_off = [h for h in off if S[h]["group"] == "other"]
    low = min(dis_on, key=lambda h: (float(S[h]["score"]), h))
    top = max(dis_off, key=lambda h: (float(S[h]["score"]), -h))
    top_o = max(oth_off, key=lambda h: (float(S[h]["as_if_disputed"]), -h))
    p(f"  against the score, which reads only a block's nearest neighbors: the {len(dis_on)} listed blocks in dispute score {float(S[low]['score']):.3f} "
      f"or more (lowest: {low:,}); the {len(dis_off)} unlisted blocks in a lane score {float(S[top]['score']):.3f} or less (highest: {top:,}); "
      f"the {len(oth_off)} other blocks would score {float(S[top_o]['as_if_disputed']):.3f} or less (highest: {top_o:,})")
    miss = [h for h in on if S[h]["counter_fit"] == "0"]
    p(f"  listed blocks the score's own counter reading counts as a miss: {len(miss)} ({heights(miss)}); in dispute among them: "
      + (", ".join(f"{h:,} (score {float(S[h]['score']):.3f})" for h in miss if S[h]["group"] == "disputed") or "none"))
    for a, b in WIDER:
        w = [h for h in H if a <= h <= b and h in listed]
        g = [h for h in w if h in grogan]
        p(f"  the stretch {a:,} to {b:,}: {len(w)} listed blocks need {need(w)} lines, and two hold {most_on([en[h] for h in w], 2)} of them; "
          f"the {len(g)} on Conor Grogan's main list need {need(g)}")

    # ── 2. the run rule, measured ───────────────────────────────────────────────────────────────────────────────────────
    def by_start(pool):
        d = collections.defaultdict(list)
        for h in pool:
            d[S[h]["start_height"]].append(h)
        return {h: [x for x in d[S[h]["start_height"]] if x != h and abs(x - h) <= WITHIN] for h in H}
    off_list, others = by_start(set(H) - listed), by_start(other)
    fits = {h for h in H if S[h]["counter_fit"] == "1"}
    flagged = {h for h in H if build_data.is_on_run(S[h])}
    screens = (
        (f"{AT_LEAST} or more blocks off the list share its start height within {WITHIN}, all spent (the issue's screen)",
         {h for h in H if len(off_list[h]) >= AT_LEAST and not set(off_list[h]) - spent}),
        ("on a run by the rule's own test, every other block of the run spent",
         {h for h in flagged if others[h] and not set(others[h]) - spent}),
        ("on a run by the rule's own test, at least one other block spent (what the rule asks)",
         {h for h in flagged if set(others[h]) & spent}),
    )
    p("")
    p("2. THE RUN RULE, MEASURED on blocks outside every lane, which are treated as other miners'. A run's other blocks: the issue's")
    p(f"  screen counts every block off the list with the same start height within {WITHIN}; the rule's own test counts other blocks")
    p("  (nonce not in a lane in use) and drops them all when the match is read as two counters crossing.")
    wide = max(len(name) for name, _ in screens)
    p(f"  {'blocks outside every lane that are':{wide}s}   blocks   unspent    share   and fit the counter   unspent   start heights   with an unspent block")
    for name, passed in screens:
        c = passed & outside
        f_ = c & fits
        runs, runs_un = {S[h]["start_height"] for h in c}, {S[h]["start_height"] for h in c - spent}
        p(f"  {name:{wide}s}  {len(c):7,}   {len(c - spent):7,}   {len(c - spent) / len(c):6.2%}   {len(f_):19,}   {len(f_ - spent):7,}   "
          f"{len(runs):13,}   {len(runs_un):21,}")
    p("  The shares are per block: a run of ten spent blocks counts ten times. The last two columns count each start height once.")
    on_run = sorted(listed & flagged)
    short = [h for h in on_run if set(others[h]) - spent]
    p(f"  on the list and on a run: {len(on_run)} blocks, {len(set(on_run) - spent)} of them unspent. Every other block of the run spent: "
      f"{len(on_run) - len(short)}. Not every one: "
      + (", ".join(f"{h:,} ({len(set(others[h]) & spent)} of {len(others[h])})" for h in short) or "none"))
    weight = lambda h: 2500 * sum(1 for last in btc.LANE_LAST.values() if h <= last) / (65536 - 2500 * len(btc.LANE_LAST))   # noqa: E731
    stand = lambda hs: sum(weight(h) for h in hs)               # noqa: E731  what outside blocks stand for in the lanes in use
    p("")
    by_run = {h for h, r in lst.items() if r["basis"].startswith("run-")}
    before = listed - by_run                                    # the list before any block came onto it by this route
    start = lambda hs: {S[h]["start_height"] for h in hs}       # noqa: E731
    p("  THE SAME SCREENS TURNED ON BLOCKS IN A LANE IN USE THAT WERE NOT ON THE LIST before any block came onto it this way (the")
    p("  blocks with a run- basis count here as off it). due = what the outside blocks that pass stand for in the lanes, each for")
    p("  2500 x lanes in use / (65536 - 12500). For blocks that fit the counter and are unspent, due is that count for the outside")
    p("  blocks that pass and fit, times the unspent share in the table above; or, where some of those outside blocks are themselves")
    p("  unspent, what those stand for. at most: where none of them is unspent, the 95% bound on their unspent share,")
    p("  1 - 0.05 ^ (1 / blocks), times the larger of found and due; and the same counted by start height, since the blocks of one")
    p("  run are spent together.")
    p(f"  {'blocks in a lane in use, off the list then, that are':{wide}s}   unspent, any counter: found / due   fit the counter: found / due   "
      "fit and unspent: found / due / at most / by start height")
    for name, passed in screens:
        c, f_ = passed & outside, passed & outside & fits
        cand, cand_f = (passed & in_lane) - before, (passed & in_lane & fits) - before
        if f_ - spent:                                          # some outside block that passes and fits is unspent: count it directly
            due_un, most, most_runs = stand(f_ - spent), "    -", "    -"
        else:
            due_un = stand(f_) * len(c - spent) / len(c)
            most = f"{max(len(cand_f), stand(f_)) * (1 - 0.05 ** (1 / len(f_))):5.2f}"
            most_runs = f"{len(start(cand_f)) * (1 - 0.05 ** (1 / len(start(f_)))):5.2f}"
        p(f"  {name:{wide}s}   {len(cand - spent):26,} / {stand(c - spent):4.1f}   {len(cand_f):22,} / {stand(f_):4.1f}   "
          f"{len(cand_f - spent):22,} / {due_un:4.2f} / {most} / {most_runs}")
    profile = screens[0][1] & in_lane & fits
    fewer = {h for h in H if len(off_list[h]) >= AT_LEAST - 1 and not set(off_list[h]) - spent} & in_lane & fits
    p(f"  unspent, passing the issue's screen and fitting the counter: {heights(profile - before - spent)}. "
      f"With {AT_LEAST - 1} or more blocks in place of {AT_LEAST}: {heights(fewer - before - spent)}")
    p("  on the list with a run- basis, tested against the issue's screen and the counter: " + ("; ".join(
        f"{h:,} ({len(set(off_list[h]) & spent)} of {len(off_list[h])} blocks off the list with its start height spent, "
        f"{'unspent' if h not in spent else 'SPENT'}, counter chance {float(S[h]['counter_chance']):.1%}"
        + ("" if h in profile and h not in spent else ": DOES NOT PASS") + ")" for h in sorted(by_run)) or "none"))

    # ── 3. how many are still missing ───────────────────────────────────────────────────────────────────────────────────
    left = in_lane - listed
    p("")
    p("3. HOW MANY ARE STILL MISSING, by elimination. No score is used.")
    p(f"  in a lane in use and not on the list: {len(left):,} blocks; spent {len(left & spent):,}; unspent {len(left - spent):,}")
    p("  other miners' unspent blocks due among them by chance, each unspent comparison block standing for its share of the lanes in use:")
    p(f"  {'comparison blocks':42s}  unspent   stands for            due   left over   sd (due alone)   sd (with the comparison's own noise)")
    for name, pool, w in (("outside every lane (the issue's)", outside, weight),
                          ("every other block (the score's own)", other,
                           lambda h: (lambda n: n / (65536 - n))(2500 * sum(1 for last in btc.LANE_LAST.values() if h <= last)))):
        ws = [w(h) for h in sorted(pool - spent)]
        due = sum(ws)
        p(f"  {name:42s}  {len(ws):7,}   {'n / (65536 - 12500)' if pool is outside else 'n / (65536 - n)':19s}  {due:5.1f}   {len(left - spent) - due:9.1f}   "
          f"{math.sqrt(due):14.1f}   {math.sqrt(sum(x + x * x for x in ws)):36.1f}")
    sc = lambda hs: sum(float(S[h]["score"]) for h in hs if S[h]["score"] != "")   # noqa: E731
    p(f"  beside it, the scores of the blocks in dispute that are not on the list add up to {sc(left):.1f} pattern blocks: {sc(left - spent):.1f} "
      f"among the unspent, {sc(left & spent):.1f} among the spent")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "check_list.txt"))
    a = ap.parse_args()
    text = build()
    print(text)
    with open(a.out, "w") as f:
        f.write(text + "\n")


if __name__ == "__main__":
    main()
