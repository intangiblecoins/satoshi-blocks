#!/usr/bin/env python3
"""Check this repository against itself, and against your own Bitcoin Core node.

    python3 verify.py                                  # offline, about a minute
    python3 verify.py --quick                          # offline, skips re-running the score, so it does not check the
                                                       # readings, score_lists_low, one_neighbor or the report
    python3 verify.py --node http://127.0.0.1:8332     # also re-reads the chain and the spend status from your node

Offline it checks that
  1. every file has the checksum in data/SHA256SUMS and the content hash in data/manifest.json;
  2. the chain table is whole (blocks 0 to 55,000) and each row is consistent: the coinbase transaction id rebuilt from
     its script, value and key is the one recorded, the address is the hash of the key, the key is a point on the curve,
     the extra nonce is the one in the script; and for every block with one transaction (53,683 of the 55,001) the block
     header rebuilt from the row and the hash of the row above hashes to the recorded hash and meets its difficulty,
     which ties down that block's time and nonce and the hash of the block before it;
  3. the list is the chain's data for exactly the blocks in inputs/list.csv, every block's nonce is in a lane that was
     in use at its height, and the totals are the manifest's; each spend in inputs/spends.csv carries a time later than
     its reward's own block, and where the block of the spend is in the chain table (heights to 55,000) the time is
     that block's;
  4. the starting list, worked out from today's list and the first dated change at each height in inputs/changes.csv,
     is 21,953 blocks from 3 to 49,973, and the changes replay from it, in file order and without contradicting one
     another, to exactly today's list, passing on the way through the list that inputs/calibration.csv records as mine
     on the morning of 2026-12-30;
  5. tools/score.py, run again on the chain table and inputs/calibration.csv, gives data/scores_1_54316.csv.gz,
     data/score_fit.json and data/score_report.txt to the last character. Then, without that tool: who is "other",
     "agreed" and "disputed" follows from the lane table and the lists alone; every score follows from its row's three
     ratios and the fitted numbers; and at those numbers the likelihood of the lane count has zero slope for the file's
     own rows (that this stationary point is the maximum rests on the fitting routine, which step 0 tests and the full
     run repeats). The weak flags follow from the scores, and every column of the list, every open question and
     every figure in the manifest is what tools/build_data.py makes of inputs/ and the chain files;
  6. the two rules hold: every block from 1 to 54,316 in an active lane that implies 1.8 MH/s or more over at least a
     minute is on the list, and no block on the list sits on another miner's run whose other blocks are all unspent;
     and tools/check_list.py, run again, prints data/check_list.txt to the last character, and every block that came
     onto the list by the stricter run test (a run- basis) passes it;
  0. (first) the fitting routine itself finds numbers planted in made-up data.
With --node it also checks that
  7. your node gives the same chain table, block for block;
  8. the recorded tip is a block of your node's chain; every one of the 55,001 rewards, on the list or not, is spent or
     unspent as recorded, at your node's tip; and each recorded spending transaction is in the block recorded, spends
     that reward, and that block has the time recorded for the spend. A reward that has moved since the recorded tip is
     reported as NEWS, not as a failure of the data.

Covered by checksum only, because nothing in the repository derives them: data/check_forms.txt, data/check_known_answer.txt
and data/check_sensitivity.txt (each names the tool that prints it again, in about a minute); the dates and the wording in inputs/changes.csv; for the 1,318 blocks with more than one
transaction, the time, the nonce and the transaction count in the chain table, and for the 196 of them whose next block
also has more than one, the hash; and, offline, the spend status of every block, the tip it was read at, and the time
of a spend in a block after 55,000. --node checks all of these but the first two.

Needs `rest=1` in bitcoin.conf for --node. Python 3.9+ standard library only. Exit status 0 when everything holds.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import btc  # noqa: E402
import build_data  # noqa: E402
import check_list  # noqa: E402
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


def tools():
    """the fitting routine, on made-up data whose answer is known: counts laid out exactly as the model says they fall"""
    print("0. the fitting routine")
    form = dict(levels="one", slopes=(("run",), ("rate", "counter")), not_read=True)
    want, w, pts = [0.5, 0.4, 0.7, -2.0], 0.1, []
    for run, rest, far in ((-3.0, 0.0, 0), (0.0, -2.0, 0), (0.0, 0.0, 0), (0.0, 2.0, 0), (-3.0, 3.0, 0), (1.0, 4.0, 0), (0.0, 1.0, 1), (1.0, 3.0, 1)):
        z = score.form_row(form, 0, dict(run=run, rate=rest, counter=0.0), far)
        g = math.exp(sum(want[i] * zi for i, zi in z))
        pts += [(z, w, 1)] * round(4000 * w * (1 + g)) + [(z, w, 0)] * 4000
    theta, cov, ll = score.lane_count(pts, 4)
    check(max(abs(a - b) for a, b in zip(theta, want)) < 0.02 and all(cov[i][i] > 0 for i in range(4)),
          f"tools/score.py lane_count finds a = 0.5, b = 0.4 and 0.7, c = -2.0 planted in {len(pts):,} made-up blocks",
          str([round(t, 4) for t in theta]))
    x = score.solve([[4.0, 1.0, 0.0], [1.0, 3.0, 1.0], [0.0, 1.0, 2.0]], [6.0, 10.0, 8.0])
    check(max(abs(a - b) for a, b in zip(x, [1.0, 2.0, 3.0])) < 1e-12 and abs(score.stands_for(54_316) - 5000 / 60536) < 1e-15
          and abs(score.stands_for(1) - 12500 / 53036) < 1e-15 and score.rate_cell(None, 5) == "clock"
          and score.rate_cell(2e6, 59) == "short/lt6.6" and score.rate_cell(2e6, 60) == "mid/lt6.6" and score.rate_cell(1e7, 120) == "long/ge7",
          "and its small parts give known answers (a three-by-three system, what an other block stands for, the rate cells)")


def offline(quick):
    tools()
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
    with open(D("data", "SHA256SUMS")) as f:
        summed = [line.split()[1] for line in f]
    check(sorted(man["content_sha256"]) == sorted(build_data.FILES) and sorted(summed) == sorted(build_data.FILES + ["data/manifest.json"]),
          f"and the files covered are exactly the {len(build_data.FILES)} that tools/build_data.py names, plus the manifest")

    bad = []
    tables = sorted({p for p in summed if p.endswith((".csv", ".csv.gz"))}
                    | {"inputs/" + n for n in os.listdir(D("inputs")) if n.endswith(".csv")})
    for path in tables:
        with btc.open_in(D(*path.split("/"))) as f:
            rd = csv.reader(f)
            width = len(next(rd))
            if any(len(row) != width for row in rd):
                bad.append(path)
    check(not bad, f"every row of the {len(tables)} tables has as many cells as its header", ", ".join(bad))
    twice = []
    for name in ("list.csv", "spends.csv", "calibration.csv"):
        hs = [r["height"] for r in read("inputs", name)]
        if len(set(hs)) != len(hs):
            twice.append(name)
    check(not twice, "no block has two rows in inputs/list.csv, inputs/spends.csv or inputs/calibration.csv", ", ".join(twice))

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
    bad, single, easiest, above = [], 0, 0xFFFF << 208, "00" * 32
    for r in chain:
        if r["tx_count"] == "1":                                # then the merkle root is the coinbase transaction's id
            single += 1
            script = bytes.fromhex(r["coinbase_script"])
            bits = script[1:5] if script[:1] == b"\x04" else b""  # the early client's coinbase script opens with the block's target
            ok = len(bits) == 4
            if ok:
                head = ((1).to_bytes(4, "little") + bytes.fromhex(above)[::-1] + bytes.fromhex(r["coinbase_txid"])[::-1]
                        + int(r["time"]).to_bytes(4, "little") + bits + int(r["nonce"]).to_bytes(4, "little"))
                found = hashlib.sha256(hashlib.sha256(head).digest()).digest()[::-1].hex()
                target = int.from_bytes(bits[:3], "little") << 8 * (bits[3] - 3)
                ok = found == r["hash"] and int(found, 16) <= target <= easiest
            if not ok:
                bad.append(r["height"])
        above = r["hash"]
    check(not bad and single == 53_683, f"the header of each of the {single:,} blocks with one transaction, rebuilt from its row and the "
          "hash of the row above, hashes to the recorded hash and meets its difficulty", f"{len(bad)} rows, first {bad[:5]}")
    C = {int(r["height"]): r for r in chain}

    print("3. the list")
    lst = read("inputs", "list.csv")
    strays = [r["height"] for r in lst if not (r["height"].isdigit() and 1 <= int(r["height"]) <= btc.PATTERN_END)]
    if strays:                                                  # nothing below can be read against such a list
        check(False, f"every row of inputs/list.csv is a block from 1 to {btc.PATTERN_END:,}", str(strays[:5]))
        print(f"\nFAILED: {len(FAILED)} check(s)")
        sys.exit(1)
    rows = read("data", "satoshi_blocks.csv")
    check([r["height"] for r in rows] == [r["height"] for r in lst] and len({r["height"] for r in rows}) == len(rows),
          f"data/satoshi_blocks.csv holds exactly the {len(lst):,} blocks of inputs/list.csv, each once")
    spends = {r["height"]: r for r in read("inputs", "spends.csv")}
    status_rows = read("data", "coinbase_status.csv.gz")
    status = {r["height"]: r["unspent"] == "1" for r in status_rows}
    check([(r["height"], r["coinbase_txid"], r["vout"]) for r in status_rows] == [(c["height"], c["coinbase_txid"], "0") for c in chain]
          and all(r["unspent"] in ("0", "1") for r in status_rows),
          "the status file names output 0 of each block's own coinbase transaction, for the same 55,001 blocks")
    check(set(spends) <= {r["height"] for r in lst}, "every recorded spend is of a block on the list",
          str(sorted(set(spends) - {r["height"] for r in lst})[:5]))
    bad, in_table = "", 0
    for h, sp in spends.items():
        when, sh = sp.get("spent_time_utc", ""), int(sp["spent_height"])
        if not build_data.is_utc(when):
            bad = bad or f"block {h}: {when!r} is not a UTC time"
        elif int(h) in C and when <= build_data.utc(C[int(h)]["time"]):
            bad = bad or f"block {h}: spent at {when}, not after its own block ({build_data.utc(C[int(h)]['time'])})"
        elif sh in C:
            in_table += 1
            if when != build_data.utc(C[sh]["time"]):
                bad = bad or f"block {h}: spent in block {sh} at {when}, but the chain table has {build_data.utc(C[sh]['time'])}"
    check(not bad, f"each of the {len(spends)} recorded spends has a time after its reward's own block, and the {in_table} spent "
                   f"in a block of the chain table have that block's time", bad)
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
    state, bad, before = set(seed), "", None
    for r in changes:
        if before is None and r["date"] >= "2026-12-30":        # the day the three lists were read: inputs/calibration.csv has mine as it stood
            before = set(state)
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
    mine_then = {r["height"] for r in read("inputs", "calibration.csv") if r["mine"] == "1"}
    check(before == mine_then, f"and on the way, before the changes of 2026-12-30, the list is the {len(mine_then):,} blocks that inputs/calibration.csv "
          "records as mine")
    last = {}
    for r in changes:
        last[r["height"]] = r
    bad = first_bad((f"block {r['height']} basis", r["basis"],
                     "seed" if r["height"] not in last else "seed-restored" if last[r["height"]]["action"] == "restored"
                     else f"{ {'audit': 'audit', 'comparison': 'comparison', 'score': 'score', 'co-spend': 'cospend', 'speed': 'speed', 'run': 'run'}.get(last[r['height']]['rule'], '?')}-{last[r['height']]['date']}")
                    for r in lst)
    check(not bad, "each row's basis is its last dated change", bad)

    print("5. the scores")
    shipped = read("data", "scores_1_54316.csv.gz")
    S = {r["height"]: r for r in shipped}
    calib_rows = read("inputs", "calibration.csv")
    with btc.open_in(D("data", "scores_1_54316.csv.gz")) as f:
        header = next(csv.reader(f))
    check(header == score.OUT_COLUMNS and [r["height"] for r in shipped] == [str(h) for h in range(1, btc.PATTERN_END + 1)],
          f"data/scores_1_54316.csv.gz has exactly the tool's {len(score.OUT_COLUMNS)} columns and one row for each block from 1 to {btc.PATTERN_END:,}")
    if quick:
        print("  skip  re-running the score (--quick)")
    else:
        B = score.load_blocks(chain)
        lists_ = score.load_lists(calib_rows, B)
        R = score.score_all(B, *lists_)
        again = [[str(v) for v in row] for row in score.rows(R)]
        check(again == [[r[c] for c in score.OUT_COLUMNS] for r in shipped],
              f"tools/score.py gives data/scores_1_54316.csv.gz again, all {len(shipped):,} rows")
        with open(D("data", "score_fit.json")) as f:
            check(score.fit_summary(R) == json.load(f), "and data/score_fit.json")
        spent_ = {int(r["height"]): r["unspent"] != "1" for r in read("data", "coinbase_status.csv.gz")}
        with open(D("data", "score_report.txt")) as f:
            check(score.report(R, spent_, (lists_[0], lists_[1], lists_[3])) + "\n" == f.read(), "and data/score_report.txt, every table in it")
    # from here on without tools/score.py: the groups, from the lane table and the lists alone
    calib = {r["height"]: r for r in calib_rows}
    on_all = {h for h, r in calib.items() if r["mine"] == "1" and r["grogan"] in ("high", "med") and r["wicked"] == "1"}
    on_list = dict(mine=lambda r: r.get("mine") == "1", grogan=lambda r: r.get("grogan") in ("high", "med"), wicked=lambda r: r.get("wicked") == "1")
    bad = ""
    for r in shipped:
        h = int(r["height"])
        active = btc.lane_status(h, int(C[h]["nonce"]))[1] == "active"
        lanes = 2500 * sum(1 for last in btc.LANE_LAST.values() if h <= last)
        ratios = float(r["lr_counter"]) * float(r["lr_run"]) * float(r["lr_rate"])
        bad = bad or first_bad([
            (f"block {h} lane status", r["lane_status"] == "active", active),
            (f"block {h} group", r["group"], "other" if not active else "agreed" if r["height"] in on_all else "disputed"),
            (f"block {h} stands for", r["stands_for"], f"{lanes / (65536 - lanes):.8f}" if not active else ""),
            (f"block {h} has a score", (r["score"] != "", r["score_cautious"] != "", r["score_lists_low"] != "", r["score_lists_runs"] != "",
                                        r["one_neighbor"] != "", r["as_if_disputed"] != ""),
             (r["group"] == "disputed",) * 5 + (r["group"] == "other",)),
            (f"block {h} is scored by as many other choices of lists as leave it in dispute", r["score_lists_runs"],
             str(sum(1 for alt in score.OTHER_LISTS if not all(on_list[n](calib.get(r["height"], {})) for n in alt))) if r["group"] == "disputed" else ""),
            (f"block {h} log10_l is the log of its three ratios", abs(float(r["log10_l"]) - math.log10(ratios)) < 5e-6, True),
            (f"block {h} unread counter is worth 1", r["counter"] != "far" or float(r["lr_counter"]) == 1.0, True),
            (f"block {h} lowest score under other lists is not above its score",
             "" in (r["score"], r["score_lists_low"]) or float(r["score_lists_low"]) <= float(r["score"]), True),
        ])
    check(not bad, "other = nonce not in a lane in use, agreed = in one and on all three lists, disputed = the rest; an other block "
          "stands for lanes x 2500 / (65536 - lanes x 2500) lane blocks; only disputed blocks carry a score, and score_lists_runs "
          "counts the other choices of lists that leave the block in dispute", bad)
    # every score, from its own row and the fitted numbers
    with open(D("data", "score_fit.json")) as f:
        fit = json.load(f)
    theta, cov, names = fit["values"], fit["covariance"], fit["numbers"]
    nl = len(fit["periods"]) if fit["levels"] == "period" else 1
    period = lambda h: next(i for i, (lo, hi) in enumerate(fit["periods"]) if lo <= h <= hi)   # noqa: E731
    grad, info, bad = [0.0] * len(theta), [0.0] * len(theta), ""
    for r in shipped:
        if r["group"] == "agreed":
            continue
        h = int(r["height"])
        z = [(period(h) if nl > 1 else 0, 1.0)]
        z += [(nl + i, sum(math.log(float(r["lr_" + k])) for k in g)) for i, g in enumerate(fit["slopes"])]
        if fit["not_read"]:
            z.append((nl + len(fit["slopes"]), float(r["counter"] == "far")))
        eta = sum(theta[i] * zi for i, zi in z)
        s = 1 / (1 + math.exp(-eta))
        if r["group"] == "disputed":
            low = 1 / (1 + math.exp(-(eta - 2 * math.sqrt(max(0.0, sum(cov[i][j] * zi * zj for i, zi in z for j, zj in z))))))
            bad = bad or first_bad([(f"block {h} score", r["score"] != "" and abs(float(r["score"]) - s) < 2e-5, True),
                                    (f"block {h} cautious score", r["score_cautious"] != "" and abs(float(r["score_cautious"]) - low) < 2e-5, True)])
        else:
            bad = bad or first_bad([(f"block {h} score as if disputed", r["as_if_disputed"] != "" and abs(float(r["as_if_disputed"]) - s) < 2e-5, True)])
        lanes = 2500 * sum(1 for last in btc.LANE_LAST.values() if h <= last)
        u = lanes / (65536 - lanes) * (1 + math.exp(eta))
        d, v = ((r["group"] == "disputed") - u / (1 + u)) * s, u / (1 + u) ** 2 * s * s
        for i, zi in z:
            grad[i] += d * zi
            info[i] += v * zi * zi
    check(not bad, f"every score is g / (1 + g), with ln g from its own row's three ratios and the {len(theta)} fitted numbers "
          f"({', '.join(names)}), and the cautious score is that with ln g two standard errors lower", bad)
    worst = max(abs(g) / math.sqrt(i) for g, i in zip(grad, info))
    check(worst < 0.01, f"at those numbers the likelihood of the lane count has zero slope for the file's own {sum(1 for r in shipped if r['group'] != 'agreed'):,} "
          "disputed and other blocks (its slope there is zero)", f"slope up to {worst:.3f} standard errors")
    weak = {r["height"] for r in rows if r["weak"] == "1"}
    low = {r["height"] for r in lst if S[r["height"]]["group"] == "disputed" and float(S[r["height"]]["score"]) < 0.5}
    check(weak == low, f"the {len(weak)} weak flags are the disputed rows that score below 0.5")
    bad = first_bad((f"block {r['height']} score", (r["score"], r["score_cautious"], r["score_lists_low"], r["score_lists_runs"], r["one_neighbor"], r["agreed"]),
                     (S[r["height"]]["score"], S[r["height"]]["score_cautious"], S[r["height"]]["score_lists_low"], S[r["height"]]["score_lists_runs"],
                      S[r["height"]]["one_neighbor"], str(int(S[r["height"]]["group"] == "agreed"))))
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
        heads = []
        for name in ("satoshi_blocks.csv", "open_questions.csv"):
            with open(D("data", name), newline="") as f:
                heads.append(next(csv.reader(f)))
        check(not bad and set(man) == set(A["manifest"]) | {"content_sha256"} and heads == [build_data.LIST_COLUMNS, build_data.OPEN_COLUMNS],
              "and every figure in data/manifest.json; none of the three has a column or a key the tools do not make", bad)
    except (SystemExit, KeyError, ValueError, IndexError) as e:
        check(False, "tools/build_data.py accepts inputs/ and the chain files", repr(e))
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
        if r["group"] == "other":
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
    try:
        again = check_list.build(ROOT)
        with open(D("data", "check_list.txt")) as f:
            check(again + "\n" == f.read(),
                  "tools/check_list.py, run again, prints data/check_list.txt: the two counters, the run rule measured, the count by elimination")
        check("DOES NOT PASS" not in again, "and every block on the list with a run- basis is unspent, fits the counter and has three or more "
              "blocks off the list with its start height within 100, all spent",
              ", ".join(re.findall(r"([0-9,]+) \([^()]*DOES NOT PASS", again)))
    except (AssertionError, KeyError, ValueError, IndexError) as e:
        check(False, "tools/check_list.py accepts the list and the data files", repr(e))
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
    at = man["status_at"]["tip_height"]
    check(tip >= at and node.get(f"blockhashbyheight/{at}.json")["blockhash"] == man["status_at"]["tip_hash"],
          f"the recorded tip, block {at:,}, is a block of your node's chain")
    recorded = read("data", "coinbase_status.csv.gz")           # all 55,001 blocks, on the list or not
    status, tips = extract_chain.status_pass(node, recorded)
    listed = {r["height"] for r in rows}
    moved = [r for r in recorded if r["unspent"] == "1" and not status[int(r["height"])]]
    back = [r for r in recorded if r["unspent"] != "1" and status[int(r["height"])]]
    check(not back, "every reward recorded as spent is spent on your node", str([r["height"] for r in back][:20]))
    if moved:
        print(f"  NEWS  {len(moved)} reward(s) recorded unspent at block {at:,} are spent at your tip: "
              + ", ".join(f"block {r['height']} ({r['coinbase_txid']}:0{'' if r['height'] in listed else ', not on the list'})" for r in moved))
    else:
        print(f"  ok    all {sum(1 for r in recorded if r['unspent'] == '1'):,} rewards recorded unspent at block {at:,}, "
              f"{sum(1 for r in rows if r['status'] == 'unspent'):,} of them on the list, are unspent at block {max(t[0] for t in tips):,}")
    spend_times = {r["height"]: r["spent_time_utc"] for r in read("inputs", "spends.csv")}
    bad = ""
    for r in rows:
        if r["status"] == "spent":
            txid, when = extract_chain.spend_in_block(node, r["coinbase_txid"], int(r["spent_height"]))
            if txid != r["spent_txid"]:
                bad = bad or f"block {r['height']}: found {txid}, recorded {r['spent_txid']}"
            elif extract_chain.utc(when) != spend_times.get(r["height"]):
                bad = bad or (f"block {r['height']}: block {r['spent_height']} has the time {extract_chain.utc(when)}, "
                              f"recorded {spend_times.get(r['height'])}")
    check(not bad, "each recorded spending transaction is in its block and spends that reward, and the block has the "
                   "recorded time", bad)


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
