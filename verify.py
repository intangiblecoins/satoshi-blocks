#!/usr/bin/env python3
"""Check this repository against itself, and against your own Bitcoin Core node.

    python3 verify.py                                  # offline, about a minute
    python3 verify.py --quick                          # offline, skips re-running the score (a few seconds)
    python3 verify.py --node http://127.0.0.1:8332     # also re-reads the chain and the spend status from your node

Offline it checks that
  1. every file has the checksum in data/SHA256SUMS and the content hash in data/manifest.json;
  2. the chain table is whole (blocks 0 to 55,000) and each row is consistent: the coinbase transaction id rebuilt from
     its script, value and key is the one recorded, the address is the hash of the key, the key is a point on the curve,
     the extra nonce is the one in the script;
  3. the list is the chain's data for exactly the blocks in inputs/list.csv, every block's nonce is in a lane that was
     in use at its height, and the totals are the manifest's;
  4. the dated changes in inputs/changes.csv replay from the 21,953-block starting list to exactly today's list;
  5. tools/score.py, run again on the chain table and inputs/calibration.csv, gives data/scores_1_54316.csv.gz to the
     last digit; the weak flags follow from those scores; and every column of the list, every open question and every
     figure in the manifest is what tools/build_data.py makes of inputs/ and the chain files;
  6. the two rules hold: every block in an active lane that implies 1.8 MH/s or more over at least a minute is on the
     list, and no block on the list sits on another miner's run whose other blocks are all unspent.
With --node it also checks that
  7. your node gives the same chain table, block for block;
  8. every reward on the list is spent or unspent as recorded, at your node's tip, and each recorded spending
     transaction is in the block recorded and spends that reward. A reward that has moved since the recorded tip is
     reported as NEWS, not as a failure of the data.

Needs `rest=1` in bitcoin.conf for --node. Python 3.9+ standard library only. Exit status 0 when everything holds.
"""
import argparse
import csv
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import btc  # noqa: E402
import build_data  # noqa: E402
import extract_chain  # noqa: E402
import score  # noqa: E402

FAILED = []


def D(*parts):
    return os.path.join(ROOT, *parts)


def read(*parts):
    with btc.open_in(D(*parts)) as f:
        return list(csv.DictReader(f))


def check(ok, what, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + what + (f": {detail}" if detail and not ok else ""))
    if not ok:
        FAILED.append(what)
    return ok


def first_bad(pairs):
    """the first (label, got, want) that differs, as text"""
    for label, got, want in pairs:
        if got != want:
            return f"{label}: {got!r} != {want!r}"
    return ""


