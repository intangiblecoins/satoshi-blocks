#!/usr/bin/env python3
"""How far does each choice made by hand move the scores? The whole method is rerun with one thing changed at a time.

    python3 tools/check_sensitivity.py                 # a few minutes; writes data/check_sensitivity.txt

Every constant that shapes a reading or the score (the first block of constants in tools/score.py) is changed here at
least once, and so are the lists that define "agreed", the rule for who can be a run-mate, and the form of the lane count.
Not changed: the lane table, and the fit's two numerical guards, which move no score. For each run, over the blocks disputed both ways:
how many score 0.5 or more, how many enter and leave that set, how many scores move by more than 0.2, and the largest
single move. Where the same blocks are disputed, the log-likelihood of the lane count is given too: a change that fits
where the blocks are worse than the published choice does is a worse choice, by that measure and no other.

Python 3.9+ standard library only.
"""
import argparse
import concurrent.futures
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import btc  # noqa: E402
import score  # noqa: E402

E = score.ERAS
F0 = score.FORM
VARIANTS = [
    ("as published", {}, {}),
    # which lists say "agreed"
    ("agreed: Grogan's list alone", {}, dict(need=("grogan",))),
    ("agreed: mine and Grogan's", {}, dict(need=("mine", "grogan"))),
    ("agreed: Grogan's and Wicked's", {}, dict(need=("grogan", "wicked"))),
    ("agreed: mine and Wicked's", {}, dict(need=("mine", "wicked"))),
    # who can be a run-mate
    ("run-mates: any block on no list (1.1's rule)", {}, dict(mates="unlisted")),
    ("run-mates: any block not agreed", {}, dict(mates="not_agreed")),
    ("run-mates: also lane blocks first scored < 0.1", {}, dict(first_pass=0.1)),
    # the form of the lane count (tools/check_forms.py has all 20)
    ("form: one b for all three ratios", {}, dict(form=dict(F0, slopes=(("rate", "run", "counter"),)))),
    ("form: a b for each ratio", {}, dict(form=dict(F0, slopes=(("rate",), ("run",), ("counter",))))),
    ("form: one level for all periods", {}, dict(form=dict(F0, levels="one"))),
    ("form: no c", {}, dict(form=dict(F0, not_read=False))),
    # the periods
    ("periods: 4 and 5 as one", dict(ERAS=(E[0], E[1], E[2], (E[3][0], E[4][1]))), {}),
    ("periods: 2 split at 10,000", dict(ERAS=(E[0], (2_000, 10_000), (10_001, 18_015), E[2], E[3], E[4])), {}),
    ("periods: 1 ends at 1,000", dict(ERAS=((1, 1_000), (1_001, 18_015), E[2], E[3], E[4])), {}),
    ("periods: 4 and 5 split at 45,000", dict(ERAS=(E[0], E[1], E[2], (25_736, 45_000), (45_001, 54_316))), {}),
    # RATE
    ("rate: intervals cut at 30 and 90 s", dict(SHORT=30, MID=90), {}),
    ("rate: intervals cut at 120 and 300 s", dict(SHORT=120, MID=300), {}),
    ("rate: coarser cells", dict(RATE_CUTS=(6.0, 6.5, 7.0), RATE_NAMES=("lt6", "lt6.5", "lt7", "ge7")), {}),
    ("rate: finer cells", dict(RATE_CUTS=(5.5, 5.8, 6.0, 6.15, 6.3, 6.45, 6.6, 6.8, 7.0, 7.5),
                               RATE_NAMES=("lt5.5", "lt5.8", "lt6", "lt6.15", "lt6.3", "lt6.45", "lt6.6", "lt6.8", "lt7", "lt7.5", "ge7.5")), {}),
    # RUN
    ("run: distances 10 and 50", dict(RUN_CLOSE=10, RUN_WIDE=50), {}),
    ("run: distances 15 and 75", dict(RUN_CLOSE=15, RUN_WIDE=75), {}),
    ("run: distances 50 and 200", dict(RUN_CLOSE=50, RUN_WIDE=200), {}),
    ("run: distances 25 and 300", dict(RUN_CLOSE=25, RUN_WIDE=300), {}),
    ("run: crossing at 2 times the rate", dict(CROSS_TIMES=2), {}),
    ("run: crossing at 5 times the rate", dict(CROSS_TIMES=5), {}),
    ("run: crossing floor 0.5 MH/s", dict(CROSS_FLOOR=0.5e6), {}),
    ("run: crossing floor 2 MH/s", dict(CROSS_FLOOR=2e6), {}),
    ("run: no crossing rule", dict(CROSS_FLOOR=1e18), {}),
    # COUNTER
    ("counter: chance from 200 other blocks a side", dict(NEAR=200), {}),
    ("counter: chance from 800 other blocks a side", dict(NEAR=800), {}),
    ("counter: read within 75 heights", dict(FAR=75), {}),
    ("counter: read within 300 heights", dict(FAR=300), {}),
    ("counter: on the line at 30 to 1", dict(CERTIFY=30.0), {}),
    ("counter: on the line at 1,000 to 1", dict(CERTIFY=1000.0), {}),
    ("counter: one line block a side before 2,000", dict(K_EARLY=1), {}),
    ("counter: two line blocks a side before 2,000", dict(K_EARLY=2), {}),
    ("counter: five line blocks a side before 2,000", dict(K_EARLY=5), {}),
    ("counter: three a side up to block 1,000 only", dict(EARLY_END=1_000), {}),
    ("counter: two line blocks a side after 2,000", dict(K_LATE=2), {}),
    ("counter: restarts looked for in 2 a side", dict(VIEW=2), {}),
    ("counter: restarts looked for in 5 a side", dict(VIEW=5), {}),
    ("counter: fit rate not split by restarts", dict(BY_RESTARTS=False), {}),
    # the tables
    ("tables: 0.1 added to each cell", dict(HALF=0.1), {}),
    ("tables: 1 added to each cell", dict(HALF=1.0), {}),
]


