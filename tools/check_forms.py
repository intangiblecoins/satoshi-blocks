#!/usr/bin/env python3
"""Which form should the lane count have? Every form in one family is fitted and judged WITHOUT spending.

    python3 tools/check_forms.py                       # under a minute on eight cores; writes data/check_forms.txt

The family, 20 forms:
  level     one for all periods, or one for each period
  slopes    every way of sharing a b among the three ratios (RATE, RUN, COUNTER): one b; one each; or one of the three
            apart and the other two together
  c         with or without the term for a counter that was not read
The rule: the form with the best ten-fold cross-validated likelihood is the one tools/score.py uses. The blocks are put in
height order and every tenth goes to the same fold; each fold is predicted from a fit on the other nine. The likelihood is
that of where the disputed and other blocks are (in a lane in use or not), as in tools/score.py.

Spending is not part of the rule. What it says of the six best forms is printed afterwards, as the check it is.

Python 3.9+ standard library only.
"""
import argparse
import concurrent.futures
import csv
import itertools
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import btc  # noqa: E402
import score  # noqa: E402

FOLDS = 10
SHARING = {"one b": (("rate", "run", "counter"),), "run apart": (("run",), ("rate", "counter")),
           "rate apart": (("rate",), ("run", "counter")), "counter apart": (("counter",), ("rate", "run")),
           "a b each": (("rate",), ("run",), ("counter",))}


def family():
    for levels, (name, slopes), c in itertools.product(("period", "one"), SHARING.items(), (True, False)):
        yield (f"{'a level per period' if levels == 'period' else 'one level'}; {name}; {'c' if c else 'no c'}",
               dict(levels=levels, slopes=slopes, not_read=c))


def loglik(points, theta):
    ll = 0.0
    for z, w, y in points:
        g = math.exp(max(-700.0, min(700.0, sum(theta[i] * zi for i, zi in z))))
        u = w * (1 + g)
        ll += math.log(u / (1 + u)) if y else -math.log(1 + u)
    return ll


def one(args):
    """fit one form on all blocks and on each nine tenths; blocks: (period, log ratios, not_read, w, in_lane) in height order"""
    name, form, blocks = args
    n = len(score.form_names(form))
    pts = [(score.form_row(form, e, ln, far), w, y) for e, ln, far, w, y in blocks]
    theta, cov, ll = score.lane_count(pts, n)
    cv = [loglik(pts[k::FOLDS], score.lane_count([p for i, p in enumerate(pts) if i % FOLDS != k], n)[0]) for k in range(FOLDS)]
    scores = [1 / (1 + math.exp(-max(-700.0, min(700.0, sum(theta[i] * zi for i, zi in z))))) for z, w, y in pts]
    return name, n, ll, cv, theta, scores


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chain", default=os.path.join(ROOT, "data", "chain_0_55000.csv.gz"))
    ap.add_argument("--lists", default=os.path.join(ROOT, "inputs", "calibration.csv"))
    ap.add_argument("--status", default=os.path.join(ROOT, "data", "coinbase_status.csv.gz"),
                    help="coinbase_status.csv(.gz), for the lines on spending printed after the choice")
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "check_forms.txt"))
    a = ap.parse_args()
    with btc.open_in(a.chain) as f:
        B = score.load_blocks(csv.DictReader(f))
    with btc.open_in(a.lists) as f:
        lists = score.load_lists(csv.DictReader(f), B)
    R = score.run(B, *lists)
    heights = sorted(R["act"] + R["other"])
    act = set(R["act"])
    blocks = [(score.era(h), {k: math.log(R["LR"][h][k]) for k in ("rate", "run", "counter")}, R["F"][h]["fit"] is None,
               R["W"][h], int(h in act)) for h in heights]
    with concurrent.futures.ProcessPoolExecutor() as ex:
        res = list(ex.map(one, [(name, form, blocks) for name, form in family()]))
    res.sort(key=lambda r: -sum(r[3]))
    best = res[0]
    used = next(r for r in res if dict(family())[r[0]] == score.FORM)
    lines = []
    p = lines.append
    p(f"{len(heights):,} blocks: {len(act):,} disputed and {len(heights) - len(act):,} other. Ten folds, every tenth block in height order.")
    p("gap = cross-validated log-likelihood minus the best form's; (se) = the standard error of that gap over the ten folds")
    p("")
    p(f"{'form':46s} numbers   log-likelihood       AIC       BIC   cross-validated      gap (se)     blocks in / out of 0.5 against the form in use")
    for name, n, ll, cv, theta, sc in res:
        d = [x - y for x, y in zip(cv, best[3])]
        m = sum(d) / FOLDS
        se = math.sqrt(sum((x - m) ** 2 for x in d) / (FOLDS - 1) * FOLDS)
        ins = sum(1 for s, u, (e, ln, far, w, y) in zip(sc, used[5], blocks) if y and s >= 0.5 > u)
        outs = sum(1 for s, u, (e, ln, far, w, y) in zip(sc, used[5], blocks) if y and u >= 0.5 > s)
        p(f"{name:46s} {n:7d}   {ll:14.2f}  {2 * n - 2 * ll:8.1f}  {n * math.log(len(heights)) - 2 * ll:8.1f}   {sum(cv):15.2f}   {sum(d):7.2f} ({se:4.2f})   {ins:4d} / {outs:<4d}"
          + ("   <- the form in use" if name == used[0] else ""))
    p("")
    p(f"best by the rule: {best[0]}")
    p(f"in use by tools/score.py: {used[0]}" + ("" if used[0] == best[0] else "   *** NOT the best by the rule ***"))
    p("fitted, form in use: " + "   ".join(f"{k} = {v:+.4f}" for k, v in zip(score.form_names(score.FORM), used[4])))
    # spending is read here, after the forms are ranked and the winner named, and nowhere above
    with btc.open_in(a.status) as f:
        spent = {int(r["height"]): r["unspent"] != "1" for r in csv.DictReader(f)}
    agreed_spent = {e: sum(1 for h in R["core"] if score.era(h) == e and spent[h]) / max(1, sum(1 for h in R["core"] if score.era(h) == e))
                    for e in range(len(score.ERAS))}
    p("")
    p("SPENDING, which played no part in the rule. Disputed blocks at 0.5 or more under each of the six best forms: how many,")
    p("how many of them are spent, and how many spent ones their own scores predict: for each block, 1 - score times the spent")
    p("share of the other blocks that form puts at 0.5 or more, plus its score times the spent share of agreed blocks in its period")
    for name, n, ll, cv, theta, sc in res[:6]:
        hi = [(h, s) for h, s, (e, ln, far, w, y) in zip(heights, sc, blocks) if y and s >= 0.5]
        oh = [h for h, s, (e, ln, far, w, y) in zip(heights, sc, blocks) if not y and s >= 0.5]
        so = sum(1 for h in oh if spent[h]) / max(1, len(oh))
        want = sum((1 - s) * so + s * agreed_spent[score.era(h)] for h, s in hi)
        p(f"  {name:46s} {len(hi):4d} blocks, {sum(1 for h, s in hi if spent[h]):3d} spent, {want:5.1f} predicted (other blocks at that level: {so:.0%} spent)")
    text = "\n".join(lines)
    print(text)
    with open(a.out, "w") as f:
        f.write(text + "\n")


if __name__ == "__main__":
    main()