def offline(quick):
    print("1. files")
    with open(D("data", "manifest.json")) as f:
        man = json.load(f)
    bad = []
    with open(D("data", "SHA256SUMS")) as f:
        for line in f:
            want, path = line.split()
            with open(D(*path.split("/")), "rb") as g:
                if hashlib.sha256(g.read()).hexdigest() != want:
                    bad.append(path)
    check(not bad, "every file matches data/SHA256SUMS", ", ".join(bad))
    bad = [p for p, want in man["content_sha256"].items() if btc.content_sha256(D(*p.split("/"))) != want]
    check(not bad, "every file's content matches data/manifest.json", ", ".join(bad))

    print("2. the chain table")
    chain = read("data", "chain_0_55000.csv.gz")
    check([int(r["height"]) for r in chain] == list(range(55_001)), "blocks 0 to 55,000, one row each, in order")
    bad = []
    for r in chain:
        key = bytes.fromhex(r["pubkey"])
        if not (r["out_type"] == "p2pk" and r["outputs"] == "1"
                and btc.coinbase_txid(r["coinbase_script"], int(r["value_sat"]), r["pubkey"]) == r["coinbase_txid"]
                and btc.p2pkh_address(key) == r["address"] and btc.on_curve(key)
                and str(btc.extranonce(bytes.fromhex(r["coinbase_script"]))) == r["extranonce"]):
            bad.append(r["height"])
    check(not bad, "each coinbase id, address, key and extra nonce follows from the row's own script, value and key",
          f"{len(bad)} rows, first {bad[:5]}")
    C = {int(r["height"]): r for r in chain}

    print("3. the list")
    lst = read("inputs", "list.csv")
    rows = read("data", "satoshi_blocks.csv")
    check([r["height"] for r in rows] == [r["height"] for r in lst] and len({r["height"] for r in rows}) == len(rows),
          f"data/satoshi_blocks.csv holds exactly the {len(lst):,} blocks of inputs/list.csv, each once")
    spends = {r["height"]: r for r in read("inputs", "spends.csv")}
    status = {r["height"]: r["unspent"] == "1" for r in read("data", "coinbase_status.csv.gz")}
    bad = ""
    total = unspent_sat = 0
    for r in rows:
        c = C[int(r["height"])]
        sp = spends.get(r["height"], {})
        bad = bad or first_bad([
            (f"block {r['height']} hash", r["block_hash"], c["hash"]),
            (f"block {r['height']} time", r["time_utc"], build_data.utc(c["time"])),
            (f"block {r['height']} coinbase", r["coinbase_txid"], c["coinbase_txid"]),
            (f"block {r['height']} key", r["pubkey"], c["pubkey"]),
            (f"block {r['height']} address", r["address"], c["address"]),
            (f"block {r['height']} value", r["value_btc"], build_data.btc_amount(int(c["value_sat"]))),
            (f"block {r['height']} nonce", r["nonce"], c["nonce"]),
            (f"block {r['height']} extra nonce", r["extranonce"], c["extranonce"]),
            (f"block {r['height']} lane", btc.lane_status(int(r["height"]), int(r["nonce"])),
             (int(r["lane"][1:]) if r["lane"] else None, "active")),
            (f"block {r['height']} status", r["status"], "unspent" if status[r["height"]] else "spent"),
            (f"block {r['height']} spend", (r["spent_height"], r["spent_txid"]), (sp.get("spent_height", ""), sp.get("spent_txid", ""))),
            (f"block {r['height']} spend recorded", r["status"] == "spent", r["height"] in spends),
        ])
        total += int(c["value_sat"])
        unspent_sat += int(c["value_sat"]) if r["status"] == "unspent" else 0
    check(not bad, "every row is the chain's data and every nonce is in a lane in use at its height", bad)
    with open(D("data", "satoshi_pubkeys.txt")) as f:
        keys = f.read().split()
    with open(D("data", "satoshi_addresses.txt")) as f:
        addrs = f.read().split()
    check(keys == [r["pubkey"] for r in rows] and addrs == [r["address"] for r in rows] and len(set(keys)) == len(keys),
          "the plain key and address lists are the list's columns, no key twice")
    n_un = sum(1 for r in rows if r["status"] == "unspent")
    check((man["blocks"], man["unspent"], man["total_btc"], man["unspent_btc"])
          == (len(rows), n_un, build_data.btc_amount(total), build_data.btc_amount(unspent_sat)),
          f"totals: {len(rows):,} blocks, {build_data.btc_amount(total)} BTC mined, {n_un:,} unspent = {build_data.btc_amount(unspent_sat)} BTC")

    print("4. the history")
    changes = read("inputs", "changes.csv")
    first = {}
    for r in changes:
        first.setdefault(r["height"], r["action"])
    seed = ({r["height"] for r in lst if r["height"] not in first} | {h for h, a in first.items() if a == "removed"})
    state, bad = set(seed), ""
    for r in changes:
        if r["action"] == "removed":
            bad = bad or ("" if r["height"] in state else f"block {r['height']} removed on {r['date']} but not on the list then")
            state.discard(r["height"])
        elif r["action"] in ("added", "restored"):
            bad = bad or ("" if r["height"] not in state else f"block {r['height']} added on {r['date']} but already on the list")
            bad = bad or ("" if (r["action"] == "restored") == (r["height"] in seed) else f"block {r['height']}: 'restored' must mean a starting-list block")
            state.add(r["height"])
        else:
            bad = bad or f"unknown action {r['action']}"
    check(len(seed) == 21_953 and min(map(int, seed)) == 3 and max(map(int, seed)) == 49_973,
          "the starting list is 21,953 blocks, 3 to 49,973", f"{len(seed)}")
    check(not bad and state == {r["height"] for r in lst}, f"the {len(changes)} dated changes replay to today's list", bad)
    last = {}
    for r in changes:
        last[r["height"]] = r
    bad = first_bad((f"block {r['height']} basis", r["basis"],
                     "seed" if r["height"] not in last else "seed-restored" if last[r["height"]]["action"] == "restored"
                     else f"{ {'audit': 'audit', 'comparison': 'comparison', 'score': 'score', 'co-spend': 'cospend', 'speed': 'speed'}.get(last[r['height']]['rule'], '?')}-{last[r['height']]['date']}")
                    for r in lst)
    check(not bad, "each row's basis is its last dated change", bad)

    print("5. the scores")
    shipped = read("data", "scores_1_54316.csv.gz")
    S = {r["height"]: r for r in shipped}
    if quick:
        print("  skip  re-running the score (--quick)")
    else:
        B = score.load_blocks(chain)
        R = score.run(B, *score.load_lists(read("inputs", "calibration.csv"), B))
        again = [[str(v) for v in row] for row in score.rows(R)]
        check(again == [[r[c] for c in score.OUT_COLUMNS] for r in shipped],
              f"tools/score.py gives data/scores_1_54316.csv.gz again, all {len(shipped):,} rows")
    weak = {r["height"] for r in rows if r["weak"] == "1"}
    low = {r["height"] for r in lst if S[r["height"]]["group"] != "agreed" and float(S[r["height"]]["score"]) < 0.5}
    check(weak == low, f"the {len(weak)} weak flags are the rows not on all three lists that score below 0.5")
    bad = first_bad((f"block {r['height']} score", (r["score"], r["score_cautious"], r["agreed"]),
                     (S[r["height"]]["score"], S[r["height"]]["score_cautious"], str(int(S[r["height"]]["group"] == "agreed"))))
                    for r in rows)
    check(not bad, "the list's score columns are the score file's", bad)
    try:
        A = build_data.assemble()
        built = [[str(v) for v in r] for r in A["list"]]
        bad = first_bad((f"block {r['height']} column {c}", r[c], b[i])
                        for r, b in zip(rows, built) for i, c in enumerate(build_data.LIST_COLUMNS))
        check(len(built) == len(rows) and not bad,
              "every column of data/satoshi_blocks.csv is what tools/build_data.py makes of inputs/ and the chain files", bad)
        oq_file = read("data", "open_questions.csv")
        built = [[str(v) for v in r] for r in A["open"]]
        bad = first_bad((f"block {r['height']} column {c}", r[c], b[i])
                        for r, b in zip(oq_file, built) for i, c in enumerate(build_data.OPEN_COLUMNS))
        check(len(built) == len(oq_file) and not bad, "and so is every row of data/open_questions.csv", bad)
        bad = first_bad((f"manifest {k}", man.get(k), v) for k, v in A["manifest"].items())
        check(not bad, "and every figure in data/manifest.json", bad)
    except SystemExit as e:
        check(False, "tools/build_data.py accepts inputs/ and the chain files", str(e))
    print("6. the two rules that put a block on the list or take it off")
    on = {r["height"] for r in lst}
    cal = {r["height"]: r for r in read("inputs", "calibration.csv")}
    # the speed rule, from the chain table alone: an active lane, and nonce / seconds since the parent >= 1.8 million over a minute
    quick = set()
    for h in range(1, btc.PATTERN_END + 1):
        dt = int(C[h]["time"]) - int(C[h - 1]["time"]) if h > 1 else 600
        if btc.lane_status(h, int(C[h]["nonce"]))[1] == "active" and dt >= 60 and int(C[h]["nonce"]) * 10 >= 18 * 1_000_000 * dt:
            quick.add(str(h))
    check(quick <= on, f"the speed rule: every one of the {len(quick):,} blocks in an active lane that imply 1.8 MH/s or more over a "
          "minute is on the list", f"not on the list: {sorted(quick - on, key=int)[:10]}")
    check({r["height"] for r in rows if r["fast"] == "1"} == quick, "the list's fast column is that rule")
    # the run rule: a listed block on another miner's run stays only if at least one other block of that run was spent
    by_start = {}
    for h, r in S.items():
        if h not in cal:
            by_start.setdefault(r["start_height"], []).append(int(h))
    on_run, unspent_runs = set(), []
    for r in rows:
        s = S[r["height"]]
        if build_data.is_on_run(s):
            on_run.add(r["height"])
            others = [x for x in by_start.get(s["start_height"], ()) if x != int(r["height"]) and abs(x - int(r["height"])) <= 100]
            if not any(not status[str(x)] for x in others):
                unspent_runs.append(r["height"])
    check({r["height"] for r in rows if r["on_run"] == "1"} == on_run, f"the list's on_run column marks the {len(on_run)} blocks that sit on another miner's run")
    check(not unspent_runs, "the run rule: none of them sits on a run whose other blocks are all unspent", str(unspent_runs[:10]))
    cand = {h for h, r in cal.items() if (r["grogan"] in ("high", "med") or r["wicked"] == "1") and h not in on}
    oq = {r["height"]: r["question"] for r in read("data", "open_questions.csv")}
    check(weak | on_run | cand <= set(oq) and all(oq[h].startswith("candidate") for h in cand)
          and all(oq[h] == "listed-on-a-run" for h in on_run) and all(oq[h] == "listed-weak" for h in weak - on_run),
          f"data/open_questions.csv carries the {len(on_run)} blocks on a run, the {len(weak - on_run)} other weak blocks and the "
          f"{len(cand)} blocks another list carries and mine does not ({len(oq)} rows in all)")
    return C, rows, man