def one(args):
    chain_path, lists_path, name, consts, kw = args
    saved = {k: getattr(score, k) for k in consts}
    try:
        for k, v in consts.items():
            setattr(score, k, v)
        with btc.open_in(chain_path) as f:
            B = score.load_blocks(csv.DictReader(f))
        with btc.open_in(lists_path) as f:
            lists = score.load_lists(csv.DictReader(f), B)
        if "first_pass" in kw:                                  # two passes: a disputed block that scores very low on the
            kw = dict(kw)                                       # first can be a run-mate on the second
            cut = kw.pop("first_pass")
            kw["mates"] = frozenset(h for h, v in score.run(B, *lists, **kw)["SC"].items() if v < cut)
        R = score.run(B, *lists, **kw)
        return name, dict(sc=R["SC"], loglik=R["loglik"], agreed=len(R["core"]), numbers=len(R["names"]))
    finally:
        for k, v in saved.items():
            setattr(score, k, v)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chain", default=os.path.join(ROOT, "data", "chain_0_55000.csv.gz"))
    ap.add_argument("--lists", default=os.path.join(ROOT, "inputs", "calibration.csv"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "check_sensitivity.txt"))
    a = ap.parse_args()
    with concurrent.futures.ProcessPoolExecutor() as ex:
        res = dict(ex.map(one, [(a.chain, a.lists, n, c, k) for n, c, k in VARIANTS]))
    base = res["as published"]
    lines = []
    p = lines.append
    p("in / out: blocks disputed both ways that enter or leave the set at 0.5 or more. log-lik: of the lane count, where the same")
    p("blocks are disputed; (numbers) is how many the form fits when that differs from the published form's.")
    p("")
    p(f"{'changed':46s} disputed  at 0.5+    in   out   moved > 0.2   largest move (block: from -> to)     log-lik")
    crossed = {}
    for name, r in res.items():
        sc = r["sc"]
        common = sorted(set(sc) & set(base["sc"]))
        ins = [h for h in common if sc[h] >= 0.5 > base["sc"][h]]
        outs = [h for h in common if base["sc"][h] >= 0.5 > sc[h]]
        for h in ins + outs:
            crossed.setdefault(h, []).append(name)
        big = max(common, key=lambda h: (abs(sc[h] - base["sc"][h]), -h))
        same = set(sc) == set(base["sc"])
        ll = f"{r['loglik']:10.2f}" + (f" ({r['numbers']})" if r["numbers"] != base["numbers"] else "") if same else "         -"
        p(f"{name:46s} {len(sc):8,}  {sum(1 for v in sc.values() if v >= 0.5):7,}  {len(ins):4d}  {len(outs):4d}  {sum(1 for h in common if abs(sc[h] - base['sc'][h]) > 0.2):12d}   "
          f"{big:6,}: {base['sc'][big]:.3f} -> {sc[big]:.3f}{'':14s} {ll}")
    p("")
    often = sorted(h for h, v in crossed.items() if len(v) >= 3)
    p(f"{len(crossed)} blocks cross 0.5 in at least one of the {len(res) - 1} changed runs; {len(often)} do in three or more:")
    for h in often:
        seen = [r["sc"][h] for r in res.values() if h in r["sc"]]
        p(f"  {h:6,}  published score {base['sc'][h]:.3f}  crosses in {len(crossed[h]):2d} runs  lowest {min(seen):.3f}  highest {max(seen):.3f}")
    text = "\n".join(lines)
    print(text)
    with open(a.out, "w") as f:
        f.write(text + "\n")


if __name__ == "__main__":
    main()
