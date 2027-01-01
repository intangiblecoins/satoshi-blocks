#!/usr/bin/env python3
"""Assemble the published files from the authored inputs and the tables computed from the chain.

    python3 tools/build_data.py            # run from the repository root; writes into data/

Reads   inputs/list.csv           which blocks are on the list and how each got there
        inputs/calibration.csv    the three lists as read on 2026-12-30
        inputs/spends.csv         the spending transaction of each spent reward on the list, its block and that block's time
        inputs/notes.csv          hand-written chain facts added to an open question's note
        data/chain_0_55000.csv.gz     (tools/extract_chain.py chain)
        data/coinbase_status.csv.gz   (tools/extract_chain.py status) and data/tip.json
        data/scores_1_54316.csv.gz and data/score_fit.json    (tools/score.py)
        data/check_forms.txt, data/check_sensitivity.txt, data/check_known_answer.txt, data/check_list.txt
                                      (tools/check_*.py: hashed only)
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

VERSION = "1.3.0"
SOURCES = {
    "grogan": "github.com/jconorgrogan/satoshi-bitcoin-ledger at commit ebdaaf8 (2026-12-30), main list = HIGH + MED",
    "wicked": "wickedsmartbitcoin.com/patoshi_pattern, patoshi_blocks.csv generated 2026-12-30 04:20 UTC "
              "(sha256 d13761841d5a2dce0b3b19508c967d598fa3ff3716aafef73373d81981a6e02f), column patoshi_updated",
    "seed": "github.com/bensig/patoshi-addresses at commit 414637c, patoshi_pubkeys_COMPLETE.csv (21,953 blocks)",
}
# THE SPEED RULE (version 1.1, from Eli Nagar's issue #1): a block whose nonce is in an active lane and that implies
# SPEED_MHS or more over at least SPEED_SECS seconds is on the list. A block on no list that reaches OPEN_SPEED_MHS over
# the same time is listed as an open question.
SPEED_MHS, SPEED_SECS, OPEN_SPEED_MHS = 1.8, 60, 1.5
LIST_COLUMNS = ["height", "time_utc", "block_hash", "coinbase_txid", "vout", "value_btc", "pubkey", "address", "nonce",
                "extranonce", "lane", "implied_mhs", "agreed", "score", "score_cautious", "score_lists_low",
                "score_lists_runs", "one_neighbor", "grogan", "wicked", "basis", "weak", "fast", "on_run", "status", "spent_height", "spent_txid"]
OPEN_COLUMNS = ["height", "question", "on_list", "grogan", "wicked", "lane", "lane_status", "extranonce", "implied_mhs",
                "interval_s", "counter", "counter_fit", "run_mate", "run_mates_100", "run_others_100", "run_others_spent",
                "weak", "fast", "score", "score_cautious", "score_lists_low", "score_lists_runs", "one_neighbor",
                "as_if_disputed", "status", "note"]
# an OTHER block (nonce not in a lane in use) that reads so much like the pattern that it would score this or more if it
# were disputed is listed as an open question: the lane rule says it cannot be a pattern block, its readings say it is
READS_AS_PATTERN = 0.99


def is_fast(nonce, interval_s, lane_status, mhs=SPEED_MHS):
    """The speed rule, in whole numbers: nonce / seconds since the parent >= mhs million, over at least a minute, in a
    lane the pattern was still using"""
    return lane_status == "active" and int(interval_s) >= SPEED_SECS and int(nonce) * 10 >= int(round(mhs * 10)) * 1_000_000 * int(interval_s)


def is_weak(s):
    """disputed (in a lane in use and not on all three lists), with a score below one half"""
    return s["group"] == "disputed" and float(s["score"]) < 0.5


def is_on_run(s):
    """THE RUN RULE's trigger: the block has three or more run-mates within 100 heights, or two or more of which the
    nearest is within 25. Run-mates are as tools/score.py counts them: other blocks with the same start height, and
    none at all when the match is read as two counters crossing. The rule itself: a listed block with this flag must
    have at least one spent reward among that run's other blocks within 100 heights"""
    n, near = int(s["run_mates_100"]), s["run_mate"]
    return n >= 3 or (near != "" and int(near) <= 25 and n >= 2)


