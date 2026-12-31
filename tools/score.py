#!/usr/bin/env python3
"""Score every disputed early block for the Patoshi pattern from header and coinbase data. Spending is never read.

    python3 tools/score.py --chain data/chain_0_55000.csv.gz --lists inputs/calibration.csv \
                           --status data/coinbase_status.csv.gz --out data/scores_1_54316.csv.gz \
                           --fit data/score_fit.json --report data/score_report.txt

Three groups. The first is fixed by the chain alone; the lists decide only where the line between the other two falls.

  other       nonce NOT in a lane the pattern was still using at the block's height (outside all five lanes, or in a
              lane after it was retired). Treated as other miners' blocks, whatever any list says about them
  agreed      nonce in a lane in use, and on all three lists as read on 2026-12-30: Conor Grogan's main list, Wicked's
              updated list, and mine as it stood BEFORE that day's changes
  disputed    nonce in a lane in use, and not agreed. These are the only blocks whose answer is open, and the only ones
              that get a score

STEP 1, THREE READINGS. Each becomes a ratio. For RATE and RUN it is the share of agreed blocks that read this way over
the share of other blocks that do, counted in the block's own period, half a count added to every cell; COUNTER's two
sides are given under it. An agreed or other block's own count is taken out of every table, window and rate before it
is read.

  RATE     the nonce divided by the seconds since the parent block, read TOGETHER with the length of that interval
           (under a minute, one to two minutes, longer). A block found seconds after its parent looks fast whoever
           mined it; the same rate held over ten minutes is something no stock client of the time could do. A block
           whose clock is not after its parent's, or whose nonce is zero, has no rate and gets its own cell.
  RUN      a run-mate is an OTHER block with the same start height (height minus extra nonce), which is how the stock
           client's counter looks. A block in a lane in use is never a run-mate: two pattern blocks often share a start
           height. Read as: nearest run-mate within 25, within 100, or none. One exception: a block that implies more
           than three times the fastest rate among them within 100 (and more than 1 MH/s) cannot have come from that
           process; the match is read as two counters crossing and the block has no run-mates. Only rates held over a
           minute or more count on either side of that comparison, and where there is none to compare the run-mates stay.
  COUNTER  the extra nonce sits where the pattern's counter allows: between those of the nearest line blocks on either
           side, or past an edge when the counter restarted between them (below block 2,000 the three nearest on each
           side are used, and any pair of them in rising order may hold it). The line is the agreed blocks plus the
           disputed blocks that RATE and RUN alone put at 100 to 1 or better. How often another miner's block would fit
           is counted on up to 400 other blocks on each side, as (fits + 1) / (blocks + 2). How often a pattern block
           fits is counted on the line itself, by how many restarts are in view among the six line blocks around it
           (none, one, more). Not read, and then worth 1, unless there is a line block within 150 heights on each side.

The three ratios are calibrated on agreed blocks, and a disputed pattern block is by nature one that reads weakly, so
their plain product under-rates exactly the blocks it is for. The ratios are therefore not used at face value.

STEP 2, THE LANE COUNT. Other miners' nonces fall evenly over the nonce space. So the other blocks say how many other
miners' blocks sit in the lanes in use at every level of the readings: each other block at height h stands for
w(h) = lanes x 2500 / (65536 - lanes x 2500) of them, lanes being the number still in use at h. Whatever the lanes hold
beyond that, among blocks not agreed, are pattern blocks. Their number per other miner's lane block is given the form

    g = exp( a[period] + b_run x ln RUN + b_rate_counter x ln (RATE x COUNTER) + c x [counter not read] )
    score = g / (1 + g)

and the eight numbers are fitted so that the lanes hold as many blocks as they do: a disputed or other block at height h
is in a lane with probability w (1 + g) / (1 + w (1 + g)), and the fit maximizes the likelihood of where the disputed
and other blocks in fact are. This IS a model: it assumes that the odds follow a power of each ratio. What it does not
assume is that a disputed pattern block reads like an agreed one (that would be b = 1 and no c).

The form was picked by one rule, which does not look at spending: of the 20 forms in the family (one level or one per
period; every way of sharing a b among the three readings; with or without c), the one with the best ten-fold
cross-validated likelihood. tools/check_forms.py prints all 20.

Published for each disputed block:
  score             g / (1 + g): the share of pattern blocks among disputed blocks that read alike in the same period
  score_cautious    the same with the exponent two standard errors lower (the fit's errors only)
  score_lists_low   the lowest score the block gets when "agreed" is taken from any two of the three lists, or from
                    Conor Grogan's alone, instead of from all three: what is in dispute changes what a reading is worth.
                    A choice under which the block is itself agreed gives it no score and is left out
  score_lists_runs  how many of those four other choices leave the block in dispute, and so score it (0 to 4)
  one_neighbor      1 if the score crosses one half when the nearest line block on one side is taken away

The checks print with the tables: found against expected in bands of the score, per period and by kind of counter
reading; the other blocks' spread over the 21 lanes the pattern never used; the blocks found in each lane after it retired
against what the blocks outside every lane predict; and, when --status is given, the share of unspent rewards in each
band, which the score never reads.

Python 3.9+ standard library only.
"""
import argparse
import bisect
import collections
import csv
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import btc  # noqa: E402
from btc import LANE_LAST, LANE_SPAN, PATTERN_END  # noqa: E402

