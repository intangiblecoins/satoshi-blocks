#!/usr/bin/env python3
"""Compare this list with the two other public lists, from their own files.

    git clone https://github.com/jconorgrogan/satoshi-bitcoin-ledger
    curl -O https://wickedsmartbitcoin.com/webapps/patoshi_pattern/webapp_data/patoshi_blocks.csv
    python3 tools/compare_lists.py --grogan satoshi-bitcoin-ledger --wicked patoshi_blocks.csv

It prints the overlaps, and says whether the list flags this repository was calibrated on (inputs/calibration.csv, read
on 2026-12-30 from Grogan's commit ebdaaf8 and Wicked's file of 04:20 UTC that day) still equal the files you give it.
Both lists are living documents, so a difference there means one of them has moved since, not that anything is broken.

Python 3.9+ standard library only.
"""
import argparse
import csv
import gzip
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROGAN_LABELS = {"PATOSHI_HIGH": "high", "PATOSHI_MED": "med", "BORDERLINE": "borderline"}


def spans(heights, limit=40):
    hs = sorted(heights)
    return ", ".join(f"{h:,}" for h in hs[:limit]) + (f" ... ({len(hs)} in all)" if len(hs) > limit else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grogan", help="path to a clone of jconorgrogan/satoshi-bitcoin-ledger")
    ap.add_argument("--wicked", help="path to Wicked's patoshi_blocks.csv")
    a = ap.parse_args()
    if not (a.grogan or a.wicked):
        ap.error("give --grogan, --wicked or both")
    with open(os.path.join(ROOT, "inputs", "list.csv"), newline="") as f:
        mine = {int(r["height"]) for r in csv.DictReader(f)}
    with open(os.path.join(ROOT, "inputs", "calibration.csv"), newline="") as f:
        cal = {int(r["height"]): r for r in csv.DictReader(f)}
    print(f"this list: {len(mine):,} blocks")
    gmain = wick = None
    if a.grogan:
        with gzip.open(os.path.join(a.grogan, "data", "satoshi_blocks_master.csv.gz")) as f:
            g = {int(r["height"]): GROGAN_LABELS.get(r["label"]) for r in csv.DictReader(io.TextIOWrapper(f))}
        g = {h: v for h, v in g.items() if v}
        gmain = {h for h, v in g.items() if v in ("high", "med")}
        pinned = {h: r["grogan"] for h, r in cal.items() if r["grogan"]}
        print(f"\nGrogan: main list (high + med) {len(gmain):,} blocks, borderline {len(g) - len(gmain)}")
        print(f"  on both {len(mine & gmain):,} | only mine {len(mine - gmain):,} | only his {len(gmain - mine):,}")
        print(f"  only his: {spans(gmain - mine)}")
        print("  same as the flags in inputs/calibration.csv" if g == pinned else
              f"  CHANGED since inputs/calibration.csv was taken: {spans({h for h in set(g) | set(pinned) if g.get(h) != pinned.get(h)})}")
    if a.wicked:
        with open(a.wicked, newline="") as f:
            wick = {int(r["height"]) for r in csv.DictReader(f) if r["patoshi_updated"] == "1"}
        wick.discard(0)                                   # the genesis block's reward cannot be spent; no list here counts it
        pinned = {h for h, r in cal.items() if r["wicked"] == "1"}
        print(f"\nWicked: updated list {len(wick):,} blocks (the genesis block left out)")
        print(f"  on both {len(mine & wick):,} | only mine {len(mine - wick):,} | only his {len(wick - mine):,}")
        print(f"  only mine: {spans(mine - wick)}")
        print(f"  only his: {spans(wick - mine, 60)}")
        print("  same as the flags in inputs/calibration.csv" if wick == pinned else
              f"  CHANGED since inputs/calibration.csv was taken: {spans(wick ^ pinned)}")
    if gmain is not None and wick is not None:
        print(f"\nall three: {len(mine & gmain & wick):,} | mine and Grogan's, not Wicked's {len((mine & gmain) - wick):,} | "
              f"mine and Wicked's, not Grogan's {len((mine & wick) - gmain):,} | theirs, not mine {len((gmain & wick) - mine):,} | "
              f"only mine {len(mine - gmain - wick):,} ({spans(mine - gmain - wick)})")


if __name__ == "__main__":
    main()