def online(url, C, rows, man):
    node = extract_chain.Node(url)
    tip, tip_hash = node.tip()
    print(f"7. your node (tip {tip:,})")
    bad = ""
    for h in range(55_001):
        got = [str(v) for v in extract_chain.block_row(node, h)]
        want = [C[h][c] for c in extract_chain.CHAIN_COLUMNS]
        if got != want:
            bad = f"block {h}: {got} != {want}"
            break
    check(not bad, "your node gives the same 55,001 rows", bad)
    print("8. spend status")
    as_rows = [{"height": r["height"], "coinbase_txid": r["coinbase_txid"]} for r in rows]
    status, tips = extract_chain.status_pass(node, as_rows)
    moved = [r for r in rows if r["status"] == "unspent" and not status[int(r["height"])]]
    back = [r for r in rows if r["status"] == "spent" and status[int(r["height"])]]
    check(not back, "every reward recorded as spent is spent on your node", str([r["height"] for r in back]))
    at = man["status_at"]["tip_height"]
    if moved:
        print(f"  NEWS  {len(moved)} reward(s) recorded unspent at block {at:,} are spent at your tip: "
              + ", ".join(f"block {r['height']} ({r['coinbase_txid']}:0)" for r in moved))
    else:
        print(f"  ok    all {sum(1 for r in rows if r['status'] == 'unspent'):,} rewards recorded unspent at block {at:,} "
              f"are unspent at block {max(t[0] for t in tips):,}")
    bad = ""
    for r in rows:
        if r["status"] == "spent":
            txid = extract_chain.find_spend(node, r["coinbase_txid"], int(r["spent_height"]))
            if txid != r["spent_txid"]:
                bad = bad or f"block {r['height']}: found {txid}, recorded {r['spent_txid']}"
    check(not bad, "each recorded spending transaction is in its block and spends that reward", bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--node", help="Bitcoin Core REST endpoint, for example http://127.0.0.1:8332")
    ap.add_argument("--quick", action="store_true", help="skip re-running the score")
    a = ap.parse_args()
    C, rows, man = offline(a.quick)
    if a.node:
        online(a.node, C, rows, man)
    if FAILED:
        print(f"\nFAILED: {len(FAILED)} check(s)")
        sys.exit(1)
    print("\nPASS")


if __name__ == "__main__":
    main()