# Every constant from here to FORM shapes a reading or the score and was chosen by hand, with the data in view.
# tools/check_sensitivity.py reruns the whole method with each one changed and prints how far the scores move.
ERAS = ((1, 1_999), (2_000, 18_015), (18_016, 25_735), (25_736, 40_000), (40_001, 54_316))
NEAR = 400                 # other blocks on each side that make the local chance rate
FAR = 150                  # no line block this close on a side: the counter is not read
RATE_CUTS = (5.5, 6.0, 6.3, 6.6, 7.0)                       # log10 of hashes a second
RATE_NAMES = ("lt5.5", "lt6", "lt6.3", "lt6.6", "lt7", "ge7")
SHORT, MID = 60, 120       # seconds: under SHORT, SHORT to MID, longer
RUN_CLOSE, RUN_WIDE = 25, 100                               # the two distances of the run reading
CROSS_TIMES, CROSS_FLOOR = 3, 1e6                           # two counters crossing: over CROSS_TIMES the run's best rate, floor CROSS_FLOOR
HALF = 0.5                 # added to every cell of a table before a share is taken
EARLY_END, K_EARLY, K_LATE = 2_000, 3, 1                    # below EARLY_END the K_EARLY nearest line blocks a side are read, later K_LATE
VIEW = 3                   # line blocks on each side in which restarts are looked for
BY_RESTARTS = True         # count a pattern block's fit rate separately by restarts in view
CERTIFY = 100.0            # RATE times RUN at or above this puts a disputed block on the counter line
# the form of the lane count (tools/check_forms.py): one level per period or one for all; which ratios share a b; c or not
FORM = dict(levels="period", slopes=(("run",), ("rate", "counter")), not_read=True)
# not choices that shape a score: a fact of the lanes, the fit's two numerical guards (no score moves when they do), the
# bands the checks are printed in, and the other definitions of "agreed" behind score_lists_low
LANE_VALUES, NONCE_VALUES = 2500, 65536                    # a lane is 2,500 of the 65,536 values of the nonce's low two bytes
RIDGE, MAX_STEP = 1e-9, 5.0                                 # the fit: see lane_count
CHECK_BANDS = (0.01, 0.2, 0.5, 0.8, 0.99)                   # bands of the score for the printed checks; nothing is decided by them
OTHER_LISTS = (("grogan",), ("mine", "grogan"), ("grogan", "wicked"), ("mine", "wicked"))   # the other ways to say "agreed"
NEVER_USED = tuple(n for n in range(2 ** 32 // LANE_SPAN) if n not in LANE_LAST)   # the 21 full lanes with no pattern
OUT_COLUMNS = ["height", "group", "period", "lane", "lane_status", "extranonce", "start_height", "interval_s",
               "implied_mhs", "rate_cell", "counter", "counter_fit", "counter_chance", "counter_width", "restarts_in_view",
               "on_line", "run_mate", "run_mates_100", "run_mates_100_any_rate", "run_top_mhs", "txs", "clock_back",
               "lr_counter", "lr_run", "lr_rate", "log10_l", "stands_for", "as_if_disputed", "score", "score_cautious",
               "score_lists_low", "score_lists_runs", "one_neighbor"]


def era(h):
    return next(i for i, (a, b) in enumerate(ERAS) if a <= h <= b)


def lane_index(nonce):
    """which of the 27 nonce lanes: the nonce's four bytes as they sit in the header, read as one number"""
    return int.from_bytes(nonce.to_bytes(4, "little"), "big") // LANE_SPAN


def lanes_at(h):
    """how many lanes the pattern was still using at this height"""
    return sum(1 for last in LANE_LAST.values() if h <= last)


def stands_for(h):
    """other miners' blocks expected in the lanes in use at height h for each block found outside them"""
    n = lanes_at(h) * LANE_VALUES
    return n / (NONCE_VALUES - n)


def rate_cell(rate, dt):
    if not rate:                                              # clock not after the parent's, or a zero nonce
        return "clock"
    lg = math.log10(max(rate, 1))
    return ("short" if dt < SHORT else "mid" if dt < MID else "long") + "/" + RATE_NAMES[sum(1 for c in RATE_CUTS if lg >= c)]


def rate_cells():
    return 3 * len(RATE_NAMES) + 1


def load_blocks(chain_rows):
    """{height: block} for heights 1 to 54,316 from the chain table"""
    B = {}
    for r in chain_rows:
        h = int(r["height"])
        if h == 0 or h > PATTERN_END:
            continue
        nonce = int(r["nonce"])
        n = lane_index(nonce)
        lane = n if n in LANE_LAST else None
        B[h] = dict(h=h, t=int(r["time"]), en=int(r["extranonce"]), nonce=nonce, tx_count=int(r["tx_count"]), lane=lane,
                    index=n, active=lane is not None and h <= LANE_LAST[lane], k=h - int(r["extranonce"]))
    for h, b in B.items():
        # block 1 came five days after the genesis block, which is not a mining interval: it gets a nominal ten minutes
        dt = b["t"] - B[h - 1]["t"] if h - 1 in B else 600
        b["dt"] = dt
        b["back"] = dt < 0
        b["rate"] = b["nonce"] / dt if dt > 0 else None
        b["cell"] = rate_cell(b["rate"], dt)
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


def solve(A, y):
    """A x = y for a small symmetric positive matrix, by elimination with pivoting. Returns x"""
    n = len(y)
    M = [list(A[i]) + [y[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] for i in range(n)]


def lane_count(points, n):
    """THE LANE COUNT. points: (z, w, in_lane) for every disputed block (in_lane 1) and every other block (in_lane 0).
    z is the block's row of the exponent as pairs (index of a fitted number, what it is multiplied by); w is what an other
    block at that height stands for. Fits the n numbers theta of

        P(in a lane) = w (1 + g) / (1 + w (1 + g)),   g = exp(sum of theta[i] x z[i])

    by maximum likelihood (Fisher scoring; a large step is halved until the likelihood rises). Returns (theta, cov,
    loglik): cov is the inverse of the information matrix. Where the blocks say nothing about one of the numbers (a period
    with no pattern block to find, or no pattern block whose counter was not read), it is left where the last step put
    it and its variance comes out huge."""
    theta = [0.0] * n

    def terms(th):
        ll, grad, info = 0.0, [0.0] * n, [[0.0] * n for _ in range(n)]
        for z, w, y in points:
            eta = max(-700.0, min(700.0, sum(th[i] * zi for i, zi in z)))
            g = math.exp(eta)
            u = w * (1 + g)
            p, s = u / (1 + u), g / (1 + g)
            ll += math.log(p) if y else math.log(1 - p)
            d, v = (y - p) * s, p * (1 - p) * s * s
            for i, zi in z:
                grad[i] += d * zi
                for j, zj in z:
                    info[i][j] += v * zi * zj
        return ll, grad, info

    def steady(info):
        """a whisper of weight on every number, so that one the blocks say nothing about cannot stop the solve"""
        return [[v + (RIDGE if i == j else 0.0) for j, v in enumerate(row)] for i, row in enumerate(info)]
    ll, grad, info = terms(theta)
    for _ in range(300):
        step = solve(steady(info), grad)
        big = max(abs(s) for s in step)
        if big < 1e-10:
            break
        if big > MAX_STEP:                                      # never more than MAX_STEP at once in any number
            step = [s * MAX_STEP / big for s in step]
        t = 1.0
        while True:
            trial = [a + t * s for a, s in zip(theta, step)]
            ll2, grad2, info2 = terms(trial)
            # close to the top the likelihood cannot tell two points apart any more (it changes in its last digits), so
            # a small step is taken as it is; a large one must go uphill
            if big < 1e-3 or ll2 >= ll or t < 1e-6:
                break
            t /= 2
        gain = ll2 - ll
        theta, ll, grad, info = trial, ll2, grad2, info2
        if t < 1e-6 or (big >= MAX_STEP and gain < 1e-9):       # nothing left to gain: a number the blocks say nothing about
            break
    cov = [solve(steady(info), [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return theta, cov, ll


def form_names(form):
    """the names of the fitted numbers, in order"""
    names = [f"a{e + 1}" for e in range(len(ERAS))] if form["levels"] == "period" else ["a"]
    names += ["b_" + "_".join(g) for g in form["slopes"]]
    return names + (["c"] if form["not_read"] else [])


def form_row(form, e, ln, not_read):
    """one block's row of the exponent: e its period (0-based), ln its three log ratios by name, not_read 0 or 1"""
    nl = len(ERAS) if form["levels"] == "period" else 1
    z = [(e if nl > 1 else 0, 1.0)] + [(nl + i, sum(ln[k] for k in g)) for i, g in enumerate(form["slopes"])]
    if form["not_read"]:
        z.append((nl + len(form["slopes"]), float(not_read)))
    return tuple(z)


def run(B, mine, gh, gb, wu, mates="other", need=("mine", "grogan", "wicked"), form=None):
    """All readings and the scores under one definition of "agreed". Returns a dict: per-block features F, ratios LR,
    their product L, scores SC and SCC, the fitted numbers, the groups and the tables. Three switches measure what a
    choice costs and are not the method: mates, who can be a run-mate ("unlisted": any block on no list; "not_agreed":
    any block not agreed; a set of heights: the other blocks and those); need, the lists a block must be on to count as
    agreed; form, another form of the lane count."""
    form = form or FORM
    listed = mine | gh | gb | wu
    other = sorted(h for h, b in B.items() if not b["active"])
    otherset = set(other)
    lists = dict(mine=mine, grogan=gh, wicked=wu)
    core = sorted(h for h in set.intersection(*(lists[n] for n in need)) if B[h]["active"])
    coreset = set(core)
    act = sorted(h for h, b in B.items() if b["active"] and h not in coreset)
    other_en = [B[h]["en"] for h in other]
    byk = collections.defaultdict(list)
    also = mates if isinstance(mates, (set, frozenset)) else None
    assert also is not None or mates in ("other", "unlisted", "not_agreed"), mates
    for h in sorted(B):
        if ((h in otherset or h in also) if also is not None else (h in otherset) if mates == "other"
                else (h not in listed) if mates == "unlisted" else (h not in coreset)):
            byk[B[h]["k"]].append(h)

    # ── RUN and RATE: they do not depend on the counter line ────────────────────────────────────────────────────────────
    F = {}
    for h, b in B.items():
        m = [x for x in byk.get(b["k"], ()) if x != h]
        near = [x for x in m if abs(x - h) <= RUN_WIDE]
        top = max((B[x]["rate"] for x in near if B[x]["rate"] and B[x]["dt"] >= SHORT), default=None)   # a rate means something only over a minute or more
        crossing = (b["dt"] >= SHORT and b["rate"] is not None and top is not None
                    and b["rate"] > max(CROSS_TIMES * top, CROSS_FLOOR))
        d = min((abs(x - h) for x in near), default=None)
        F[h] = dict(mate=None if crossing else d, mates=[] if crossing else near, mates_all=near, run_top=top, cell=b["cell"],
                    mate_bin="none" if crossing or d is None else "le25" if d <= RUN_CLOSE else "le100")

    def table(key):
        t = collections.defaultdict(lambda: [collections.Counter(), collections.Counter()])
        for pop, hs in ((0, core), (1, other)):
            for h in hs:
                t[era(h)][pop][F[h][key]] += 1
        return t
    T = dict(run=table("mate_bin"), rate=table("cell"))

    def lr(name, key, cells, h):
        """agreed's share over other's share for the cell h is in, half a count added to each of the cells. An agreed or
        other block's own count is taken out first"""
        p, o = T[name][era(h)]
        v = F[h][key]

        def share(c, own):
            return (c[v] - own + HALF) / (sum(c.values()) - own + HALF * cells)
        return share(p, h in coreset) / share(o, h in otherset)
    LR = {h: dict(run=lr("run", "mate_bin", 3, h), rate=lr("rate", "cell", rate_cells(), h)) for h in B}

    # ── COUNTER, read against the line ──────────────────────────────────────────────────────────────────────────────────
    certified = sorted(h for h in act if LR[h]["run"] * LR[h]["rate"] >= CERTIFY)
    line = sorted(coreset | set(certified))
    lineset = set(line)

    def neighbors(h, k, skip=None):
        """the k nearest line blocks before and after h; h itself, and `skip`, are passed over"""
        i = bisect.bisect_left(line, h)
        prev, j = [], i - 1
        while j >= 0 and len(prev) < k:
            if line[j] != h and line[j] != skip:
                prev.append(line[j])
            j -= 1
        nxt, j = [], i
        while j < len(line) and len(nxt) < k:
            if line[j] != h and line[j] != skip:
                nxt.append(line[j])
            j += 1
        return prev[::-1], nxt

    def chance(h, iv):
        """the share of the nearest other blocks whose extra nonce the same intervals would accept"""
        i = bisect.bisect_left(other, h)
        lo, hi = max(0, i - NEAR), min(len(other), i + NEAR)
        ens = other_en[lo:hi]
        if i < len(other) and other[i] == h:                   # an other block is not its own neighbor
            ens = other_en[lo:i] + other_en[i + 1:min(len(other), i + 1 + NEAR)]
        hit = sum(1 for e in ens if any(a <= e <= b for a, b in iv))
        return (hit + 1) / (len(ens) + 2)

    def read_counter(h, skip=None):
        b = B[h]
        p3, n3 = neighbors(h, VIEW, skip)
        seq = [B[x]["en"] for x in p3 + n3]
        restarts = min(2, sum(1 for a, c in zip(seq, seq[1:]) if a > c))    # the counter falling among the line blocks around it
        k = K_EARLY if h < EARLY_END else K_LATE                # two counters ran side by side in January 2009
        prev, nxt = neighbors(h, k, skip)
        prev = [p for p in prev if h - p <= FAR]
        nxt = [n for n in nxt if n - h <= FAR]
        if not prev or not nxt:
            return dict(restarts=restarts, kind="far", fit=None, p_ch=None, width=None, prev=None, next=None)
        iv = [(B[p]["en"], B[n]["en"]) for p in prev for n in nxt if B[p]["en"] <= B[n]["en"]]
        kind = "between"
        if not iv:                                              # the counter restarted between them: past either edge
            kind, iv = "edge", [(-1, B[nxt[0]]["en"]), (B[prev[-1]]["en"], 10 ** 9)]
        return dict(restarts=restarts, kind=kind, fit=any(a <= b["en"] <= c for a, c in iv), p_ch=chance(h, iv),
                    width=min((c - a for a, c in iv if a <= b["en"] <= c), default=None) if kind == "between" else None,
                    prev=prev[-1], next=nxt[0])

    for h in B:
        F[h].update(read_counter(h))
    def cell(h, f):
        return (era(h), f["restarts"] if BY_RESTARTS else 0)
    fits = collections.defaultdict(lambda: [0, 0])               # (period, restarts in view) -> [fits, read], on the line
    for h in line:
        if F[h]["fit"] is not None:
            fits[cell(h, F[h])][0] += F[h]["fit"]
            fits[cell(h, F[h])][1] += 1

    def lr_counter(h, f):
        """f: a counter reading of h. A line block's own outcome is taken out of the fit rate first"""
        if f["fit"] is None:
            return 1.0
        n_fit, n = fits[cell(h, f)]
        if h in lineset and F[h]["fit"] is not None and cell(h, F[h]) == cell(h, f):
            n_fit, n = n_fit - F[h]["fit"], n - 1
        p_fit = (n_fit + HALF) / (n + 2 * HALF)
        return p_fit / f["p_ch"] if f["fit"] else (1 - p_fit) / (1 - f["p_ch"])
    for h in B:
        LR[h]["counter"] = lr_counter(h, F[h])
    L = {h: LR[h]["run"] * LR[h]["rate"] * LR[h]["counter"] for h in B}

    # ── THE LANE COUNT ──────────────────────────────────────────────────────────────────────────────────────────────────
    W = {h: stands_for(h) for h in B}
    names = form_names(form)

    def row(h, f=None):
        """the block's row of the exponent; f: another counter reading of h to use (None: its own)"""
        ln = dict(run=math.log(LR[h]["run"]), rate=math.log(LR[h]["rate"]),
                  counter=math.log(LR[h]["counter"] if f is None else lr_counter(h, f)))
        return form_row(form, era(h), ln, (F[h] if f is None else f)["fit"] is None)
    theta, cov, loglik = lane_count([(row(h), W[h], 1) for h in act] + [(row(h), W[h], 0) for h in other], len(names))

    def score(h, f=None, shift=0.0):
        z = row(h, f)
        eta = sum(theta[i] * zi for i, zi in z)
        if shift:
            eta -= shift * math.sqrt(max(0.0, sum(cov[i][j] * zi * zj for i, zi in z for j, zj in z)))
        return 1 / (1 + math.exp(-max(-700.0, min(700.0, eta))))
    SC = {h: score(h) for h in act}
    SCC = {h: score(h, shift=2.0) for h in act}
    WOULD = {h: score(h) for h in B}                           # what an other block would score if it were disputed: the checks need it
    ONE = {}
    for h in act:
        alt = [score(h, read_counter(h, x)) for x in (F[h]["prev"], F[h]["next"]) if x is not None]
        ONE[h] = int(any((s >= 0.5) != (SC[h] >= 0.5) for s in alt))
    exp_other = collections.Counter()
    for h in other:
        exp_other[era(h)] += W[h]
    return dict(B=B, F=F, LR=LR, L=L, SC=SC, SCC=SCC, WOULD=WOULD, ONE=ONE, theta=theta, names=names, form=form, cov=cov,
                loglik=loglik, W=W, core=core, need=tuple(need), mates=mates,
                coreset=coreset, other=other, otherset=otherset, listed=listed, act=act, line=line, lineset=lineset,
                certified=certified, n_act=collections.Counter(era(h) for h in act), exp_other=exp_other, T=T, fits=fits)


def group(R, h):
    return "agreed" if h in R["coreset"] else "other" if h in R["otherset"] else "disputed"


def score_all(B, mine, gh, gb, wu, mates="other", need=("mine", "grogan", "wicked"), form=None):
    """The published result: run() under the stated definition of "agreed", plus, for every disputed block, the lowest
    score it gets under the other definitions (OTHER_LISTS). Five runs."""
    R = run(B, mine, gh, gb, wu, mates, need, form)
    low, runs, R["alt"] = dict(R["SC"]), dict.fromkeys(R["SC"], 0), {}
    for alt in OTHER_LISTS:
        if tuple(alt) == tuple(need):
            continue
        A = run(B, mine, gh, gb, wu, mates, alt, form)
        R["alt"][alt] = A
        for h, v in A["SC"].items():                           # a block that is agreed under alt has no score there
            if h in low:
                runs[h] += 1
                if v < low[h]:
                    low[h] = v
    R["LOW"], R["RUNS"] = low, runs
    return R


def rows(R):
    """one output row per block, heights ascending"""
    B, F, LR = R["B"], R["F"], R["LR"]
    for h in sorted(B):
        b, f = B[h], F[h]
        lane = "" if b["lane"] is None else f"S{b['lane']}"
        status = "outside" if b["lane"] is None else "active" if b["active"] else "retired"
        scored = h in R["SC"]
        yield [h, group(R, h), era(h) + 1, lane, status, b["en"], b["k"], b["dt"],
               "" if b["rate"] is None else round(b["rate"] / 1e6, 3), b["cell"], f["kind"],
               "" if f["fit"] is None else int(f["fit"]), "" if f["p_ch"] is None else round(f["p_ch"], 4),
               "" if f["width"] is None else f["width"], f["restarts"], int(h in R["lineset"]),
               "" if f["mate"] is None else f["mate"], len(f["mates"]), len(f["mates_all"]),
               "" if f["run_top"] is None else round(f["run_top"] / 1e6, 3), int(b["tx_count"] > 1), int(b["back"]),
               f"{LR[h]['counter']:.6g}", f"{LR[h]['run']:.6g}", f"{LR[h]['rate']:.6g}", f"{math.log10(R['L'][h]):.6f}",
               f"{R['W'][h]:.8f}" if h in R["otherset"] else "", f"{R['WOULD'][h]:.5f}" if h in R["otherset"] else "",
               f"{R['SC'][h]:.5f}" if scored else "", f"{R['SCC'][h]:.5f}" if scored else "",
               f"{R['LOW'][h]:.5f}" if scored else "", R["RUNS"][h] if scored else "", R["ONE"][h] if scored else ""]


def fit_summary(R):
    """the fitted lane count, as written to --fit: what verify.py needs to redo every score from the score file's columns"""
    return {"form": "score = g / (1 + g); ln g = the level of the block's period + each slope times the natural log of the "
                    "product of its ratios (lr_run, lr_rate, lr_counter) + c if the counter is not read (counter = far)",
            "periods": [list(e) for e in ERAS], "levels": R["form"]["levels"], "slopes": [list(g) for g in R["form"]["slopes"]],
            "not_read": R["form"]["not_read"], "numbers": R["names"], "values": [round(x, 6) for x in R["theta"]],
            "covariance": [[round(v, 8) for v in row] for row in R["cov"]], "log_likelihood": round(R["loglik"], 3),
            "agreed_means_on": list(R["need"]), "disputed": len(R["act"]), "other": len(R["other"]), "agreed": len(R["core"])}


def bands(R, keep=lambda h: True):
    """found against expected in bands of the score: [(lo, hi, found, other blocks, others expected, its variance, sum of
    the found blocks' scores, variance of found - expected - scores)]. An other block is placed by the score it would get
    if it were disputed.

    The last figure: under the fitted model a disputed or other block that stands for w and has score s is in a lane with
    probability p = w / (w + 1 - s). In a lane it adds 1 - s to found - expected - scores, outside one it takes w away;
    that has mean 0 and variance w (1 - s). The sum over the cell's blocks leaves out that the scores were fitted to these
    same blocks, which makes the true spread smaller still."""
    lim = (0.0,) + CHECK_BANDS + (1.0000001,)
    out = []
    for lo, hi in zip(lim, lim[1:]):
        hs = [h for h in R["act"] if lo <= R["SC"][h] < hi and keep(h)]
        os_ = [h for h in R["other"] if lo <= R["WOULD"][h] < hi and keep(h)]
        ws = [R["W"][h] for h in os_]
        left = sum(R["W"][h] * (1 - R["SC"][h]) for h in hs) + sum(R["W"][h] * (1 - R["WOULD"][h]) for h in os_)
        out.append((lo, hi, len(hs), len(ws), sum(ws), sum(w * w for w in ws) + sum(ws), sum(R["SC"][h] for h in hs), left))
    return out


def report(R, spent=None, lists=None):
    """the tables behind the score, its own checks and, when spend status is given, the check the score never reads.
    lists: (mine, grogan main, wicked) as sets, for the table of what the lists know and the score does not"""
    B, F, SC, WOULD, T = R["B"], R["F"], R["SC"], R["WOULD"], R["T"]
    core, other, act, names, theta, cov = R["core"], R["other"], R["act"], R["names"], R["theta"], R["cov"]
    nb = len(ERAS)
    se = [math.sqrt(max(0.0, cov[i][i])) for i in range(len(names))]
    lines = []
    p = lines.append
    p(f"agreed {len(core):,} | other (nonce not in a lane in use) {len(other):,} | disputed (in a lane in use, not agreed) {len(act):,}")
    p(f"counter line: {len(R['line']):,} blocks = the agreed blocks + {len(R['certified'])} disputed blocks that RATE and RUN alone "
      f"put at {CERTIFY:g} to 1 or better")
    p("")
    p("READINGS. share of agreed / share of other, per period 1 to 5")
    fast = {f"{iv}/{nm}" for iv in ("short", "mid", "long") for nm in RATE_NAMES if float(nm[2:]) > 6.3 or nm == "lt6.6"}
    slow = tuple(nm for nm in RATE_NAMES if nm.startswith("lt") and float(nm[2:]) <= 6.0)
    rows_ = {"10^6.3 (2.0 MH/s) or more, a minute or longer": ("rate", lambda v: v in fast and not v.startswith("short")),
             "10^6.3 (2.0 MH/s) or more, under a minute": ("rate", lambda v: v in fast and v.startswith("short")),
             "under 1 MH/s": ("rate", lambda v: v.endswith(slow)),
             "no rate (clock not after the parent's)": ("rate", lambda v: v == "clock"),
             f"run-mate within {RUN_CLOSE}": ("run", lambda v: v == "le25"),
             f"run-mate within {RUN_WIDE}": ("run", lambda v: v != "none")}
    for nm, (key, pred) in rows_.items():
        cells = []
        for e in range(nb):
            pp, oo = T[key][e]
            cells.append(f"{sum(c for v, c in pp.items() if pred(v)) / max(1, sum(pp.values())):6.1%}/"
                         f"{sum(c for v, c in oo.items() if pred(v)) / max(1, sum(oo.values())):6.1%}")
        p(f"  {nm:46s} " + "  ".join(cells))
    for nm, pred in ((f"counter read (line within {FAR} on each side)", lambda f: f["fit"] is not None), ("counter fits", lambda f: f["fit"] is True)):
        cells = []
        for e in range(nb):
            a_, o_ = [h for h in core if era(h) == e], [h for h in other if era(h) == e]
            cells.append(f"{sum(1 for h in a_ if pred(F[h])) / max(1, len(a_)):6.1%}/{sum(1 for h in o_ if pred(F[h])) / max(1, len(o_)):6.1%}")
        p(f"  {nm:46s} " + "  ".join(cells))
    p("  line blocks that fit / line blocks read, by restarts in view (0, 1, 2 or more):")
    for e in range(nb):
        p(f"  {e + 1}  " + "   ".join(f"{k}: {R['fits'][(e, k)][0]:>6,}/{R['fits'][(e, k)][1]:<6,}" for k in range(3)))
    p("")
    p("THE LANE COUNT. ln g = level of the period + each b times the natural log of its ratios + c if the counter is not read;")
    p("  score = g / (1 + g). Fitted to where the disputed and other blocks are (maximum likelihood).")
    p("  " + "   ".join(f"{n} = {v:+.4f} ({s_:.4f})" for n, v, s_ in zip(names, theta, se) if not n.startswith("a")) + f"   log-likelihood {R['loglik']:.3f}")
    if R["form"]["levels"] == "period":
        p("  period  blocks            agreed    other  disputed  others expected (2 sd)       a (se)        pattern blocks per other miner's at even readings")
        for e, (lo, hi) in enumerate(ERAS):
            mu = R["exp_other"][e]
            p(f"  {e + 1}   {lo:>6,} to {hi:>6,}  {sum(1 for h in core if era(h) == e):7,}  {sum(1 for h in other if era(h) == e):7,}  {R['n_act'][e]:8,}  "
              f"{mu:9.1f} ({2 * math.sqrt(mu):5.1f})     {theta[e]:+7.3f} ({se[e]:.3f})   {math.exp(theta[e]):8.2f}")
    loose = [n for n, s_ in zip(names, se) if s_ > 10]
    if loose:
        p(f"  NOT DETERMINED by these blocks (standard error over 10): {', '.join(loose)}. Scores that lean on them mean little.")
    hi_ = [h for h in act if SC[h] >= 0.5]
    if R["form"]["not_read"]:
        unread = sorted(h for h in hi_ if F[h]["fit"] is None)
        p(f"  c rests on few blocks: of the {sum(1 for h in act if F[h]['fit'] is None)} disputed blocks whose counter is not read, {len(unread)} score one half or more: {unread}")
    p(f"  {len(hi_)} disputed blocks score 0.5 or more; by their own scores {sum(1 - SC[h] for h in hi_):.1f} of them are other miners'; "
      f"{sum(R['ONE'][h] for h in act)} blocks change side of 0.5 with one neighbor taken away")
    p(f"  all {len(act):,} scores add up to {sum(SC.values()):.1f} pattern blocks; the lanes hold {len(act) - sum(R['exp_other'].values()):.1f} more disputed blocks than "
      f"the other blocks predict (2 sd {2 * math.sqrt(sum(R['W'][h] ** 2 + R['W'][h] for h in other)):.1f})")
    p("")
    apart, tested = [], [0]

    def show(title, keep=lambda h: True, tag=""):
        p(title)
        p("  score           found   other blocks   others expected (2 se)   counted share   mean score   left over (2 sd)")
        for lo, hi, n, k, mu, var, s, left in bands(R, keep):
            p(f"  {lo:4.2f} to {min(hi, 1):4.2f}  {n:6,}   {k:12,}   {mu:9.1f} ({2 * math.sqrt(var):6.1f})       {('%6.3f' % (1 - mu / n)) if n else '     -'}         {('%5.3f' % (s / n)) if n else '    -'}"
              + (f"      {n - mu - s:+7.1f} ({2 * math.sqrt(left):5.1f})" if n or k else ""))
            tested[0] += bool(n or k)
            if abs(n - mu - s) > 2 * math.sqrt(left):
                apart.append(f"{tag}, {lo:.2f} to {min(hi, 1):.2f}: {n} found, {mu:.1f} expected, the scores account for {s:.1f}")
    show("CHECK 1. does the fit give back the count? Disputed blocks found in each band of the score, against the other miners'\n"
         "  blocks expected there (each other block placed by the score it would get). counted share = 1 - expected / found.\n"
         "  left over = found - expected - the found blocks' scores, which is zero on average if the scores are right; its\n"
         "  2 sd is that of the fitted model, block by block.", tag="all")
    for e in range(nb):
        show(f"  period {e + 1}:", lambda h, e=e: era(h) == e, f"period {e + 1}")
    for nm, pred in (("counter read and fits", lambda h: F[h]["fit"] is True), ("counter read and misses", lambda h: F[h]["fit"] is False),
                     ("counter not read", lambda h: F[h]["fit"] is None)):
        show(f"  {nm}:", pred, nm)
    p(f"  of the {tested[0]} cells that hold a block (of {9 * (len(CHECK_BANDS) + 1)}), the left over is beyond its two sd in {len(apart)}"
      + (":" if apart else "") + ". The scores were fitted")
    p("  to these same blocks, so fewer than one cell in twenty would be beyond it by chance: this shows that the form bends")
    p("  enough to follow the count, not that it is right.")
    for a_ in apart:
        p("    " + a_)
    p("")
    p("CHECK 2. are other miners' nonces even? Blocks outside every lane, in each of the 21 lanes the pattern never used")
    p("  (chi-square against an even spread, 20 degrees of freedom: 31.4 is exceeded one time in 20 by chance, 45.3 one in 1,000)")
    for e in range(nb):
        c = collections.Counter(B[h]["index"] for h in other if era(h) == e and B[h]["index"] in NEVER_USED)
        n = sum(c.values())
        p(f"  {e + 1}  {n:6,} blocks, {n / len(NEVER_USED):6.1f} a lane, fewest {min(c[k] for k in NEVER_USED)}, most {max(c[k] for k in NEVER_USED)}, "
          f"chi-square {sum((c[k] - n / len(NEVER_USED)) ** 2 / (n / len(NEVER_USED)) for k in NEVER_USED):5.1f}")
    p("")
    p("CHECK 3. the count, tested on the retired lanes. If the retirement table is right, every block in a lane after it")
    p("  retired is another miner's. Blocks found there against the number the blocks outside every lane predict:")
    outside = [h for h in other if B[h]["lane"] is None]
    retired = [h for h in other if B[h]["lane"] is not None]
    per_lane = LANE_VALUES / (NONCE_VALUES - len(LANE_LAST) * LANE_VALUES)
    for ln, last in sorted(LANE_LAST.items(), key=lambda x: x[1]):
        if last < PATTERN_END:
            mu = sum(1 for h in outside if h > last) * per_lane
            p(f"  lane S{ln} after block {last:,}: found {sum(1 for h in retired if B[h]['lane'] == ln):5,}   predicted {mu:7.1f} (2 sd {2 * math.sqrt(mu):4.1f})")

    def ret(keep, title):
        ws = [(len(LANE_LAST) - lanes_at(h)) * per_lane for h in outside if keep(h)]
        return f"{title}found {sum(1 for h in retired if keep(h)):5,}   predicted {sum(ws):7.1f} (2 se {2 * math.sqrt(sum(w * w for w in ws) + sum(ws)):5.1f})"
    p("  the same by the score each would get, all three lanes; and, under 'unlisted only', leaving out on both sides every")
    p("  block carried by any list as calibrated on (mine before that day's changes and Grogan's borderline labels included):")
    for t in (0.0, 0.01, 0.05, 0.1, 0.2, 0.5, 0.9):
        p(f"  score {t:4.2f} or more: " + ret(lambda h: WOULD[h] >= t, "") + ret(lambda h: WOULD[h] >= t and h not in R["listed"], "   |   unlisted only: "))
    p("  at 0.5 or more, by period and by kind of counter reading:")
    for e in range(2, nb):
        p(f"  period {e + 1}: " + ret(lambda h, e=e: WOULD[h] >= 0.5 and era(h) == e, ""))
    for nm, pred in (("between", lambda h: F[h]["kind"] == "between"), ("edge (a restart between its neighbors)", lambda h: F[h]["kind"] == "edge"), ("not read", lambda h: F[h]["kind"] == "far")):
        p(f"  {nm}: " + ret(lambda h, pred=pred: WOULD[h] >= 0.5 and pred(h), ""))
    if lists is not None:
        mine, gh, wu = lists
        p("")
        p("CHECK 4. what the lists know and the score does not. The score is a share over ALL disputed blocks. Most disputed")
        p("  blocks with a middling or high score are on two of the three lists; the rest are on one or none. The lists are")
        p("  the three as calibrated on: mine before that day's changes, and a borderline label on Grogan's ledger does not count.")
        p("  least share = max(0, 1 - others expected / blocks on one list or none): the share of pattern blocks among those if as")
        p("  many of the other miners' blocks expected in the band as will fit are among them. A floor given the expected count,")
        p("  not an estimate. The mean score is the whole band's.")
        p("  score            on two lists" + ("  (spent)" if spent else "") + "   on one or none" + ("  (spent)" if spent else "") + "   others expected in the band (all)   mean score   least share, one or none")
        for lo, hi, n, k, mu, var, s, left in bands(R):
            hs = [h for h in act if lo <= SC[h] < hi]
            two = [h for h in hs if (h in mine) + (h in gh) + (h in wu) >= 2]
            few = [h for h in hs if h not in set(two)]
            sp = (lambda x: f"  ({sum(1 for h in x if spent[h]):5,})") if spent else (lambda x: "")
            p(f"  {lo:4.2f} to {min(hi, 1):4.2f}   {len(two):12,}{sp(two)}   {len(few):14,}{sp(few)}   {mu:22.1f}             {(s / n) if n else 0:5.3f}"
              + (f"   {max(0.0, 1 - mu / len(few)):21.2f}" if few else ""))
        p("  the same blocks scored with \"agreed\" taken from other lists. in / out: blocks disputed both ways that cross 0.5")
        p(f"  still disputed: how many of the {len(hi_)} blocks published at 0.5 or more that choice scores at all (the rest it calls agreed)")
        p("  agreed means on                  agreed  disputed   at 0.5+    in   out   moved by over 0.2   still disputed   " + "   ".join(n for n in names if not n.startswith("a")))
        for alt, A in R["alt"].items():
            common = set(A["SC"]) & set(SC)
            p(f"  {' and '.join(alt):30s} {len(A['core']):7,}  {len(A['act']):8,}  {sum(1 for v in A['SC'].values() if v >= 0.5):8,}  "
              f"{sum(1 for h in common if A['SC'][h] >= 0.5 > SC[h]):4}  {sum(1 for h in common if SC[h] >= 0.5 > A['SC'][h]):4}  {sum(1 for h in common if abs(SC[h] - A['SC'][h]) > 0.2):18}   "
              f"{sum(1 for h in hi_ if h in A['SC']):14}   "
              + "   ".join(f"{v:+7.2f}" for n, v in zip(A["names"], A["theta"]) if not n.startswith("a")))
        frail = sorted(h for h in hi_ if R["LOW"][h] < 0.5)
        p(f"  {len(frail)} of the {len(hi_)} blocks at 0.5 or more fall under 0.5 in at least one of these (score_lists_low): {frail}")
        p(f"  {sum(1 for h in hi_ if R['RUNS'][h] == len(R['alt']))} of the {len(hi_)} are scored by all {len(R['alt'])} of them, {sum(1 for h in hi_ if R['RUNS'][h] == 0)} by none (score_lists_runs): "
          "a choice that calls a block agreed does not test it")
    if spent is None:
        return "\n".join(lines)
    p("")
    p("CHECK 5. spend status is never read by the score, nor by the rule that chose its form. If a band's scores are right, its")
    p("  unspent count follows from two base rates: agreed blocks' unspent share in the same period, and the unspent share of")
    p("  other blocks in the same band (other blocks that read like the pattern are unspent more often than the rest).")
    p("  'spending says' turns the unspent count found back into a share of pattern blocks.")
    up = {e: sum(1 for h in core if era(h) == e and not spent[h]) / max(1, sum(1 for h in core if era(h) == e)) for e in range(nb)}
    p("  score           found   unspent   mean score   spending says (2 sd)   other blocks behind the base rate: unspent")
    wide = False
    for lo, hi, n, k, mu, var, s, left in bands(R):
        hs = [h for h in act if lo <= SC[h] < hi]
        oo = [h for h in other if lo <= WOULD[h] < hi]
        mark = ""
        if len(oo) < 30:                                        # too few other blocks in the band: every other block at 0.2 or more
            oo, mark, wide = [h for h in other if WOULD[h] >= CHECK_BANDS[1]], " *", True
        uo = sum(1 for h in oo if not spent[h]) / len(oo)
        un = sum(1 for h in hs if not spent[h])
        den = sum(up[era(h)] - uo for h in hs)
        pr = [SC[h] * up[era(h)] + (1 - SC[h]) * uo for h in hs]                       # each block's chance of being unspent, if its score is right
        var_u = sum(q * (1 - q) for q in pr) + sum(1 - SC[h] for h in hs) ** 2 * uo * (1 - uo) / len(oo)
        est, sd = ((un - uo * len(hs)) / den, math.sqrt(var_u) / den) if den else (float("nan"), float("nan"))
        p(f"  {lo:4.2f} to {min(hi, 1):4.2f}  {len(hs):6,}   {un:7,}     {(s / n) if n else 0:6.3f}      {est:6.3f} ({2 * sd:.3f})          {sum(1 for h in oo if not spent[h]):5,} of {len(oo):,}{mark}")
    if wide:
        p(f"  * fewer than 30 other blocks fall in this band, so the base rate is that of every other block that would score {CHECK_BANDS[1]} or more")
    p("  unspent share per period (agreed / other): " + "  ".join(
        f"{up[e]:.1%}/{sum(1 for h in other if era(h) == e and not spent[h]) / sum(1 for h in other if era(h) == e):.1%}" for e in range(nb)))
    oh = [h for h in other if WOULD[h] >= 0.5]
    so = sum(1 for h in oh if spent[h]) / max(1, len(oh))
    want = sum((1 - SC[h]) * so + SC[h] * (1 - up[era(h)]) for h in hi_)
    hi_spent = sorted(h for h in hi_ if spent[h])
    p(f"  disputed blocks at 0.5 or more whose reward has been spent: {len(hi_spent)} of {len(hi_)}; their scores predict {want:.1f} "
      f"(other blocks that would score 0.5 or more are {so:.0%} spent): {hi_spent}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chain", required=True)
    ap.add_argument("--lists", required=True)
    ap.add_argument("--status", help="coinbase_status.csv(.gz): prints the check")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", help="also write the printed tables to this file")
    ap.add_argument("--fit", help="write the fitted numbers and their covariance to this JSON file")
    ap.add_argument("--agreed", default="all", choices=("all", "grogan", "mine-grogan", "grogan-wicked", "mine-wicked"),
                    help="sensitivity: which lists a block must be on to count as agreed (default: all three)")
    ap.add_argument("--run-mates", default="other", choices=("other", "unlisted", "not_agreed"),
                    help="sensitivity: who can be a run-mate (default: other blocks only)")
    a = ap.parse_args()
    with btc.open_in(a.chain) as f:
        B = load_blocks(csv.DictReader(f))
    with btc.open_in(a.lists) as f:
        mine, gh, gb, wu = load_lists(csv.DictReader(f), B)
    need = ("mine", "grogan", "wicked") if a.agreed == "all" else tuple(a.agreed.split("-"))
    R = score_all(B, mine, gh, gb, wu, a.run_mates, need)
    with btc.open_out(a.out) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(OUT_COLUMNS)
        w.writerows(rows(R))
    spent = None
    if a.status:
        with btc.open_in(a.status) as f:
            spent = {int(r["height"]): r["unspent"] != "1" for r in csv.DictReader(f)}
    text = report(R, spent, (mine, gh, wu))
    print(text)
    if a.report:
        with open(a.report, "w") as f:
            f.write(text + "\n")
    if a.fit:
        with open(a.fit, "w") as f:
            f.write(json.dumps(fit_summary(R), indent=1) + "\n")


if __name__ == "__main__":
    main()
