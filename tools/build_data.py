#!/usr/bin/env python3
"""Assemble the published files from the authored inputs and the tables computed from the chain.

    python3 tools/build_data.py            # run from the repository root; writes into data/

Reads   inputs/list.csv           which blocks are on the list, how each got there, the weak flag
        inputs/calibration.csv    the three lists as read on 2026-12-30
        inputs/spends.csv         the spending transaction of each spent reward on the list
        inputs/notes.csv          hand-written chain facts added to an open question's note
        data/chain_0_55000.csv.gz     (tools/extract_chain.py chain)
        data/coinbase_status.csv.gz   (tools/extract_chain.py status) and data/tip.json
        data/scores_1_54316.csv.gz    (tools/score.py)
Writes  data/satoshi_blocks.csv, data/satoshi_pubkeys.txt, data/satoshi_addresses.txt, data/open_questions.csv,
        data/manifest.json, data/SHA256SUMS

Python 3.9+ standard library only.
"""
import csv
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import btc  # noqa: E402

VERSION = "1.0.0"
SOURCES = {
    "grogan": "github.com/jconorgrogan/satoshi-bitcoin-ledger at commit ebdaaf8 (2026-12-30), main list = HIGH + MED",
    "wicked": "wickedsmartbitcoin.com/patoshi_pattern, patoshi_blocks.csv generated 2026-12-30 04:20 UTC "
              "(sha256 d13761841d5a2dce0b3b19508c967d598fa3ff3716aafef73373d81981a6e02f), column patoshi_updated",
    "seed": "github.com/bensig/patoshi-addresses at commit 414637c, patoshi_pubkeys_COMPLETE.csv (21,953 blocks)",
}
LIST_COLUMNS = ["height", "time_utc", "block_hash", "coinbase_txid", "vout", "value_btc", "pubkey", "address", "nonce",
                "extranonce", "lane", "implied_mhs", "score", "score_cautious", "agreed", "grogan", "wicked", "basis",
                "weak", "status", "spent_height", "spent_txid"]
OPEN_COLUMNS = ["height", "question", "on_list", "grogan", "wicked", "lane", "lane_status", "extranonce", "implied_mhs",
                "counter", "counter_fit", "run_mate", "run_mates_100", "score", "score_cautious", "status", "note"]


def D(*parts):
    return os.path.join(ROOT, *parts)


def read(path):
    with btc.open_in(path) as f:
        return list(csv.DictReader(f))


def btc_amount(sat):
    return f"{sat // 100_000_000}.{sat % 100_000_000:08d}"


