#!/usr/bin/env python3
"""The whole method, run on made-up worlds in which the answer for every disputed block is known.

    python3 tools/check_known_answer.py                # a few minutes; writes data/check_known_answer.txt

A world is made like this. Five of the 21 lanes the pattern never used are declared pattern lanes and given the real
retirement heights (two to the end, one each to 25,735, 21,308 and 18,015). Every block of another miner whose nonce
happens to sit in one of them while it is "in use" becomes a DISPUTED block whose answer is known: not the pattern's.
Some agreed blocks are taken off the lists and become disputed blocks whose answer is known too: the pattern's. Which
ones is decided by a rule that favors weak readings, as real disputes do: of the agreed blocks whose three ratios
multiply to less than 30, every k-th in height order; of the rest, every (100 x k)-th; k = 1, 2 or 4, or nothing planted.
Blocks really in dispute, and blocks in the really retired lanes, are left out of the world. Then everything is redone
on that world, tables, counter line and fit, and each score is compared with the truth.

Four sets of five lanes times four planting rules: 16 worlds.

What this test cannot see: (1) its "lane" blocks are blocks from outside the real lanes, so a difference between how
another miner's block reads inside a real lane and outside one stays hidden; (2) its planted blocks are ordinary agreed
blocks picked by their readings, so it says nothing about disputed blocks that differ from agreed ones in some other way.
The same blocks recur across worlds, so the worlds are not independent.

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

LASTS = (54_316, 54_316, 25_735, 21_308, 18_015)
SETS = tuple(tuple(score.NEVER_USED[i:i + 5]) for i in (0, 5, 10, 15))
RULES = (None, 4, 2, 1)
WEAK = 30.0
BANDS = (0.0, 0.01, 0.2, 0.5, 0.8, 0.99, 1.0000001)


def world(args):
    chain_path, lists_path, fake, k = args
    with btc.open_in(chain_path) as f:
        B = score.load_blocks(csv.DictReader(f))
    with btc.open_in(lists_path) as f:
        mine, gh, gb, wu = score.load_lists(csv.DictReader(f), B)
    R0 = score.run(B, mine, gh, gb, wu)
    agreed = R0["core"]
    weak = [h for h in agreed if R0["L"][h] < WEAK]
    strong = [h for h in agreed if R0["L"][h] >= WEAK]
    planted = set(weak[::k]) | set(strong[::100 * k]) if k else set()
    last = dict(zip(fake, LASTS))
    W = {}
    for h, b in B.items():
        if b["lane"] is None:                                   # outside the real lanes: kept, and in a made-up lane or not
            c = dict(b)
            if b["index"] in last:
                c["lane"], c["active"] = b["index"], h <= last[b["index"]]
            W[h] = c
        elif h in R0["coreset"]:                                # agreed: kept as it is
            W[h] = dict(b)
    keep = set(agreed) - planted
    # in this world a block in a REAL lane that is not agreed does not exist, so an other block stands for more
    score.stands_for = lambda h: (lambda n: n / (score.NONCE_VALUES - n - len(score.LANE_LAST) * score.LANE_VALUES))(score.LANE_VALUES * score.lanes_at(h))
    R = score.run(W, keep, keep, set(), keep)
    truth = {h: int(h in planted) for h in R["act"]}
    cells = []
    for lo, hi in zip(BANDS, BANDS[1:]):
        hs = [h for h in R["act"] if lo <= R["SC"][h] < hi]
        cells.append((len(hs), sum(truth[h] for h in hs), sum(R["SC"][h] for h in hs)))
    hi_ = [h for h in R["act"] if R["SC"][h] >= 0.5]
    hic = [h for h in R["act"] if R["SCC"][h] >= 0.5]
    loose = [R["cov"][i][i] > 100 or R["cov"][i][i] != R["cov"][i][i] for i in range(len(R["names"]))]   # standard error over 10
    return dict(fake=fake, k=k, planted=len(planted), disputed=len(R["act"]),
                numbers={n: None if bad else v for n, v, bad in zip(R["names"], R["theta"], loose)},
                at_half=len(hi_), other_at_half=sum(1 - truth[h] for h in hi_), claimed=sum(1 - R["SC"][h] for h in hi_),
                cautious_at_half=len(hic), other_cautious=sum(1 - truth[h] for h in hic), cells=cells)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chain", default=os.path.join(ROOT, "data", "chain_0_55000.csv.gz"))
    ap.add_argument("--lists", default=os.path.join(ROOT, "inputs", "calibration.csv"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "check_known_answer.txt"))
    a = ap.parse_args()
    jobs = [(a.chain, a.lists, fake, k) for k in RULES for fake in SETS]
    with concurrent.futures.ProcessPoolExecutor() as ex:
        res = list(ex.map(world, jobs))
    lines = []
    p = lines.append
    p("planted = agreed blocks taken off the lists (every k-th weak one, every (100 x k)-th of the rest; k below, - for none)")
    p("at 0.5+: disputed blocks scoring one half or more; other = how many of them are other miners' in truth; claimed = how many")
    p("their own scores say are; cautious: the same count for a cautious score of one half or more")
    p("n.d. = not determined by that world's blocks (standard error over 10), as tools/score.py marks it in its own report")
    p("")
    p("lanes posing as pattern lanes    k  planted  disputed   at 0.5+  other  claimed   cautious 0.5+  other   " + "   ".join(score.form_names(score.FORM)[-3:]))
    for r in res:
        p(f"{str(r['fake']):30s} {r['k'] or '-':>3}  {r['planted']:7d}  {r['disputed']:8d}  {r['at_half']:8d}  {r['other_at_half']:5d}  {r['claimed']:7.1f}  "
          f"{r['cautious_at_half']:13d}  {r['other_cautious']:5d}   " + "   ".join("   n.d." if v is None else f"{v:+7.2f}" for v in list(r["numbers"].values())[-3:]))
    p("")
    p("the planted worlds together, by band of the score: blocks, how many are the pattern's in truth, and what their scores add up to")
    p("(the same blocks recur across worlds)")
    for i, (lo, hi) in enumerate(zip(BANDS, BANDS[1:])):
        n = sum(r["cells"][i][0] for r in res if r["k"])
        t = sum(r["cells"][i][1] for r in res if r["k"])
        s = sum(r["cells"][i][2] for r in res if r["k"])
        p(f"  {lo:4.2f} to {min(hi, 1):4.2f}   {n:7,} blocks   {t:6,} the pattern's   scores add up to {s:8.1f}   true share {t / max(1, n):.3f}   mean score {s / max(1, n):.3f}")
    text = "\n".join(lines)
    print(text)
    with open(a.out, "w") as f:
        f.write(text + "\n")


if __name__ == "__main__":
    main()