def D(*parts):
    return os.path.join(ROOT, *parts)


def read(path):
    with btc.open_in(path) as f:
        return list(csv.DictReader(f))


def btc_amount(sat):
    return f"{sat // 100_000_000}.{sat % 100_000_000:08d}"


def utc(ts):
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_utc(text):
    """is this a time as this repository prints one, 2009-01-09T02:54:25Z?"""
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ") == text
    except ValueError:
        return False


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


def note_for(r, others=None, lane_mates=()):
    """one plain line on why a block is an open question, from its readings. others = (how many of its run's other blocks
    lie within 100, how many of those were spent) for a block on a run. lane_mates = disputed blocks within 100 with the
    same start height"""
    why = []
    if r["lane_status"] == "outside":
        why.append("nonce outside every lane: not scored")
    elif r["lane_status"] == "retired":
        why.append(f"nonce in lane {r['lane']} after it was retired: not scored")
    if r["as_if_disputed"] != "" and float(r["as_if_disputed"]) >= READS_AS_PATTERN:
        why.append(f"would score {r['as_if_disputed']} if its nonce were in a lane in use")
    if r["counter"] == "far":
        why.append("no line block within 150 heights on both sides, so the counter cannot be read")
    elif r["counter_fit"] == "0":
        why.append("off the counter")
    elif r["counter"] == "edge":
        why.append("at a counter edge (a restart between its neighbors)")
    else:
        why.append("inside the counter")
    if r["counter"] != "far" and r["restarts_in_view"] != "0":
        why.append("a restart among the six line blocks around it")
    if r["one_neighbor"] == "1":
        why.append("its score crosses one half if the nearest line block on one side is taken away")
    if r["run_mate"] != "":
        why.append(f"shares its start height with {r['run_mates_100']} other block(s) within 100, the nearest {r['run_mate']} away"
                   + ("" if r["implied_mhs"] != "" and int(r["interval_s"]) >= 60 else " (its own rate, held under a minute, was not compared)"))
    elif int(r["run_mates_100_any_rate"]) > 0:
        why.append(f"{r['run_mates_100_any_rate']} other block(s) within 100 share its start height at under a third of its rate (two counters crossing)")
    if lane_mates:
        why.append("also shares its start height with disputed block(s) " + ", ".join(f"{x:,}" for x in lane_mates)
                   + ", which are in a lane and so are not counted as run-mates")
    if others is not None and others[0]:
        why.append(f"of that run's other {others[0]} block(s) within 100, {others[1]} spent")
    if r["implied_mhs"] == "":
        why.append("clock not after its parent's")
    else:
        why.append(f"implies {r['implied_mhs']} MH/s over {r['interval_s']} s")
    if int(r["height"]) < 2000:
        why.append("January 2009, where two counters overlap")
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
    for h, sp in spends.items():                             # a spend's time is its block's (version 1.3)
        sh = int(sp["spent_height"])
        if not is_utc(sp["spent_time_utc"]):
            raise SystemExit(f"block {h}: inputs/spends.csv has no UTC time for its spend ({sp['spent_time_utc']!r})")
        if sh in chain and utc(chain[sh]["time"]) != sp["spent_time_utc"]:
            raise SystemExit(f"block {h}: inputs/spends.csv gives block {sh} a time the chain table does not")
    notes = {int(r["height"]): r["note"] for r in read(D("inputs", "notes.csv"))}
    with open(D("data", "tip.json")) as f:
        tip = json.load(f)
    fast = {h: is_fast(chain[h]["nonce"], s["interval_s"], s["lane_status"]) for h, s in scores.items()}
    by_start = {}
    for h, s in scores.items():
        if s["group"] == "other":                            # another miner's block: the only kind that counts as a run-mate
            by_start.setdefault(s["start_height"], []).append(h)

    by_start_disputed = {}
    for h, s in scores.items():
        if s["group"] == "disputed":
            by_start_disputed.setdefault(s["start_height"], []).append(h)

    def lane_mates(h):
        """disputed blocks within 100 heights with h's start height: in a lane, so never counted as run-mates"""
        return sorted(x for x in by_start_disputed.get(scores[h]["start_height"], ()) if x != h and abs(x - h) <= 100)

    def run_others(h):
        """(the run's other blocks within 100 heights, at any rate; how many of them were spent)"""
        m = [x for x in by_start.get(scores[h]["start_height"], ()) if x != h and abs(x - h) <= 100]
        return len(m), sum(1 for x in m if not status[x])

    # ── the list ────────────────────────────────────────────────────────────────────────────────────────────────────────
    rows, total = [], 0
    for h in sorted(lst):
        c, s, k = chain[h], scores[h], cal.get(h, {})
        if c["out_type"] != "p2pk" or c["outputs"] != "1":
            raise SystemExit(f"block {h}: the coinbase is not one pay-to-public-key output")
        if s["lane_status"] != "active":
            raise SystemExit(f"block {h}: on the list but its nonce is not in an active lane")
        unspent = status[h]
        if unspent == (h in spends):
            raise SystemExit(f"block {h}: inputs/spends.csv and the node's answer disagree")
        if is_on_run(s) and run_others(h)[1] == 0:
            raise SystemExit(f"block {h}: on the list, on another miner's run, and none of that run's other blocks was spent")
        sp = spends.get(h, {})
        total += int(c["value_sat"])
        rows.append([h, utc(c["time"]), c["hash"], c["coinbase_txid"], 0, btc_amount(int(c["value_sat"])), c["pubkey"],
                     c["address"], c["nonce"], c["extranonce"], s["lane"], s["implied_mhs"], int(s["group"] == "agreed"),
                     s["score"], s["score_cautious"], s["score_lists_low"], s["score_lists_runs"], s["one_neighbor"],
                     k.get("grogan", ""),
                     k.get("wicked", "0"),
                     lst[h]["basis"], int(is_weak(s)),
                     int(fast[h]), int(is_on_run(s)), "unspent" if unspent else "spent", sp.get("spent_height", ""),
                     sp.get("spent_txid", "")])
    missing = sorted(h for h, f in fast.items() if f and h not in lst)
    if missing:
        raise SystemExit(f"the speed rule names blocks that are not on the list: {missing[:10]}")

    # ── the open questions ──────────────────────────────────────────────────────────────────────────────────────────────
    gmain = {h for h, r in cal.items() if r["grogan"] in ("high", "med")}
    wick = {h for h, r in cal.items() if r["wicked"] == "1"}
    oq = []

    def q(h, question):
        s, k = scores[h], cal.get(h, {})
        others = run_others(h) if is_on_run(s) else (0, 0)
        oq.append([h, question, int(h in lst), k.get("grogan", ""), k.get("wicked", "0"), s["lane"], s["lane_status"],
                   s["extranonce"], s["implied_mhs"], s["interval_s"], s["counter"], s["counter_fit"], s["run_mate"],
                   s["run_mates_100"], others[0] if is_on_run(s) else "", others[1] if is_on_run(s) else "",
                   int(is_weak(s)) if h in lst else "", int(fast[h]), s["score"], s["score_cautious"], s["score_lists_low"],
                   s["score_lists_runs"], s["one_neighbor"], s["as_if_disputed"], "unspent" if status[h] else "spent",
                   note_for(s, others if is_on_run(s) else None, lane_mates(h) if s["group"] == "disputed" else ())
                   + ("; " + notes[h] if h in notes else "")])

    for h in sorted(lst):
        s = scores[h]
        if is_on_run(s):
            q(h, "listed-on-a-run")
        elif is_weak(s):
            q(h, "listed-weak")
    for h in sorted((gmain | wick) - set(lst)):
        both = h in gmain and h in wick
        q(h, "candidate-both" if both else "candidate-grogan" if h in gmain else "candidate-wicked")
    for h in sorted(scores):
        s = scores[h]
        if h in lst or h in gmain or h in wick:
            continue
        if is_fast(chain[h]["nonce"], s["interval_s"], s["lane_status"], OPEN_SPEED_MHS):
            q(h, "unlisted-fast")
        elif s["score"] != "" and float(s["score"]) >= 0.5:
            q(h, "unlisted-high")
        elif s["as_if_disputed"] != "" and float(s["as_if_disputed"]) >= READS_AS_PATTERN:
            q(h, "other-reads-as-pattern")
    oq.sort(key=lambda r: (r[1], r[0]))
    stray = set(notes) - {r[0] for r in oq}
    if stray:
        raise SystemExit(f"inputs/notes.csv has a note for a block that is not an open question: {sorted(stray)}")

    # ── the manifest, without the file hashes ───────────────────────────────────────────────────────────────────────────
    col = {c: i for i, c in enumerate(LIST_COLUMNS)}
    n_unspent = sum(1 for r in rows if r[col["status"]] == "unspent")
    unspent_sat = sum(int(chain[r[0]]["value_sat"]) for r in rows if r[col["status"]] == "unspent")
    basis = {}
    for r in rows:
        basis[r[col["basis"]]] = basis.get(r[col["basis"]], 0) + 1
    questions = {}
    for r in oq:
        questions[r[1]] = questions.get(r[1], 0) + 1
    with open(D("data", "score_fit.json")) as f:
        fit = json.load(f)
    disputed = [s for s in scores.values() if s["group"] == "disputed"]
    high = [float(s["score"]) for s in disputed if float(s["score"]) >= 0.5]
    # found against expected in bands of the score, counted from the score file: an other block is placed by the score it
    # would get if it were disputed, and stands for `stands_for` other miners' blocks in the lanes
    edges = (0.0, 0.01, 0.2, 0.5, 0.8, 0.99, 1.0000001)
    check = []
    for lo, hi in zip(edges, edges[1:]):
        sc = [float(s["score"]) for s in disputed if lo <= float(s["score"]) < hi]
        ws = [float(s["stands_for"]) for s in scores.values() if s["group"] == "other" and lo <= float(s["as_if_disputed"]) < hi]
        check.append({"score_from": lo, "score_to": min(hi, 1.0), "found": len(sc), "others_expected": round(sum(ws), 1),
                      "mean_score": round(sum(sc) / len(sc), 3) if sc else None})
    manifest = {
        "version": VERSION,
        "blocks": len(rows), "first_block": rows[0][0], "last_block": rows[-1][0],
        "total_btc": btc_amount(total), "unspent": n_unspent, "unspent_btc": btc_amount(unspent_sat),
        "spent": len(rows) - n_unspent,
        "agreed_with_all_three_lists": sum(r[col["agreed"]] for r in rows), "weak": sum(r[col["weak"]] for r in rows),
        "fast": sum(r[col["fast"]] for r in rows), "on_run": sum(r[col["on_run"]] for r in rows),
        "score": {"disputed_blocks": len(disputed), "at_half_or_more": len(high),
                  "of_those_other_miners_by_their_scores": round(sum(1 - x for x in high), 1),
                  "change_side_without_one_neighbor": sum(1 for s in disputed if s["one_neighbor"] == "1"),
                  "at_half_or_more_but_under_it_with_other_lists": sum(1 for s in disputed if float(s["score"]) >= 0.5 > float(s["score_lists_low"])),
                  "sum_of_scores": round(sum(float(s["score"]) for s in disputed), 1),
                  "fitted": dict(zip(fit["numbers"], fit["values"])), "found_against_expected": check},
        "speed_rule": {"mhs": SPEED_MHS, "seconds": SPEED_SECS, "open_question_from_mhs": OPEN_SPEED_MHS},
        "basis": dict(sorted(basis.items())), "open_questions": dict(sorted(questions.items())),
        "status_at": tip, "sources": SOURCES,
    }
    return dict(list=rows, open=oq, manifest=manifest)


FILES = ["data/satoshi_blocks.csv", "data/satoshi_pubkeys.txt", "data/satoshi_addresses.txt", "data/open_questions.csv",
         "data/chain_0_55000.csv.gz", "data/coinbase_status.csv.gz", "data/scores_1_54316.csv.gz", "data/score_fit.json",
         "data/score_report.txt", "data/check_forms.txt", "data/check_sensitivity.txt", "data/check_known_answer.txt",
         "data/check_list.txt",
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