def utc(ts):
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_csv(path, header, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    os.replace(tmp, path)


def write_text(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def note_for(r, on_list):
    """one plain line on why a block is an open question, from its readings"""
    if r["lane_status"] == "outside":
        return "nonce outside every lane: not scored"
    if r["lane_status"] == "retired":
        return f"nonce in lane {r['lane']} after it was retired: not scored"
    why = []
    if r["counter"] == "far":
        why.append("no agreed block within 150 heights, so the counter says nothing")
    elif r["counter_fit"] == "0":
        why.append("off the counter")
    elif r["counter"] == "edge":
        why.append("at a counter edge (a restart between its neighbors)")
    else:
        why.append("inside the counter")
    if r["run_mate"] != "" and int(r["run_mate"]) <= 100:
        why.append(f"on a stock run at a matching rate (nearest run-mate {r['run_mate']} blocks away, {r['run_mates_100']} within 100)")
    elif r["run_mate"] != "":
        why.append(f"nearest run-mate at a matching rate is {r['run_mate']} blocks away, beyond the 100 the run test counts")
    elif int(r["run_mates_100_any_rate"]) > 0:
        why.append(f"{r['run_mates_100_any_rate']} run-mate(s) within 100 at a much lower rate (two counters crossing)")
    if r["implied_mhs"] == "":
        why.append("clock not after its parent's")
    else:
        why.append(f"implies {r['implied_mhs']} MH/s")
    if int(r["height"]) < 2000:
        why.append("January 2009, where two counters overlap")
    if 26_798 <= int(r["height"]) <= 26_819:
        why.append("inside the cluster of three restarts at blocks 26,798 to 26,819, where the counter test does not apply")
    return "; ".join(why)


def assemble():
    """The published tables, computed from inputs/ and the chain-derived files and written nowhere: the list's rows, the
    open questions' rows, and the manifest without its file hashes. verify.py compares the shipped files with these."""
    chain = {int(r["height"]): r for r in read(D("data", "chain_0_55000.csv.gz"))}
    status = {int(r["height"]): r["unspent"] == "1" for r in read(D("data", "coinbase_status.csv.gz"))}
    scores = {int(r["height"]): r for r in read(D("data", "scores_1_54316.csv.gz"))}
    lst = {int(r["height"]): r for r in read(D("inputs", "list.csv"))}
    cal = {int(r["height"]): r for r in read(D("inputs", "calibration.csv"))}
    spends = {int(r["height"]): r for r in read(D("inputs", "spends.csv"))}
    notes = {int(r["height"]): r["note"] for r in read(D("inputs", "notes.csv"))}
    with open(D("data", "tip.json")) as f:
        tip = json.load(f)

    # ── the list ────────────────────────────────────────────────────────────────────────────────────────────────────────
    rows, total = [], 0
    for h in sorted(lst):
        c, s, k = chain[h], scores[h], cal.get(h, {})
        if c["out_type"] != "p2pk" or c["outputs"] != "1":
            raise SystemExit(f"block {h}: the coinbase is not one pay-to-public-key output")
        if s["lane_status"] != "active" or s["score"] == "":
            raise SystemExit(f"block {h}: on the list but its nonce is not in an active lane")
        unspent = status[h]
        if unspent == (h in spends):
            raise SystemExit(f"block {h}: inputs/spends.csv and the node's answer disagree")
        sp = spends.get(h, {})
        total += int(c["value_sat"])
        rows.append([h, utc(c["time"]), c["hash"], c["coinbase_txid"], 0, btc_amount(int(c["value_sat"])), c["pubkey"],
                     c["address"], c["nonce"], c["extranonce"], s["lane"], s["implied_mhs"], s["score"], s["score_cautious"],
                     int(s["group"] == "agreed"), k.get("grogan", ""), k.get("wicked", "0"), lst[h]["basis"], lst[h]["weak"],
                     "unspent" if unspent else "spent", sp.get("spent_height", ""), sp.get("spent_txid", "")])
    weak = {h for h, r in lst.items() if r["weak"] == "1"}
    low = {h for h in lst if scores[h]["group"] != "agreed" and float(scores[h]["score"]) < 0.5}
    if weak != low:
        raise SystemExit(f"the weak flags are not the not-agreed rows scoring below 0.5: {sorted(weak ^ low)[:10]}")

    # ── the open questions ──────────────────────────────────────────────────────────────────────────────────────────────
    gmain = {h for h, r in cal.items() if r["grogan"] in ("high", "med")}
    wick = {h for h, r in cal.items() if r["wicked"] == "1"}
    oq = []

    def q(h, question):
        s, k = scores[h], cal.get(h, {})
        oq.append([h, question, int(h in lst), k.get("grogan", ""), k.get("wicked", "0"), s["lane"], s["lane_status"],
                   s["extranonce"], s["implied_mhs"], s["counter"], s["counter_fit"], s["run_mate"], s["run_mates_100"],
                   s["score"], s["score_cautious"], "unspent" if status[h] else "spent",
                   note_for(s, h in lst) + ("; " + notes[h] if h in notes else "")])

    for h in sorted(weak):
        q(h, "listed-weak")
    for h in sorted((gmain | wick) - set(lst)):
        both = h in gmain and h in wick
        q(h, "candidate-both" if both else "candidate-grogan" if h in gmain else "candidate-wicked")
    for h in sorted(scores):
        s = scores[h]
        if h not in lst and h not in gmain and h not in wick and s["score_cautious"] != "" and float(s["score_cautious"]) >= 0.5:
            q(h, "unlisted-high")
    oq.sort(key=lambda r: (r[1], r[0]))
    stray = set(notes) - {r[0] for r in oq}
    if stray:
        raise SystemExit(f"inputs/notes.csv has a note for a block that is not an open question: {sorted(stray)}")

    # ── the manifest, without the file hashes ───────────────────────────────────────────────────────────────────────────
    n_unspent = sum(1 for r in rows if r[19] == "unspent")
    unspent_sat = sum(int(chain[r[0]]["value_sat"]) for r in rows if r[19] == "unspent")
    basis = {}
    for r in rows:
        basis[r[17]] = basis.get(r[17], 0) + 1
    questions = {}
    for r in oq:
        questions[r[1]] = questions.get(r[1], 0) + 1
    manifest = {
        "version": VERSION,
        "blocks": len(rows), "first_block": rows[0][0], "last_block": rows[-1][0],
        "total_btc": btc_amount(total), "unspent": n_unspent, "unspent_btc": btc_amount(unspent_sat),
        "spent": len(rows) - n_unspent,
        "agreed_with_all_three_lists": sum(r[14] for r in rows), "weak": len(weak),
        "score_below_half": sum(1 for r in rows if float(r[12]) < 0.5),
        "basis": dict(sorted(basis.items())), "open_questions": dict(sorted(questions.items())),
        "status_at": tip, "sources": SOURCES,
    }
    return dict(list=rows, open=oq, manifest=manifest)


FILES = ["data/satoshi_blocks.csv", "data/satoshi_pubkeys.txt", "data/satoshi_addresses.txt", "data/open_questions.csv",
         "data/chain_0_55000.csv.gz", "data/coinbase_status.csv.gz", "data/scores_1_54316.csv.gz", "data/score_report.txt",
         "data/tip.json", "inputs/list.csv", "inputs/changes.csv", "inputs/calibration.csv", "inputs/spends.csv",
         "inputs/notes.csv"]


def main():
    A = assemble()
    rows, oq, manifest = A["list"], A["open"], A["manifest"]
    write_csv(D("data", "satoshi_blocks.csv"), LIST_COLUMNS, rows)
    write_text(D("data", "satoshi_pubkeys.txt"), "".join(r[6] + "\n" for r in rows))
    write_text(D("data", "satoshi_addresses.txt"), "".join(r[7] + "\n" for r in rows))
    write_csv(D("data", "open_questions.csv"), OPEN_COLUMNS, oq)
    manifest["content_sha256"] = {p: btc.content_sha256(D(*p.split("/"))) for p in FILES}
    write_text(D("data", "manifest.json"), json.dumps(manifest, indent=1) + "\n")
    sums = []
    for p in FILES + ["data/manifest.json"]:
        with open(D(*p.split("/")), "rb") as f:
            sums.append(f"{hashlib.sha256(f.read()).hexdigest()}  {p}\n")
    write_text(D("data", "SHA256SUMS"), "".join(sums))
    print(f"{manifest['blocks']:,} blocks, {manifest['total_btc']} BTC mined; {manifest['unspent']:,} unspent = "
          f"{manifest['unspent_btc']} BTC at block {manifest['status_at']['tip_height']:,}; weak {manifest['weak']}; "
          f"open questions {manifest['open_questions']}")


if __name__ == "__main__":
    main()
