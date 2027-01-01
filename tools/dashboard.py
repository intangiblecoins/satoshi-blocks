#!/usr/bin/env python3
"""Draw the list as one web page.

    python3 tools/dashboard.py                    # writes dashboard.html in the repository's folder; open it in a browser
    python3 tools/dashboard.py --out /tmp/x.html  # or anywhere else
    python3 tools/dashboard.py --open             # and open it when it is written

The page shows what the files here hold: the list and the bitcoin on it, when the blocks were mined, the three readings
(nonce lanes, the extra-nonce counter, implied hash rate), how the list was made and how it compares with the other
lists, the score of the blocks in dispute, a lookup of any block from 1 to the last block of the list, the open
questions, every spend of a reward on the list, and the version history.

It is one file with no outside parts: the styles, the script and the data ride inside it, and it asks the network for
nothing. Block and transaction links go to mempool.space. It prints no public key and no address.

Reads   data/manifest.json, data/satoshi_blocks.csv, data/chain_0_55000.csv.gz, data/scores_1_54316.csv.gz,
        data/coinbase_status.csv.gz, data/open_questions.csv, inputs/changes.csv, inputs/calibration.csv,
        inputs/spends.csv, CHANGELOG.md
Writes  dashboard.html (or --out)

Every total on the page is counted again here and compared with data/manifest.json before anything is drawn. If one
differs the page is not written: run `python3 verify.py` to see what is wrong with the files.

Python 3.9+ standard library only.
"""
import argparse
import collections
import csv
import datetime as dt
import gzip
import hashlib
import html
import io
import json
import math
import os
import re
import sys

REPO_URL = "github.com/intangiblecoins/satoshi-blocks"
MEMPOOL = "https://mempool.space"
SCHEMA = 1                                    # the shape of the data collect() returns
MAX_SUPPLY_BTC = 21_000_000
N_LANES = 27                                  # 65,536 / 2,500 = 26.2: lanes 0 to 25 are whole, lane 26 is the remainder
RATE_LO, RATE_PER_DECADE, RATE_DECADES = -2, 4, 5      # the hash-rate histogram: 0.01 to 1,000 MH/s, 4 bins a decade
GROGAN = ("", "high", "med", "borderline")    # the labels of Conor Grogan's ledger, as the lookup data numbers them
GROUPS = ("other", "agreed", "disputed")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")

# the page's colours
BG, BG_ELEV, BG_ELEV2 = "#0d1117", "#161b22", "#1c222b"
BORDER, BORDER_HI = "#21262d", "#30363d"
TEXT, TEXT_HI, MUTED, SUBTLE = "#c9d1d9", "#f0f6fc", "#8b949e", "#6e7681"
ORANGE, YELLOW, GREEN = "#ff6400", "#ffe300", "#00ce84"

WM = "\ue000"         # stands for the faint mark behind every chart until render() puts the site's own text there

# What surrounds the page's own content. A site that serves the page passes its own (render's `site`)
SITE = {
    "title": "Satoshi blocks",         # the browser tab
    "head": "",                        # further tags for <head>; "{description}" becomes the page's description
    "top": "",                         # the bar above the title, as HTML; "" draws a plain one with a link to the repository
    "watermark": "satoshi-blocks",     # the faint mark behind every chart
    "files": ".",                      # where the repository's files are, as a link prefix
    "foot": ("Drawn by <code>tools/dashboard.py</code> from the files of this copy of the repository.",),
                                       # further paragraphs for the foot of the page, each already HTML
    "lookup_src": "",                  # where the script fetches the lookup data when it is not inside the page
}


class Problem(Exception):
    """a check failed: nothing is drawn"""


def need(cond, msg):
    if not cond:
        raise Problem(msg)


# ── reading the repository's files ────────────────────────────────────────────────────────────────────────────────────
class Local:
    """The files of a copy of the repository on disk. collect() asks a source for four things: rows(path), text(path),
    the manifest, and the last block of each nonce lane"""

    def __init__(self, root):
        self.root = root
        with open(os.path.join(root, "data", "manifest.json")) as f:
            self.manifest = json.load(f)
        self.source = {"repo": REPO_URL}

    def text(self, path):
        full = os.path.join(self.root, *path.split("/"))
        with (gzip.open(full, "rt", newline="") if path.endswith(".gz") else open(full, newline="")) as f:
            return f.read()

    def rows(self, path):
        return list(csv.DictReader(io.StringIO(self.text(path))))

    def lane_last(self):
        sys.path.insert(0, os.path.join(self.root, "tools"))
        import btc                           # the repository's own table of when each lane was retired
        return dict(btc.LANE_LAST)


def dumps(data):
    """the data as text, the same bytes for the same data"""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


# ── the data: every number the page prints, from the repository's files ──────────────────────────────────────────────
def lane_index(nonce: int) -> int:
    """the repository's own reading (tools/btc.py nonce_lane): the nonce's bytes in header order, over 2,500 x 65,536"""
    return int.from_bytes(int(nonce).to_bytes(4, "little"), "big") // 163_840_000


def plain(md: str) -> str:
    """a line of the repository's Markdown as plain text: links keep their words, code and bold lose their marks"""
    md = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    return re.sub(r"\s+", " ", md.replace("`", "").replace("**", "")).strip()


def changelog(text, man):
    """CHANGELOG.md: each version's date and opening paragraph, and the table of dated changes"""
    versions, steps = [], []
    for m in re.finditer(r"^## (\d+\.\d+\.\d+) \((\d{4}-\d{2}-\d{2}|unreleased)\)\n\n(.+?)\n\n(.*?)(?=^## |\Z)", text, re.M | re.S):
        ver, date, first, rest = m.groups()
        n = re.search(r"^- \*{0,2}([\d,]+) blocks\b", rest, re.M)          # the entry's own count, when it leads a bullet
        versions.append({"version": ver, "date": "" if date == "unreleased" else date, "summary": plain(first),
                         "blocks": int(n.group(1).replace(",", "")) if n else None})
    need(versions and versions[0]["version"] == man["version"], "the changelog's newest entry is not this version")
    stated = next((v["blocks"] for v in versions if v["blocks"]), None)      # an entry that moves no block states no count
    need(stated == man["blocks"], "the changelog's latest block count differs from the manifest")
    table = text.split("## How the list reached this point", 1)
    need(len(table) == 2, "the changelog has no table of dated changes")
    for line in table[1].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and re.fullmatch(r"[\d,]+", cells[3]):
            num = lambda c: int(c.replace(",", "")) if c else 0                              # noqa: E731
            need(cells[0] == "" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", cells[0]), f"changelog table: date {cells[0]!r}")
            steps.append({"date": cells[0], "removed": num(cells[1]), "added": num(cells[2]), "blocks": num(cells[3]),
                          "what": plain(cells[4])})
    need(len(steps) >= 2 and steps[0]["date"] == "", "the changelog table does not begin with the starting list")
    return {"versions": versions, "steps": steps}


def week_start(ts: int) -> dt.date:
    d = dt.datetime.fromtimestamp(ts, dt.timezone.utc).date()
    return d - dt.timedelta(days=d.weekday())


def fnum(s):
    return float(s) if s not in ("", None) else None


def utc(ts) -> str:
    """a block's Unix time as the repository prints it, 2009-01-09T02:54:25Z"""
    return dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def spend_row(r: dict, mined: dict, chain: dict) -> dict:
    """One row of inputs/spends.csv as the page's data. `mined` = the list's row of that block, `chain` = the chain
    table by height. The file's `spent_time_utc` (the time of the block of the spend: in the repository from version
    1.3) is passed on as `spent_time` when the file has the column; it must be a UTC time later than the reward's own
    block, and where the block of the spend is in the chain table it must be that block's time. A file without the
    column gives a row without the key, and the page then prints block heights only"""
    h = int(r["height"])
    need(re.fullmatch(r"[0-9a-f]{64}", r["spent_txid"]), f"spend of block {h}: not a transaction id")
    out = {"height": h, "hash": chain[h]["hash"], "date": mined["time_utc"][:10], "btc": mined["value_btc"],
           "spent_height": int(r["spent_height"]), "spent_txid": r["spent_txid"]}
    when = r.get("spent_time_utc")
    if when is not None:
        need(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", when), f"spend of block {h}: {when!r} is not a UTC time")
        need(when > mined["time_utc"], f"spend of block {h}: dated {when}, not after its own block ({mined['time_utc']})")
        if out["spent_height"] in chain:
            need(utc(chain[out["spent_height"]]["time"]) == when,
                 f"spend of block {h}: block {out['spent_height']} has another time in the chain table")
        out["spent_time"] = when
    return out


def collect(src):
    """(the page's data, the lookup's data as text) from a source of the repository's files (see Local). Every
    total is counted here and compared with the manifest; a difference raises Problem"""
    man = src.manifest
    lst = src.rows("data/satoshi_blocks.csv")
    chain = src.rows("data/chain_0_55000.csv.gz")
    scores = src.rows("data/scores_1_54316.csv.gz")
    status = src.rows("data/coinbase_status.csv.gz")
    oq = src.rows("data/open_questions.csv")
    changes = src.rows("inputs/changes.csv")
    cal = src.rows("inputs/calibration.csv")
    spends = src.rows("inputs/spends.csv")
    last = int(man["last_block"])

    # ── the list, against the manifest ────────────────────────────────────────────────────────────────────────────────
    on = [int(r["height"]) for r in lst]
    on_set = set(on)
    need(on == sorted(on) and len(on_set) == len(on) == man["blocks"], "the list's heights are not the manifest's count")
    need((on[0], on[-1]) == (man["first_block"], man["last_block"]), "first / last block differ from the manifest")
    sat = lambda s: int(round(float(s) * 1e8))                                              # noqa: E731
    total = sum(sat(r["value_btc"]) for r in lst)
    unspent_rows = [r for r in lst if r["status"] == "unspent"]
    spent_rows = [r for r in lst if r["status"] == "spent"]
    need(len(unspent_rows) + len(spent_rows) == len(lst), "a list row is neither spent nor unspent")
    need(total == sat(man["total_btc"]), "total BTC differs from the manifest")
    need(len(unspent_rows) == man["unspent"] and len(spent_rows) == man["spent"], "spent / unspent counts differ")
    unspent_sat = sum(sat(r["value_btc"]) for r in unspent_rows)
    need(unspent_sat == sat(man["unspent_btc"]), "unspent BTC differs from the manifest")
    for key in ("weak", "fast", "on_run"):
        need(sum(r[key] == "1" for r in lst) == man[key], f"flag {key} differs from the manifest")
    basis = collections.Counter(r["basis"] for r in lst)
    need(dict(basis) == man["basis"], "the list's basis counts differ from the manifest")
    need({int(r["height"]) for r in spent_rows} == {int(r["height"]) for r in spends}, "spends.csv is not the spent rows")

    # ── every block 1..last: time, nonce lane, extra nonce, implied rate ──────────────────────────────────────────────
    by_h = {int(r["height"]): r for r in chain}
    need(all(h in by_h for h in range(1, last + 1)), "the chain file has a gap")
    sc = {int(r["height"]): r for r in scores}
    need(sorted(sc) == list(range(1, last + 1)), "the scores file is not blocks 1 to the last block")
    for r in lst:                                                # the published lane equals the reading done here
        need(f"S{lane_index(int(r['nonce']))}" == r["lane"], f"lane of block {r['height']} differs")
        need(int(by_h[int(r["height"])]["nonce"]) == int(r["nonce"]), f"nonce of block {r['height']} differs")
    lanes = {"listed": [0] * N_LANES, "other": [0] * N_LANES}
    weeks = collections.OrderedDict()
    months = collections.OrderedDict()
    rule_mhs, rule_s = float(man["speed_rule"]["mhs"]), int(man["speed_rule"]["seconds"])
    fast_outside = 0                 # blocks of the group "other" that reach the speed rule's rate over its minute
    extranonce = []
    n_edges = RATE_PER_DECADE * RATE_DECADES
    rate = {"listed": [0] * (n_edges + 2), "other": [0] * (n_edges + 2)}       # [under, the bins…, over]
    no_rate = {"listed": 0, "other": 0}
    for h in range(1, last + 1):
        c = by_h[h]
        k = "listed" if h in on_set else "other"
        li = lane_index(int(c["nonce"]))
        need(0 <= li < N_LANES, f"lane index {li} at block {h}")
        lanes[k][li] += 1
        w = weeks.setdefault(week_start(int(c["time"])).isoformat(), {"listed": 0, "other": 0, "listed_sat": 0})
        w[k] += 1
        if k == "listed":
            w["listed_sat"] += int(c["value_sat"])
        mo = months.setdefault(dt.datetime.fromtimestamp(int(c["time"]), dt.timezone.utc).strftime("%Y-%m"),
                               {"listed": 0, "other": 0})
        mo[k] += 1
        gap = int(sc[h]["interval_s"]) if sc[h]["interval_s"] not in ("", None) else 0
        if sc[h]["group"] == "other" and gap >= rule_s and int(c["nonce"]) >= rule_mhs * 1e6 * gap:
            fast_outside += 1
        need(c["extranonce"] == sc[h]["extranonce"], f"extra nonce of block {h} differs between the two files")
        extranonce.append(int(c["extranonce"]) if c["extranonce"] != "" else -1)
        mhs = fnum(sc[h]["implied_mhs"])
        if mhs is None or mhs <= 0:
            no_rate[k] += 1
        else:
            b = math.floor((math.log10(mhs) - RATE_LO) * RATE_PER_DECADE)
            rate[k][0 if b < 0 else n_edges + 1 if b >= n_edges else b + 1] += 1
    need(sum(lanes["listed"]) == len(on) and sum(lanes["listed"]) + sum(lanes["other"]) == last, "lane counts do not add up")
    need(sum(w["listed_sat"] for w in weeks.values()) == total, "weekly BTC does not sum to the total")
    wk = sorted(weeks)
    mk = sorted(months)
    need(sum(months[m]["listed"] for m in mk) == len(on), "monthly counts do not sum to the list")
    need(wk == list(weeks), "blocks are not in time order by week")          # block times wobble, weeks must not

    ll = {int(k): int(v) for k, v in src.lane_last().items()}
    need(set(ll) == {0, 2, 3, 4, 5}, "unexpected lanes: " + str(sorted(ll)))
    in_use = {n: 0 for n in ll}                                    # a cross-check of the retirement table on the list
    for r in lst:
        n = lane_index(int(r["nonce"]))
        need(int(r["height"]) <= ll[n], f"block {r['height']} is on the list in lane S{n} after its retirement")
        in_use[n] += 1

    # ── the three lists ───────────────────────────────────────────────────────────────────────────────────────────────
    grogan = {int(r["height"]) for r in cal if r["grogan"] in ("high", "med")}
    wicked = {int(r["height"]) for r in cal if r["wicked"] == "1"}
    first_change = {}
    for c in changes:
        first_change.setdefault(int(c["height"]), c["action"])
    seed = {h for h in on_set if h not in first_change or first_change[h] == "removed"} | \
           {h for h, a in first_change.items() if a == "removed"}
    need(len(seed) == 21953, f"the starting list works out to {len(seed)} blocks, not 21,953")

    def versus(name, url, theirs, note=""):
        both = len(on_set & theirs)
        return {"name": name, "url": url, "blocks": len(theirs), "both": both, "only_mine": len(on_set) - both,
                "only_theirs": len(theirs) - both, "note": note}

    compare = [
        versus("Conor Grogan, main list", "https://github.com/jconorgrogan/satoshi-bitcoin-ledger", grogan,
               man["sources"]["grogan"]),
        versus("Wicked, updated list", "https://wickedsmartbitcoin.com/patoshi_pattern", wicked, man["sources"]["wicked"]),
        versus("Ben Sigman (the starting list)", "https://github.com/bensig/patoshi-addresses", seed, man["sources"]["seed"]),
    ]
    all_three = len(on_set & grogan & wicked)
    any_of_three = len(on_set | grogan | wicked)

    # ── the changes, step by step ─────────────────────────────────────────────────────────────────────────────────────
    steps, n = [], len(seed)
    for c in changes:
        key = (c["date"], c["rule"])
        if not steps or (steps[-1]["date"], steps[-1]["rule"]) != key:
            steps.append({"date": c["date"], "rule": c["rule"], "added": 0, "removed": 0, "restored": 0, "after": n})
        need(c["action"] in ("added", "removed", "restored"), f"unknown action {c['action']!r}")
        steps[-1][c["action"]] += 1
        n += -1 if c["action"] == "removed" else 1
        steps[-1]["after"] = n
    need(n == len(on), f"the changes replay to {n} blocks, not {len(on)}")
    log = changelog(src.text("CHANGELOG.md"), man)
    need(log["steps"][0]["blocks"] == len(seed) and log["steps"][-1]["blocks"] == len(on), "the changelog table's ends differ")
    prev = log["steps"][0]["blocks"]
    for st in log["steps"][1:]:                       # every row's arithmetic, and its total against the changes file
        need(prev - st["removed"] + st["added"] == st["blocks"], f"changelog table, {st['date']}: the row does not add up")
        prev = st["blocks"]
    need(sum(st["removed"] for st in log["steps"]) == sum(x["removed"] for x in steps)
         and sum(st["added"] for st in log["steps"]) == sum(x["added"] + x["restored"] for x in steps),
         "the changelog table's totals differ from inputs/changes.csv")
    reached, k = [len(seed)] + [x["after"] for x in steps], 0
    for st in log["steps"]:                           # and its running totals are the replay's, in order
        while k < len(reached) and reached[k] != st["blocks"]:
            k += 1
        need(k < len(reached), f"changelog table: {st['blocks']:,} blocks is never reached by the changes file")
    diff = {"grogan": {"only_mine": sorted(on_set - grogan), "only_theirs": sorted(grogan - on_set)},
            "wicked": {"only_mine": sorted(on_set - wicked), "only_theirs": sorted(wicked - on_set)}}
    # the stretch of January 2009 where this list keeps blocks that Conor Grogan's ledger sets aside (two counters ran
    # side by side below block 2,000): from the first such block to the last
    early = [h for h in diff["grogan"]["only_mine"] if h < 2000 and h > 1000]
    need(len(early) >= 2, "no early blocks kept against Conor Grogan's ledger")
    utc_day = lambda h: dt.datetime.fromtimestamp(int(by_h[h]["time"]), dt.timezone.utc).date().isoformat()   # noqa: E731
    january = {"from": early[0], "to": early[-1], "from_day": utc_day(early[0]), "to_day": utc_day(early[-1]),
               "kept": len(early)}

    # ── the score's bands ─────────────────────────────────────────────────────────────────────────────────────────────
    unspent_at = {int(r["height"]): r["unspent"] == "1" for r in status}
    disputed = [(h, float(r["score"])) for h, r in sc.items() if r["group"] == "disputed"]
    need(len(disputed) == man["score"]["disputed_blocks"], "disputed count differs from the manifest")
    need(sum(s >= 0.5 for _h, s in disputed) == man["score"]["at_half_or_more"], "blocks at one half or more differ")
    bands = []
    for b in man["score"]["found_against_expected"]:
        lo, hi = b["score_from"], b["score_to"]
        inb = [h for h, s in disputed if lo <= s < hi or (hi == 1.0 and s == 1.0)]
        need(len(inb) == b["found"], f"band {lo}-{hi}: {len(inb)} blocks here, {b['found']} in the manifest")
        bands.append({"from": lo, "to": hi, "found": b["found"], "others_expected": b["others_expected"],
                      "on_list": sum(h in on_set for h in inb), "unspent": sum(unspent_at[h] for h in inb)})
    groups = collections.Counter(r["group"] for r in scores)

    by_list = {int(r["height"]): r for r in lst}

    # ── open questions ────────────────────────────────────────────────────────────────────────────────────────────────
    oq_counts = collections.Counter(r["question"] for r in oq)
    need(dict(oq_counts) == man["open_questions"], "open-question counts differ from the manifest")
    keep = ("question", "grogan", "lane", "lane_status", "counter", "status", "note")
    questions = []
    for r in oq:
        h = int(r["height"])
        c = by_h[h]
        q = {k: r[k] for k in keep}
        q.update(height=h, hash=c["hash"], date=dt.datetime.fromtimestamp(int(c["time"]), dt.timezone.utc).date().isoformat(),
                 on_list=r["on_list"] == "1", wicked=r["wicked"] == "1", extranonce=int(r["extranonce"]),
                 mhs=fnum(r["implied_mhs"]), interval_s=int(r["interval_s"]) if r["interval_s"] else None,
                 counter_fit=None if r["counter_fit"] == "" else r["counter_fit"] == "1",
                 run_mates=int(r["run_mates_100"] or 0),
                 run_others=int(r["run_others_100"]) if r["run_others_100"] else None,
                 run_others_spent=int(r["run_others_spent"]) if r["run_others_spent"] else None,
                 score=fnum(r["score"]), score_low=fnum(r["score_lists_low"]), as_if=fnum(r["as_if_disputed"]))
        need(q["on_list"] == (h in on_set), f"open question {h}: on_list differs from the list")
        questions.append(q)

    spent = [spend_row(r, by_list[int(r["height"])], by_h) for r in spends]
    need(len({("spent_time" in x) for x in spent}) <= 1, "some spends have a time and some do not")

    # ── the block lookup's data: every block 1..last, column by column ───────────────────────────────────────────────
    basis_names = sorted(basis)
    label = {int(r["height"]): r["grogan"] for r in cal}
    times, code, mhs_k, lane_col, score_k = [], [], [], [], {}
    for h in range(1, last + 1):
        c, r = by_h[h], sc[h]
        li = lane_index(int(c["nonce"]))
        st = "outside" if li not in ll else ("active" if h <= ll[li] else "retired")
        need(st == r["lane_status"], f"lane status of block {h} differs from the scores file")
        gap = 600 if h == 1 else int(c["time"]) - int(by_h[h - 1]["time"])
        need(int(r["interval_s"]) == gap, f"interval of block {h} differs from the scores file")
        m = fnum(r["implied_mhs"])
        mhs_k.append(-1 if m is None else int(round(m * 1000)))
        row = by_list.get(h)
        need(label.get(h, "") in GROGAN, f"unknown label {label.get(h)!r} at block {h}")
        code.append((h in on_set) | (h in wicked) << 1 | unspent_at[h] << 2 | GROGAN.index(label.get(h, "")) << 3
                    | GROUPS.index(r["group"]) << 5
                    | (bool(row) and row["weak"] == "1") << 7 | (bool(row) and row["fast"] == "1") << 8
                    | (bool(row) and row["on_run"] == "1") << 9 | ((basis_names.index(row["basis"]) + 1) if row else 0) << 10)
        times.append(int(c["time"]))
        lane_col.append(li)
        if r["group"] == "disputed":
            score_k[str(h)] = int(round(float(r["score"]) * 100000))      # five places, as the scores file prints it
    look = {"schema": SCHEMA, "version": man["version"], "last": last, "tip": man["status_at"]["tip_height"],
            "t0": times[0], "dt": [b - a for a, b in zip(times, times[1:])], "lane": lane_col, "en": extranonce,
            "mhs": mhs_k, "code": code, "score": score_k, "basis": basis_names,
            "lane_last": {str(k): v for k, v in sorted(ll.items())}, "grogan": list(GROGAN), "groups": list(GROUPS)}
    look_text = dumps(look)

    day = lambda r: r["time_utc"][:10]                                                      # noqa: E731
    tip = man["status_at"]
    need(re.fullmatch(r"[0-9a-f]{64}", tip["tip_hash"]), "the tip hash is not a block hash")
    return {
        "schema": SCHEMA,
        "source": dict(src.source, version=man["version"]),
        "totals": {"blocks": len(on), "first_block": on[0], "last_block": on[-1], "first_day": day(lst[0]),
                   "last_day": day(lst[-1]), "total_sat": total, "unspent": len(unspent_rows), "unspent_sat": unspent_sat,
                   "spent": len(spent_rows), "spent_sat": total - unspent_sat, "weak": man["weak"], "fast": man["fast"],
                   "on_run": man["on_run"], "agreed": man["agreed_with_all_three_lists"], "on_both_others": all_three,
                   "any_of_three": any_of_three, "blocks_in_range": last, "seed_blocks": len(seed),
                   "added": sum(s["added"] + s["restored"] for s in steps), "removed": sum(s["removed"] for s in steps),
                   "restored": sum(s["restored"] for s in steps)},
        "tip": {"height": tip["tip_height"], "hash": tip["tip_hash"], "read_utc": tip["read_utc"]},
        "weeks": {"start": wk, "listed": [weeks[w]["listed"] for w in wk], "other": [weeks[w]["other"] for w in wk],
                  "listed_sat": [weeks[w]["listed_sat"] for w in wk]},
        "months": {"month": mk, "listed": [months[m]["listed"] for m in mk], "other": [months[m]["other"] for m in mk]},
        "lanes": {"listed": lanes["listed"], "other": lanes["other"],
                  "last": {f"S{k}": v for k, v in sorted(ll.items())}, "on_list": {f"S{k}": v for k, v in sorted(in_use.items())}},
        "rate": {"lo": RATE_LO, "per_decade": RATE_PER_DECADE, "decades": RATE_DECADES, "listed": rate["listed"],
                 "other": rate["other"], "no_rate": no_rate},
        "extranonce": extranonce,
        "listed": on,
        "basis": dict(sorted(basis.items())),
        "steps": steps,
        "compare": compare,
        "diff": diff,
        "january": january,
        "changelog": log,
        "score": {"groups": dict(sorted(groups.items())), "disputed": len(disputed),
                  "at_half": man["score"]["at_half_or_more"],
                  "at_half_on_list": sum(h in on_set for h, s in disputed if s >= 0.5),
                  "at_half_unspent": sum(unspent_at[h] for h, s in disputed if s >= 0.5),
                  "bands": bands},
        "speed_rule": dict(man["speed_rule"], fast_outside=fast_outside, outside=groups["other"]),
        "open_questions": questions,
        "open_question_counts": dict(sorted(oq_counts.items())),
        "spends": spent,
        "lookup": {"sha256": hashlib.sha256(look_text.encode()).hexdigest(), "bytes": len(look_text)},
    }, look_text


# ── the page's words, scripts and styles ─────────────────────────────────────────────────────────────────────────────
JS_HOVER = r"""
(function () {
  var tip = document.getElementById('tip'), NS = 'http://www.w3.org/2000/svg', D = {}, live = null;
  var fmtDay = new Intl.DateTimeFormat('en-US', {timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric'});
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function data(id) { if (!(id in D)) { var s = document.getElementById('cd-' + id); D[id] = s ? JSON.parse(s.textContent) : null; } return D[id]; }
  function num(v, d) {
    if (d.f === 'pct') return v.toFixed(1) + '%';
    return Math.round(v).toLocaleString('en-US') + (d.w ? ' ' + d.w : '');
  }
  function place(x, y) {
    tip.style.display = 'block';
    var w = tip.offsetWidth, h = tip.offsetHeight, l = x + 14, t = y + 16;
    if (l + w > window.innerWidth - 8) l = x - w - 14;
    if (l < 8) l = 8;
    if (t + h > window.innerHeight - 8) t = y - h - 16;
    if (t < 8) t = 8;
    tip.style.left = l + 'px'; tip.style.top = t + 'px';
  }
  function hide() {
    tip.style.display = 'none';
    if (live) { var m = live.querySelectorAll('.xh,.xd'); for (var i = 0; i < m.length; i++) m[i].style.display = 'none'; live = null; }
  }
  function line(color, value, name, cls) {
    var r = el('div', 'r' + (cls ? ' ' + cls : ''));
    var k = el('i'); if (color) k.style.background = color; else k.style.visibility = 'hidden';
    r.appendChild(k); r.appendChild(el('b', null, value)); r.appendChild(el('span', null, name));
    return r;
  }
  function mark(svg, cls, tag) { var m = svg.querySelector('.' + cls); if (!m) { m = document.createElementNS(NS, tag); m.setAttribute('class', cls); svg.appendChild(m); } m.style.display = ''; return m; }
  function chart(svg, ev) {
    var d = data(svg.getAttribute('data-c')); if (!d) return;
    var g = svg.getAttribute('data-g').split(',').map(Number), W = g[0], H = g[1], ML = g[2], MR = g[3], MT = g[4], MB = g[5];
    var box = svg.getBoundingClientRect(), t = d.t, n = t.length, span = (t[n - 1] - t[0]) || 1;
    var f = Math.max(0, Math.min(1, ((ev.clientX - box.left) / box.width * W - ML) / (W - ML - MR)));
    var want = t[0] + f * span, lo = 0, hi = n - 1;
    while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (t[mid] < want) lo = mid; else hi = mid; }
    var i = (want - t[lo] <= t[hi] - want) ? lo : hi, x = ML + (t[i] - t[0]) / span * (W - ML - MR);
    if (live && live !== svg) hide();
    live = svg;
    var xh = mark(svg, 'xh', 'line');
    xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('y1', MT); xh.setAttribute('y2', H - MB);
    tip.textContent = '';
    tip.appendChild(el('div', 'd', fmtDay.format(new Date(t[i] * 864e5))));
    var share = svg.getAttribute('data-k') === 'share', sum = 0, k;
    for (k = 0; k < d.s.length; k++) sum += d.s[k][2][i];
    if (d.line) {
      var v = d.s[0][2][i], dot = mark(svg, 'xd', 'circle');
      dot.setAttribute('cx', x); dot.setAttribute('cy', MT + (1 - (v - d.base) / (d.top - d.base)) * (H - MT - MB));
      dot.setAttribute('r', 4); dot.setAttribute('fill', d.s[0][1]);
      tip.appendChild(line(d.s[0][1], num(v, d), d.s[0][0]));
    } else {
      for (k = d.s.length - 1; k >= 0; k--) {           /* top of the stack first, as drawn */
        var val = d.s[k][2][i];
        tip.appendChild(line(d.s[k][1], share ? (sum ? (val / sum * 100).toFixed(1) : '0.0') + '%' : num(val, d), d.s[k][0]));
      }
      if (d.tot && !share && d.s.length > 1) tip.appendChild(line(null, num(sum, d), 'Total', 't'));
    }
    place(ev.clientX, ev.clientY);
  }
  function bar(node, x, y) {
    if (live) hide();
    var rows = (node.getAttribute('data-tip') || '').split('\n');
    tip.textContent = '';
    for (var i = 0; i < rows.length; i++) if (rows[i]) tip.appendChild(el('div', i === 0 ? 'd' : i === 1 ? 'v' : 'm', rows[i]));
    place(x, y);
  }
  function over(ev) {
    var node = ev.target, svg = node.closest ? node.closest('svg[data-c]') : null;
    if (svg) return chart(svg, ev);
    var b = node.closest ? node.closest('[data-tip]') : null;
    if (b) return bar(b, ev.clientX, ev.clientY);
    hide();
  }
  document.addEventListener('pointermove', over);
  document.addEventListener('pointerdown', over);
  document.addEventListener('pointercancel', hide);
  document.addEventListener('pointerleave', hide);
  window.addEventListener('scroll', hide, {passive: true});
  window.addEventListener('blur', hide);
  document.addEventListener('focusin', function (ev) {
    var b = ev.target.closest ? ev.target.closest('[data-tip]') : null;
    if (b) { var r = ev.target.getBoundingClientRect(); bar(b, r.left + r.width / 2, r.bottom); }
  });
  document.addEventListener('focusout', hide);
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') hide(); });
})();
"""


LISTED = ("On the list", ORANGE)
OTHERS = ("Not on the list", SUBTLE)

# an open question's category → (the chip's short name, what it means)
QUESTIONS = {
    "listed-on-a-run": ("On the list, on a run", "On the list, and on another miner's run of blocks"),
    "listed-weak": ("On the list, low score", "On the list, in dispute, and scoring below one half"),
    "candidate-both": ("On both other lists", "On Conor Grogan's list and on Wicked's, not on this one"),
    "candidate-grogan": ("On Grogan's list only", "On Conor Grogan's main list, not on this one"),
    "candidate-wicked": ("On Wicked's list only", "On Wicked's list, not on this one"),
    "unlisted-fast": ("On no list, fast", "On no list, in a lane in use, 1.5 MH/s or more over at least a minute"),
    "unlisted-high": ("On no list, high score", "On no list, scoring one half or more"),
    "other-reads-as-pattern": ("On no list, outside the lanes", "On no list, nonce outside every lane, reads like the pattern otherwise"),
}
# The block lookup's words. They ride in the page as one inert JSON block (`lk-cfg`), and BOTH twins read them from
# there: lookup_view below and SBL.view in JS_LOOKUP. Change the twins together (the test runs both in node)
LOOKUP_WORDS = {
    "basis": {
        "seed": "on the starting list",
        "seed-restored": "on the starting list, removed, then put back",
        "audit-2026-12-07": "added by the audit of Dec. 7, 2026",
        "comparison-2026-12-30": "added on Dec. 30, 2026, after the comparison with Conor Grogan's list",
        "score-2026-12-30": "added on Dec. 30, 2026, on its score",
        "cospend-2026-12-30": "added on Dec. 30, 2026: spent in one transaction with other rewards on the list",
        "speed-2026-12-30": "added on Dec. 30, 2026, by the speed rule",
        "run-2026-12-31": "added on Dec. 31, 2026, by the run rule",
    },
    "grogan": ["not on his ledger", "on his main list (high)", "on his main list (med)", "borderline, not on his main list"],
    "wicked": ["not on his list", "on his list"],
    "groups": ["Other: its nonce is not in a lane in use", "Agreed: in a lane in use and on all three lists",
               "In dispute: in a lane in use, not on all three lists"],
    "flags": ["scores below one half", "passes the speed rule", "sits on another miner's run"],
}

JS_TABLE = r"""
(function () {
  var box = document.getElementById('oq'); if (!box) return;
  var chips = box.querySelectorAll('button[data-oq]'), rows = box.querySelectorAll('.q[data-q]'), n = document.getElementById('oq-n');
  function show(q) {
    var k = 0, i;
    for (i = 0; i < rows.length; i++) { var on = q === 'all' || rows[i].getAttribute('data-q') === q; rows[i].hidden = !on; if (on) k++; }
    for (i = 0; i < chips.length; i++) chips[i].setAttribute('aria-pressed', chips[i].getAttribute('data-oq') === q ? 'true' : 'false');
    if (n) n.textContent = k === rows.length ? 'All ' + k + ' blocks' : k + ' of ' + rows.length + ' blocks';
  }
  box.addEventListener('click', function (ev) {
    var c = ev.target.closest ? ev.target.closest('button[data-oq]') : null;
    if (c) show(c.getAttribute('data-oq'));
  });
})();
"""
# The block lookup. SBL.view is the script twin of lookup_view: the same rows, the same strings, from the same file
JS_LOOKUP = r"""
var SBL = (function () {
  function sep(n) { return (n < 0 ? '-' : '') + String(Math.abs(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function k3(k) { return sep(Math.floor(k / 1000)) + '.' + ('00' + (k % 1000)).slice(-3); }
  function k5(k) { return Math.floor(k / 100000) + '.' + ('0000' + (k % 100000)).slice(-5); }
  function times(lk) {
    if (!lk._t) { var t = [lk.t0], i; for (i = 0; i < lk.dt.length; i++) t.push(t[i] + lk.dt[i]); lk._t = t; }
    return lk._t;
  }
  function view(lk, cfg, h) {
    var i = h - 1, c = lk.code[i], on = c & 1, basis = (c >> 10) & 15, lane = lk.lane[i], out = [], flags = [], k;
    var last = lk.lane_last[String(lane)], gap = h === 1 ? 600 : lk.dt[i - 1], m = lk.mhs[i], s = lk.score[String(h)];
    out.push(['Mined', new Date(times(lk)[i] * 1000).toISOString().slice(0, 16).replace('T', ' ') + ' UTC']);
    for (k = 0; k < 3; k++) if ((c >> (7 + k)) & 1) flags.push(cfg.flags[k]);
    if (on) {
      var name = lk.basis[basis - 1], how = cfg.basis[name] || name;
      out.push(['This list', 'On the list: ' + [how].concat(flags).join('; ')]);
    } else out.push(['This list', 'Not on the list']);
    out.push(['Other lists', 'Conor Grogan: ' + cfg.grogan[(c >> 3) & 3] + ' · Wicked: ' + cfg.wicked[(c >> 1) & 1]]);
    out.push(['Group', cfg.groups[(c >> 5) & 3]]);
    out.push(['Nonce lane', 'Lane ' + lane + (last === undefined ? ", outside the pattern's lanes"
      : h <= last ? ', in use' : ', retired after block ' + sep(last))]);
    out.push(['Extra nonce', sep(lk.en[i])]);
    out.push(['Since the block before', h === 1 ? sep(gap) + ' seconds (nominal: block 1 came five days after the genesis block)'
      : sep(gap) + ' seconds' + (gap <= 0 ? ' (its clock is not after the clock of the block before)' : '')]);
    out.push(['Implied hash rate', m < 0 ? 'None' : k3(m) + ' MH/s']);
    out.push(['Score', s === undefined ? 'None: only a block in dispute has a score' : k5(s)]);
    out.push(['Reward', (c >> 2) & 1 ? 'Unspent at block ' + sep(lk.tip) : 'Spent']);
    return out;
  }
  return {view: view};
})();
"""
JS_LOOKUP_UI = r"""
(function () {
  var box = document.getElementById('lk'); if (!box) return;
  var input = document.getElementById('lk-h'), msg = document.getElementById('lk-msg'), out = document.getElementById('lk-out');
  var cfg = JSON.parse(document.getElementById('lk-cfg').textContent), last = Number(box.getAttribute('data-last'));
  var data = null, loading = null;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function load() {
    if (data) return Promise.resolve(data);
    if (loading) return loading;
    var inline = document.getElementById('lk-data');
    loading = (inline ? Promise.resolve(JSON.parse(inline.textContent))
      : fetch(box.getAttribute('data-src')).then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); }))
      .then(function (d) { data = d; return d; }, function (e) { loading = null; throw e; });
    return loading;
  }
  function show(h) {
    var rows = SBL.view(data, cfg, h), i;
    out.textContent = '';
    var head = el('div', 'lkh'), a = el('a', null, 'Block ' + h.toLocaleString('en-US'));
    a.href = 'https://mempool.space/block/' + h; a.target = '_blank'; a.rel = 'noopener noreferrer';
    head.appendChild(a); out.appendChild(head);
    for (i = 0; i < rows.length; i++) { out.appendChild(el('div', 'lkl', rows[i][0])); out.appendChild(el('div', 'lkv', rows[i][1])); }
    var q = document.querySelector('.q[data-h="' + h + '"]');
    if (q) {
      var why = q.querySelector('.qr span:nth-child(3)'), note = q.querySelector('.qn');
      out.appendChild(el('div', 'lkl', 'Open question'));
      out.appendChild(el('div', 'lkv', (why ? why.textContent + '. ' : '') + (note ? note.textContent : '')));
    }
    out.hidden = false; msg.textContent = '';
  }
  function go(raw) {
    var h = Number(raw);
    if (!/^\d+$/.test(String(raw).trim()) || h < 1 || h > last) {
      out.hidden = true; msg.textContent = 'Enter a block height from 1 to ' + last.toLocaleString('en-US') + '.'; return;
    }
    msg.textContent = 'Loading the block data…';
    load().then(function () { show(h); }, function () { out.hidden = true; msg.textContent = 'The block data could not be loaded. Please try again.'; });
  }
  box.addEventListener('click', function (ev) {
    var b = ev.target.closest ? ev.target.closest('button') : null; if (!b) return;
    if (b.hasAttribute('data-lk')) { input.value = b.getAttribute('data-lk'); go(input.value); }
    else if (b.id === 'lk-go') go(input.value);
  });
  input.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') go(input.value); });
})();
"""
JS = JS_HOVER + JS_TABLE + JS_LOOKUP + JS_LOOKUP_UI          # the page's one script

CSS = f"""
  :root {{
    --bg: {BG}; --bg-elev: {BG_ELEV}; --border: {BORDER}; --border-hi: {BORDER_HI};
    --text: {TEXT}; --text-hi: {TEXT_HI}; --muted: {MUTED}; --dim: {SUBTLE};
    --orange: {ORANGE}; --yellow: {YELLOW}; --green: {GREEN};
  }}
  * {{ box-sizing: border-box; }}
  html {{ -webkit-text-size-adjust: 100%; }}
  body {{ margin: 0; background: var(--bg); color: var(--text);
    font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif; }}
  .wrap {{ max-width: 1080px; margin: 0 auto; padding: 18px 16px 64px; }}
  a {{ color: var(--orange); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .top {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 4px 16px;
    border-bottom: 1px solid var(--border); padding-bottom: 10px; }}
  .brand {{ align-self: center; }}
  .brand .logo {{ height: 28px; width: auto; display: block; }}
  .nav a {{ margin-left: 16px; }}
  .nav a:first-child {{ margin-left: 0; }}
  h1 {{ font-size: 26px; color: var(--text-hi); margin: 22px 0 4px; }}
  .lede {{ color: var(--text); margin: 6px 0; max-width: 820px; }}
  .lede.dim {{ color: var(--muted); font-size: 14px; }}
  h2 {{ font-size: 15px; letter-spacing: 0.12em; text-transform: uppercase;
    color: var(--orange); border-bottom: 1px solid var(--border-hi);
    padding-bottom: 6px; margin: 36px 0 12px; font-family: "JetBrains Mono", ui-monospace, Menlo, monospace; }}
  h3 {{ font-size: 15px; color: var(--text-hi); margin: 22px 0 2px; font-weight: 600; }}
  p {{ margin: 8px 0; overflow-wrap: anywhere; }}
  .cards {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 14px 0 8px; }}
  .card {{ background: var(--bg-elev); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px;
    min-width: 0; }}
  .card .lbl {{ font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }}
  .card .val {{ font-size: 24px; font-weight: 700; color: var(--text-hi); font-variant-numeric: tabular-nums;
    line-height: 1.3; margin: 2px 0; overflow-wrap: anywhere; }}
  .card .val.hot {{ color: var(--orange); }}
  .card .sub {{ font-size: 12.5px; color: var(--muted); line-height: 1.45; overflow-wrap: anywhere; }}
  .chart {{ position: relative; background: var(--bg-elev); border: 1px solid var(--border); border-radius: 10px;
    padding: 12px 14px 10px; margin: 10px 0; }}
  .chart svg {{ display: block; width: 100%; height: auto; }}
  .chart .narrow {{ display: none; }}
  .chart svg text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif; }}
  .wm {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; pointer-events: none;
    font-size: 44px; font-weight: 700; letter-spacing: 0.02em; color: #ffffff; opacity: 0.05; user-select: none; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 0 0 8px; font-size: 12.5px; color: var(--text); }}
  .legend span {{ display: inline-flex; align-items: center; gap: 6px; min-width: 0; overflow-wrap: anywhere; }}
  .legend i {{ width: 10px; height: 10px; border-radius: 2px; display: inline-block; flex: 0 0 auto; }}
  .split {{ display: flex; height: 22px; gap: 2px; margin: 4px 0 10px; }}
  .split div {{ height: 100%; min-width: 2px; outline-offset: 3px; }}
  .split div:hover, .split div:focus {{ filter: brightness(1.18); }}
  .split div:first-child {{ border-radius: 4px 0 0 4px; }}
  .split div:last-child {{ border-radius: 0 4px 4px 0; }}
  .bars {{ display: grid; grid-template-columns: minmax(120px, 300px) minmax(0, 1fr) auto; gap: 8px 12px;
    align-items: center; font-size: 13.5px; }}
  .bars .row {{ display: contents; }}
  .bars .name {{ color: var(--text); overflow-wrap: anywhere; }}
  .bars .name .sm {{ display: none; }}
  .bars .track {{ height: 16px; position: relative; outline-offset: 3px; }}
  .bars .row:hover .fill, .bars .track:focus .fill {{ filter: brightness(1.18); }}
  .bars .fill {{ height: 100%; border-radius: 0 4px 4px 0; min-width: 2px; }}
  .bars .num {{ font-variant-numeric: tabular-nums; color: var(--text-hi); white-space: nowrap; text-align: right; }}
  .tbl {{ overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; border: 1px solid var(--border);
    border-radius: 8px; margin: 10px 0; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 13.5px; }}
  th {{ text-align: left; color: var(--muted); font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase;
    font-weight: 600; border-bottom: 1px solid var(--border-hi); padding: 8px 12px; white-space: nowrap;
    background: var(--bg-elev); }}
  td {{ border-bottom: 1px solid var(--border); padding: 7px 12px; white-space: nowrap; vertical-align: top; }}
  tr:last-child td {{ border-bottom: none; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .note {{ color: var(--muted); font-size: 13.5px; }}
  .note b {{ color: var(--text); font-weight: 600; }}
  .chart svg[data-c] {{ touch-action: pan-y; cursor: crosshair; }}
  .xh {{ stroke: {TEXT}; stroke-opacity: 0.6; stroke-width: 1; pointer-events: none; }}
  .xd {{ stroke: {BG_ELEV}; stroke-width: 2; pointer-events: none; }}
  .tip {{ position: fixed; left: 0; top: 0; z-index: 30; display: none; pointer-events: none;
    max-width: min(320px, calc(100vw - 16px)); background: {BG_ELEV2}; border: 1px solid var(--border-hi);
    border-radius: 8px; padding: 8px 10px; font-size: 12.5px; line-height: 1.45; color: var(--text);
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.5); }}
  .tip .d {{ color: var(--muted); font-size: 11.5px; margin-bottom: 2px; }}
  .tip .v {{ color: var(--text-hi); font-weight: 700; font-size: 14px; font-variant-numeric: tabular-nums; }}
  .tip .m {{ color: var(--text); }}
  .tip .r {{ display: flex; align-items: center; gap: 7px; white-space: nowrap; }}
  .tip .r i {{ width: 12px; height: 3px; border-radius: 2px; flex: 0 0 auto; }}
  .tip .r b {{ color: var(--text-hi); font-variant-numeric: tabular-nums; }}
  .tip .r span {{ color: var(--muted); }}
  .tip .t {{ border-top: 1px solid var(--border-hi); margin-top: 4px; padding-top: 4px; }}
  .foot {{ margin-top: 44px; color: var(--dim); font-size: 12.5px; border-top: 1px solid var(--border);
    padding-top: 14px; }}
  @media (max-width: 900px) {{
    .cards {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 640px) {{
    body {{ font-size: 14px; }}
    h1 {{ font-size: 22px; }}
    .cards {{ gap: 8px; }}
    .card {{ padding: 10px 12px; }}
    .card .val {{ font-size: 19px; }}
    td, th {{ padding: 6px 10px; }}
    /* a narrow screen keeps label | bar | value on ONE row. `order` would not do it: on a grid it sorts every cell,
       not one row */
    .bars {{ grid-template-columns: minmax(56px, 33%) minmax(24px, 1fr) auto; gap: 10px 8px; font-size: 13px; }}
    .bars .name .lg {{ display: none; }}
    .bars .name .sm {{ display: inline; }}
    .wm {{ font-size: 30px; }}
    .chart .wide {{ display: none; }}
    .chart .narrow {{ display: block; }}
  }}
  .top .name {{ font-size: 17px; font-weight: 700; color: var(--text-hi); }}
  .cards + .cards {{ margin-top: 0; }}
  pre {{ background: var(--bg-elev); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px;
    overflow-x: auto; font: 12.5px/1.5 "JetBrains Mono", ui-monospace, Menlo, monospace; color: var(--text); }}
  code {{ font: 12.5px "JetBrains Mono", ui-monospace, Menlo, monospace; color: var(--text-hi); }}
  .cap {{ font-size: 12.5px; color: var(--muted); margin: 0 0 8px; }}
  /* vertical bars: one column per class, the label under it; the value on top where there is room */
  .vb {{ display: flex; align-items: stretch; gap: 2px; height: 200px; position: relative; }}
  .vb .col {{ flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; outline-offset: 2px; }}
  .vb .st {{ flex: 1 1 auto; display: flex; flex-direction: column; justify-content: flex-end; min-height: 0; }}
  .vb .sg {{ width: 100%; min-height: 1px; }}
  .vb .sg:first-child {{ border-radius: 3px 3px 0 0; }}
  .vb .col:hover .sg, .vb .col:focus .sg {{ filter: brightness(1.18); }}
  .vb .tv {{ font-size: 11px; color: var(--text-hi); text-align: center; white-space: nowrap; line-height: 1.5;
    font-variant-numeric: tabular-nums; }}
  .vb .lb {{ flex: 0 0 20px; font-size: 11px; color: var(--muted); text-align: center; white-space: nowrap; line-height: 20px;
    overflow: visible; }}
  .vb .col.edge {{ border-left: 1px dashed {TEXT}; margin-left: 2px; padding-left: 2px; }}
  .vb.low {{ height: 150px; }}
  /* the flow from the starting list to this one */
  .flow {{ display: flex; align-items: stretch; gap: 8px; margin: 12px 0; }}
  .flow .fb {{ flex: 1 1 0; min-width: 0; background: var(--bg-elev); border: 1px solid var(--border); border-radius: 10px;
    padding: 10px 14px; }}
  .flow .fb.end {{ border-color: var(--orange); }}
  .flow .fl {{ font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }}
  .flow .fv {{ font-size: 22px; font-weight: 700; color: var(--text-hi); font-variant-numeric: tabular-nums; line-height: 1.3; }}
  .flow .fb.end .fv {{ color: var(--orange); }}
  .flow .fs {{ font-size: 12.5px; color: var(--muted); line-height: 1.45; }}
  .flow .fa {{ flex: 0 0 auto; align-self: center; color: var(--muted); font-size: 18px; }}
  /* the open-questions filter */
  .chips {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 6px; }}
  .chips button {{ background: var(--bg-elev); color: var(--text); border: 1px solid var(--border-hi); border-radius: 999px;
    padding: 5px 12px; font: inherit; font-size: 13px; cursor: pointer; }}
  .chips button b {{ color: var(--text-hi); font-variant-numeric: tabular-nums; margin-left: 4px; }}
  .chips button:hover {{ border-color: var(--orange); }}
  .chips button[aria-pressed="true"] {{ border-color: var(--orange); color: var(--orange); }}
  .chips button[aria-pressed="true"] b {{ color: var(--orange); }}
  td.txt {{ white-space: normal; min-width: 260px; color: var(--muted); }}
  /* the open questions: one row of readings and the note under it; on a narrow screen the readings fold into labelled pairs */
  .ql {{ border: 1px solid var(--border); border-radius: 8px; margin: 10px 0; max-height: 660px; overflow-y: auto;
    -webkit-overflow-scrolling: touch; }}
  .qr {{ display: grid; grid-template-columns: 70px 100px minmax(150px, 1.3fr) 78px minmax(130px, 1fr) 96px 56px 112px 70px;
    gap: 0 12px; padding: 8px 12px 2px; font-size: 13.5px; align-items: baseline; }}
  .qr.hd {{ position: sticky; top: 0; z-index: 1; background: var(--bg-elev); color: var(--muted); font-size: 11px;
    letter-spacing: 0.08em; text-transform: uppercase; font-weight: 600; border-bottom: 1px solid var(--border-hi);
    padding: 8px 12px; }}
  .q {{ border-bottom: 1px solid var(--border); }}
  .q:last-child {{ border-bottom: none; }}
  .q[hidden] {{ display: none; }}
  .q .qn {{ margin: 0; padding: 0 12px 9px; color: var(--muted); font-size: 12.5px; line-height: 1.45; }}
  .qr .ok {{ color: {GREEN}; }}
  .qr .s {{ color: var(--muted); }}
  .lkf {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 12px 0 6px; }}
  .lkf label {{ font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); flex: 1 1 100%; }}
  .lkf input {{ width: 150px; background: var(--bg-elev); color: var(--text-hi); border: 1px solid var(--border-hi);
    border-radius: 8px; padding: 8px 10px; font: inherit; font-size: 16px; font-variant-numeric: tabular-nums; }}
  .lkf button {{ background: var(--bg-elev); color: var(--text); border: 1px solid var(--border-hi); border-radius: 8px;
    padding: 8px 14px; font: inherit; font-size: 14px; cursor: pointer; }}
  .lkf button#lk-go {{ border-color: var(--orange); color: var(--orange); font-weight: 600; }}
  .lkf button:hover {{ border-color: var(--orange); }}
  .lko {{ display: grid; grid-template-columns: minmax(120px, 220px) minmax(0, 1fr); gap: 0; background: var(--bg-elev);
    border: 1px solid var(--border); border-radius: 10px; padding: 6px 16px 10px; margin: 8px 0; }}
  .lko[hidden] {{ display: none; }}
  .lko .lkh {{ grid-column: 1 / -1; font-size: 20px; font-weight: 700; padding: 6px 0 4px; }}
  .lko .lkl {{ font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); padding: 7px 12px 7px 0;
    border-top: 1px solid var(--border); }}
  .lko .lkv {{ color: var(--text-hi); padding: 6px 0; border-top: 1px solid var(--border); overflow-wrap: anywhere; }}
  .chart svg circle[data-tip] {{ cursor: crosshair; }}
  /* every spend on one bar that spans the whole chain */
  .strip {{ position: relative; height: 30px; background: var(--border); border-radius: 4px; margin: 10px 0 2px; }}
  .strip i {{ position: absolute; top: -4px; bottom: -4px; width: 2px; margin-left: -1px; background: var(--orange);
    outline-offset: 2px; }}
  .strip .quiet {{ position: absolute; top: 0; bottom: 0; right: 0; display: flex; align-items: center; justify-content: center;
    font-size: 12.5px; color: var(--muted); overflow: hidden; white-space: nowrap; }}
  .sax {{ position: relative; height: 18px; font-size: 11px; color: var(--muted); }}
  .sax span {{ position: absolute; top: 2px; white-space: nowrap; }}
  .sax .c {{ transform: translateX(-50%); }}
  /* one row a reward: a dot where it was mined, a ring where it was spent, a line between */
  .bars.tx {{ grid-template-columns: 118px minmax(0, 1fr) auto; }}
  .bars.db {{ grid-template-columns: 104px minmax(0, 1fr) auto; gap: 5px 12px; }}
  .bars.db .track {{ height: 16px; border-left: 1px solid var(--border-hi); }}
  .bars.db .ln {{ position: absolute; top: 7px; height: 2px; background: var(--muted); }}
  .bars.db .d {{ position: absolute; top: 3px; width: 10px; height: 10px; margin-left: -5px; border-radius: 50%; }}
  .bars.db .d.m {{ background: var(--orange); }}
  .bars.db .d.s {{ background: var(--bg-elev); border: 2px solid var(--text-hi); }}
  .bars.db .row:hover .ln, .bars.db .track:focus .ln {{ background: var(--text-hi); }}
  .bars.db .sax {{ grid-column: 2; }}
  .legend i.ring {{ background: var(--bg-elev); border: 2px solid var(--text-hi); border-radius: 50%; }}
  .legend i.dot {{ border-radius: 50%; }}
  ul.plain {{ margin: 8px 0; padding-left: 20px; }}
  ul.plain li {{ margin: 4px 0; }}
  @media (max-width: 900px) {{
    .flow {{ flex-direction: column; }}
    .flow .fa {{ transform: rotate(90deg); }}
    .qr.hd {{ display: none; }}
    .qr {{ display: flex; flex-wrap: wrap; gap: 2px 14px; }}
    .qr > span {{ white-space: nowrap; text-align: left; }}
    .qr > span::before {{ content: attr(data-l) " "; color: var(--muted); font-size: 10.5px; letter-spacing: 0.06em;
      text-transform: uppercase; }}
  }}
  @media (max-width: 640px) {{
    .vb {{ height: 170px; gap: 1px; }}
    .vb.low {{ height: 120px; }}
    .vb .tv {{ display: none; }}
    .vb .lb.alt {{ visibility: hidden; }}
    .vb .lb {{ font-size: 10px; }}
    .sax .c {{ display: none; }}
    .strip .quiet {{ font-size: 11.5px; }}
    .bars.tx {{ grid-template-columns: 52px minmax(24px, 1fr) auto; }}
    .bars.db {{ grid-template-columns: 52px minmax(24px, 1fr) auto; }}
    .lko {{ grid-template-columns: 1fr; }}
    .lko .lkl {{ padding-bottom: 0; }}
    .lko .lkv {{ border-top: none; padding-top: 0; }}
  }}
"""

CHART_WM = '<div class="chart"><div class="wm">' + WM + "</div>"          # a chart's box, with the faint mark behind it


# ── drawing ────────────────────────────────────────────────────────────────────────────────────────────────────
def _e(v) -> str:
    """Every value that reaches the page"""
    return html.escape("" if v is None else str(v), quote=True)


def _card(label: str, value: str, sub: str, cls: str = "") -> str:
    c = f"val {cls}".strip()
    return (f'<div class="card"><div class="lbl">{_e(label)}</div><div class="{c}">{_e(value)}</div>'
            f'<div class="sub">{_e(sub)}</div></div>')


def _legend(items) -> str:
    return '<div class="legend">' + "".join(
        f'<span><i style="background:{_e(c)}"></i>{_e(n)}</span>' for n, c in items) + "</div>"


def _nice_step(top: float, target: int = 5) -> float:
    """A round axis step so that about `target` ticks span 0..top"""
    if top <= 0:
        return 1.0
    raw = top / target
    mag = 10 ** math.floor(math.log10(raw))
    for k in (1, 2, 2.5, 5, 10):
        if raw <= k * mag:
            return k * mag
    return 10 * mag


def _axis_label(v: float, unit: str) -> str:
    if unit == "%":
        return f"{v:g}%"
    if v >= 1e9:
        return f"{v / 1e9:g}B"
    if v >= 1e6:
        return f"{v / 1e6:g}M"
    if v >= 1e3:
        return f"{v / 1e3:g}K"
    return f"{v:g}"


# Two drawings of every time chart: a wide one, and a narrow one for phones (a 960-unit drawing scaled into 330 px turns its
# 12 px axis text into 4 px, and a scrolling chart opens on its oldest years). CSS shows one of the two
WIDE = dict(W=960, H=330, ML=56, MR=16, MT=10, MB=26, fs=12, wm=46, cls="wide")


NARROW = dict(W=480, H=300, ML=50, MR=10, MT=10, MB=28, fs=15, wm=32, cls="narrow")


def _frame(g, dates, top: float, unit: str, x_ticks, base: float = 0.0):
    """The shared plot frame: (x(date), y(value), the grid + axis markup). Hairline grid one step off the surface"""
    W, H, ML, MR, MT, MB, fs = g["W"], g["H"], g["ML"], g["MR"], g["MT"], g["MB"], g["fs"]
    d0, d1 = dates[0].toordinal(), dates[-1].toordinal()
    span = max(d1 - d0, 1)

    def x(d):
        return ML + (d.toordinal() - d0) / span * (W - ML - MR)

    def y(v):
        return MT + (1 - (v - base) / (top - base)) * (H - MT - MB)

    step = _nice_step(top - base)
    out = []
    v = base
    while v <= top + 1e-9:
        yy = y(v)
        out.append(f'<line x1="{ML}" x2="{W - MR}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="{BORDER}" stroke-width="1"/>'
                   f'<text x="{ML - 7}" y="{yy + fs / 3:.1f}" text-anchor="end" font-size="{fs}" fill="{MUTED}">'
                   f'{_e(_axis_label(v, unit))}</text>')
        v += step
    for d, lab in x_ticks:
        if d0 <= d.toordinal() <= d1:
            out.append(f'<text x="{x(d):.1f}" y="{H - 7}" text-anchor="middle" font-size="{fs}" fill="{MUTED}">'
                       f'{_e(lab)}</text>')
    return x, y, "".join(out)


def _month_ticks(dates, every: int = 1):
    out, d, k = [], dt.date(dates[0].year, dates[0].month, 1), 0
    while d <= dates[-1]:
        if d >= dates[0]:
            if k % every == 0:
                out.append((d, MONTHS[d.month - 1][:3] + (" " + str(d.year) if d.month == 1 or not out else "")))
            k += 1
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


EPOCH = dt.date(1970, 1, 1).toordinal()


def _data_block(key: str, payload: dict) -> str:
    """A chart's numbers for the hover read-out, as inert JSON beside the drawing. '<', '>' and '&' are escaped so no value
    can close the block or open a tag"""
    txt = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/json" id="cd-{_e(key)}">{txt}</script>'


def _svg(g, inner: str, label: str, filled: bool = False, key: str = "", kind: str = "") -> str:
    """The chart with its watermark: white under the marks (it shows on an empty plot), and for a filled chart a ghost in
    the surface colour over the marks, where the white one is covered. `key` names the data block the hover reads"""
    at = (f'x="{(g["ML"] + g["W"] - g["MR"]) / 2:.0f}" y="{(g["MT"] + g["H"] - g["MB"]) / 2 + g["wm"] / 3:.0f}" '
          f'text-anchor="middle" font-size="{g["wm"]}" font-weight="700"')
    over = f'<text {at} fill="{BG}" fill-opacity="0.13">{WM}</text>' if filled else ""
    hover = (f' data-c="{_e(key)}" data-g="{g["W"]},{g["H"]},{g["ML"]},{g["MR"]},{g["MT"]},{g["MB"]}"'
             + (f' data-k="{_e(kind)}"' if kind else "")) if key else ""
    return (f'<div class="scroll {g["cls"]}"><svg viewBox="0 0 {g["W"]} {g["H"]}" role="img" aria-label="{_e(label)}"{hover}>'
            f'<text {at} fill="#ffffff" fill-opacity="0.05">{WM}</text>{inner}{over}</svg></div>')


def _area(g, dates, series, unit: str, label: str, x_ticks, normalize: bool, key: str) -> str:
    n = len(dates)
    cols = [[max(float(s[2][i] or 0), 0.0) for s in series] for i in range(n)]
    if normalize:
        cols = [[(v / sum(c) * 100 if sum(c) else 0.0) for v in c] for c in cols]
        top = 100.0
    else:
        peak = max(sum(c) for c in cols)
        step = _nice_step(peak)
        top = math.ceil(peak / step) * step
    x, y, frame = _frame(g, dates, top, "%" if normalize else unit, x_ticks)
    paths = []
    lower = [0.0] * n
    for k, (name, colour, _vals) in enumerate(series):
        upper = [lo + cols[i][k] for i, lo in enumerate(lower)]
        pts = [f"{x(dates[i]):.1f},{y(upper[i]):.1f}" for i in range(n)] + \
              [f"{x(dates[i]):.1f},{y(lower[i]):.1f}" for i in range(n - 1, -1, -1)]
        paths.append(f'<polygon points="{" ".join(pts)}" fill="{_e(colour)}" stroke="{BG_ELEV}" stroke-width="1" '
                     f'stroke-linejoin="round"/>')
        lower = upper
    return _svg(g, frame + "".join(paths), label, filled=True, key=key, kind="share" if normalize else "")


def area_chart(dates, series, *, unit: str, label: str, x_ticks, x_ticks_narrow, key: str, normalize: bool = False,
               ref: str = "", what: str = "BTC") -> str:
    """A stacked area, bottom → top in the order given, drawn wide and narrow. series = [(name, colour, [value per
    date])]. Bands are separated by a hairline in the surface colour (the gap), never by an outline. `key` names the
    chart's data block (the hover reads it); `ref` reuses another chart's block instead of writing the numbers twice
    (the share chart reads the BTC chart's); `what` is the unit word the read-out prints"""
    half = sorted(set(range(0, len(dates), 2)) | {len(dates) - 1})          # the narrow drawing has half the pixels
    nd = [dates[i] for i in half]
    ns = [(n_, c, [v[i] for i in half]) for n_, c, v in series]
    block = "" if ref else _data_block(key, {
        "t": [d.toordinal() - EPOCH for d in dates], "f": "int", "w": what, "tot": 1,
        "s": [[n_, c, [int(round(float(x_ or 0))) for x_ in v]] for n_, c, v in series]})
    return (_area(WIDE, dates, series, unit, label, x_ticks, normalize, ref or key)
            + _area(NARROW, nd, ns, unit, label, x_ticks_narrow, normalize, ref or key) + block)


def _line(g, dates, values, colour: str, label: str, x_ticks, lo: float, hi: float, end_label: str, unit: str,
          mark, width: float, key: str) -> str:
    x, y, frame = _frame(g, dates, hi, unit, x_ticks, base=lo)
    pts = " ".join(f"{x(d):.1f},{y(v):.1f}" for d, v in zip(dates, values))
    ex, ey = x(dates[-1]), y(values[-1])
    body = (f'<polyline points="{pts}" fill="none" stroke="{_e(colour)}" stroke-width="{width:g}" stroke-linejoin="round" '
            f'stroke-linecap="round"/>'
            f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="4.5" fill="{_e(colour)}" stroke="{BG_ELEV}" stroke-width="2"/>'
            f'<text x="{ex:.1f}" y="{ey + g["fs"] + 8:.1f}" text-anchor="end" font-size="{g["fs"] + 1}" font-weight="600" '
            f'fill="{TEXT_HI}">{_e(end_label)}</text>')
    if mark:                                    # one named point: a ring on it and its text beside it, inside the plot
        md, mv, text = mark
        mx, my = x(md), y(mv)
        left = mx > (g["ML"] + g["W"] - g["MR"]) / 2
        body += (f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="4.5" fill="none" stroke="{TEXT_HI}" stroke-width="1.5"/>'
                 f'<text x="{mx + (-9 if left else 9):.1f}" y="{my + g["fs"] * 0.9:.1f}" '
                 f'text-anchor="{"end" if left else "start"}" font-size="{g["fs"]}" fill="{TEXT_HI}">{_e(text)}</text>')
    return _svg(g, frame + body, label, key=key)


def line_chart(dates, values, *, colour: str, label: str, x_ticks, x_ticks_narrow, lo: float, hi: float,
               end_label: str, key: str, name: str, unit: str = "%", mark=None, width: float = 2, fmt: str = "pct",
               what: str = "") -> str:
    """One series: a line, an end dot with a surface ring, the last value printed under it; wide and narrow. `mark` =
    (date, value, text) rings one point and names it. `key`, `name`, `fmt` and `what` feed the hover read-out"""
    block = _data_block(key, {
        "t": [d.toordinal() - EPOCH for d in dates], "f": fmt, "w": what, "line": 1, "top": hi, "base": lo,
        "s": [[name, colour, [round(float(v), 3) if fmt == "pct" else int(round(float(v))) for v in values]]]})
    return (_line(WIDE, dates, values, colour, label, x_ticks, lo, hi, end_label, unit, mark, width, key)
            + _line(NARROW, dates, values, colour, label, x_ticks_narrow, lo, hi, end_label, unit, mark, width, key) + block)


def _tip(lines) -> str:
    """the hover text of a bar or a segment: title, value, then any further lines"""
    return _e("\n".join(str(x) for x in lines if x)).replace("\n", "&#10;")


def _name(name: str, short: str = "") -> str:
    """a row's label; `short` replaces it on a phone, where the label, the bar and the value share one row"""
    if short and short != name:
        return f'<span class="lg">{_e(name)}</span><span class="sm">{_e(short)}</span>'
    return _e(name)


def _hbars(rows, *, cls: str = "") -> str:
    """Horizontal bars: label on the left, bar, value on the right, on every screen. rows = [{"name", "short", "v",
    "colour", "num", "tip": [lines]}]"""
    top = max((abs(r["v"]) for r in rows), default=0) or 1
    out = []
    for r in rows:
        out.append(f'<div class="row" data-tip="{_tip(r["tip"])}"><div class="name">{_name(r["name"], r.get("short", ""))}</div>'
                   f'<div class="track" tabindex="0" aria-label="{_e(r["name"])}: {_e(r["num"])}">'
                   f'<div class="fill" style="width:{abs(r["v"]) / top * 100:.2f}%;background:{_e(r["colour"])}"></div></div>'
                   f'<div class="num">{_e(r["num"])}</div></div>')
    return f'<div class="{("bars " + cls).strip()}">' + "".join(out) + "</div>"


# ── formats ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _n(x) -> str:
    return f"{x:,.0f}"


def _btc_sat(sat) -> str:
    return f"{sat / 1e8:,.0f}"


def _pct(a, b, places: int = 1) -> str:
    return f"{a / b * 100:.{places}f}%" if b else "—"


def _day(iso: str) -> dt.date:
    return dt.date.fromisoformat(iso[:10])


def _long(d):
    return "{} {}, {}".format(MONTHS[d.month - 1][:3], d.day, d.year)


def _span(a: dt.date, z: dt.date) -> str:
    """two days as one span: "Jan 23 to 26, 2009" within a month, both dates in full otherwise"""
    if (a.year, a.month) == (z.year, z.month):
        return "{} {} to {}, {}".format(MONTHS[a.month - 1][:3], a.day, z.day, z.year)
    return f"{_long(a)} to {_long(z)}"


def _a(href: str, text: str) -> str:
    """an outside link"""
    return f'<a href="{_e(href)}" target="_blank" rel="noopener noreferrer">{_e(text)}</a>'


def _cap(s: str) -> str:
    """first letter up, the rest as written (str.capitalize would lower "MH/s" and every name)"""
    return s[:1].upper() + s[1:]


def _score(v) -> str:
    """a score cut to two places, never rounded up: 0.9996 prints 0.99, since 1.00 would read as certain"""
    return "—" if v is None else f"{math.floor(v * 100 + 1e-9) / 100:.2f}"


# ── charts ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _vbars(cols, *, cls: str = "") -> str:
    """Vertical bars, one column per class. cols = [{"label", "alt": hide the label on a phone, "segs": [(value,
    colour)] bottom → top, "top": a value printed above the column or "", "tip": [lines], "edge": a dashed rule on
    the column's left}]. Heights are shares of the tallest column"""
    peak = max((sum(v for v, _c in c["segs"]) for c in cols), default=0) or 1
    out = []
    for c in cols:
        segs = "".join(f'<div class="sg" style="height:{v / peak * 100:.2f}%;background:{_e(colour)}"></div>'
                       for v, colour in reversed(c["segs"]) if v > 0)
        top = f'<div class="tv">{_e(c["top"])}</div>' if c.get("top") else ""
        out.append(f'<div class="col{" edge" if c.get("edge") else ""}" tabindex="0" data-tip="{_tip(c["tip"])}" '
                   f'aria-label="{_e(" · ".join(str(x) for x in c["tip"] if x))}"><div class="st">{top}{segs}</div>'
                   f'<div class="lb{" alt" if c.get("alt") else ""}">{_e(c["label"])}</div></div>')
    return f'<div class="{("vb " + cls).strip()}">' + "".join(out) + "</div>"


def lanes_html(b) -> str:
    """The nonce lanes: every block from 1 to the last listed block, by the lane its nonce falls in"""
    ln = b["lanes"]
    cols = []
    for i, (a, o) in enumerate(zip(ln["listed"], ln["other"])):
        name = f"Lane {i}" + (" (the remainder of the range, about a fifth as wide)" if i == len(ln["listed"]) - 1 else "")
        cols.append({"label": str(i), "alt": i % 2 == 1, "segs": [(o, OTHERS[1]), (a, LISTED[1])],
                     "top": _n(a) if a else "",
                     "tip": [name, f"{_n(a + o)} blocks", f"{_n(a)} on the list", f"{_n(o)} not on the list"]})
    table = "".join(
        f'<tr><td>S{_e(k[1:])}</td><td class="num">{_n(ln["on_list"][k])}</td><td class="num">{_n(ln["last"][k])}</td></tr>'
        for k in sorted(ln["last"]))
    return (CHART_WM + _legend([LISTED, OTHERS])
            + '<p class="cap">Blocks 1 to ' + _e(_n(b["totals"]["last_block"])) + ' by nonce lane (lane number under each column)</p>'
            + _vbars(cols) + "</div>"
            + '<div class="tbl"><table><thead><tr><th>Lane</th><th class="num">Blocks on the list</th>'
              '<th class="num">Last block in use</th></tr></thead><tbody>' + table + "</tbody></table></div>")


def _rate_edge(b, k: int) -> float:
    r = b["rate"]
    return 10 ** (r["lo"] + k / r["per_decade"])


def _mhs(v: float) -> str:
    """a hash rate in MH/s: two places under 10, one under 100, none above, without trailing zeros"""
    if v >= 100:
        return f"{v:,.0f}"
    return (f"{v:.1f}" if v >= 10 else f"{v:.2f}").rstrip("0").rstrip(".") or "0"


def rate_html(b) -> str:
    """Implied hash rate: two panels on one scale of bins, each as a share of its own group"""
    r = b["rate"]
    n = r["per_decade"] * r["decades"]
    rule = b["speed_rule"]["mhs"]
    edge_at = min(range(n + 1), key=lambda k: abs(_rate_edge(b, k) - rule)) + 1          # the bin that starts at the rule

    def panel(key, name, colour):
        vals = r[key]
        tot = sum(vals) or 1
        cols = []
        for i, v in enumerate(vals):
            if i == 0:
                span, lab = f"under {_mhs(_rate_edge(b, 0))} MH/s", ""
            elif i == n + 1:
                span, lab = f"{_mhs(_rate_edge(b, n))} MH/s or more", ""
            else:
                lo, hi = _rate_edge(b, i - 1), _rate_edge(b, i)
                span = f"{_mhs(lo)} to {_mhs(hi)} MH/s"
                lab = _mhs(lo) if (i - 1) % r["per_decade"] == 0 else ""
            cols.append({"label": lab, "segs": [(v, colour)], "top": "", "edge": i == edge_at,
                         "tip": [span, f"{_n(v)} blocks", f"{_pct(v, tot)} of the blocks {name.lower()}"]})
        return f'<p class="cap">{_e(name)}: {_e(_n(tot))} blocks with a rate</p>' + _vbars(cols, cls="low")

    return (CHART_WM + _legend([LISTED, OTHERS])
            + panel("listed", LISTED[0], LISTED[1]) + panel("other", OTHERS[0], OTHERS[1])
            + f'<p class="cap">Implied hash rate in MH/s, on a log scale (the label is where its column starts). The dashed '
              f'rule is at {_e(_mhs(rule))} MH/s.</p></div>')


SCATTER_CELL = {"wide": 2.0, "narrow": 1.5}            # the side of one dot, in drawing units: finer on a phone, where
                                                       # the same blocks share half the width


def _scatter_runs(b, g, top: float):
    """The dots of the extra-nonce chart as runs of occupied cells: {"other": [(x, y, len)], "listed": […]}. A cell
    holding a listed block is drawn as listed; consecutive cells of a row merge into one stroke"""
    pw, ph = g["W"] - g["ML"] - g["MR"], g["H"] - g["MT"] - g["MB"]
    cell = SCATTER_CELL[g["cls"]]
    nx, ny = int(pw // cell), int(ph // cell)
    last = b["totals"]["blocks_in_range"]
    on = set(b["listed"])
    cells = {"listed": set(), "other": set()}
    for i, en in enumerate(b["extranonce"]):
        h = i + 1
        cx = min(int((h - 1) / last * nx), nx - 1)
        cy = min(int(min(en, top) / top * ny), ny - 1)
        cells["listed" if h in on else "other"].add((cy, cx))
    cells["other"] -= cells["listed"]
    out = {}
    for k, cs in cells.items():
        runs, prev = [], None
        for cy, cx in sorted(cs):
            if prev and prev[0] == cy and prev[1] + prev[2] == cx:
                prev[2] += 1
            else:
                prev = [cy, cx, 1]
                runs.append(prev)
        out[k] = [(g["ML"] + cx * cell, g["MT"] + ph - (cy + 0.5) * cell, n * cell) for cy, cx, n in runs]
    return out


def _scatter(b, g, top: float, label: str) -> str:
    W, H, ML, MR, MT, MB, fs = g["W"], g["H"], g["ML"], g["MR"], g["MT"], g["MB"], g["fs"]
    pw, ph = W - ML - MR, H - MT - MB
    last = b["totals"]["blocks_in_range"]
    frame = []
    step = _nice_step(top)
    v = 0.0
    while v <= top + 1e-9:
        yy = MT + (1 - v / top) * ph
        frame.append(f'<line x1="{ML}" x2="{W - MR}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="{BORDER}" stroke-width="1"/>'
                     f'<text x="{ML - 7}" y="{yy + fs / 3:.1f}" text-anchor="end" font-size="{fs}" fill="{MUTED}">'
                     f'{_e(_axis_label(v, ""))}</text>')
        v += step
    for hx in range(0, last + 1, 10_000 if g["cls"] == "wide" else 20_000):
        xx = ML + hx / last * pw
        frame.append(f'<text x="{xx:.1f}" y="{H - 7}" text-anchor="{"start" if hx == 0 else "middle"}" font-size="{fs}" '
                     f'fill="{MUTED}">{_e("block " + _n(hx) if hx == 0 else _n(hx))}</text>')
    runs = _scatter_runs(b, g, top)
    paths = ""
    for k, colour in (("other", OTHERS[1]), ("listed", LISTED[1])):          # the list's dots over everyone else's
        d = "".join("M{:g} {:g}h{:g}".format(x, y, n) for x, y, n in runs[k])
        faint = ' stroke-opacity="0.75"' if k == "other" else ""
        paths += '<path d="{}" stroke="{}" stroke-width="{:g}" fill="none"{}/>'.format(d, _e(colour), SCATTER_CELL[g["cls"]], faint)
    return _svg(g, "".join(frame) + paths, label)


def counter_html(b) -> str:
    """The extra-nonce counter: every block's extra nonce against its height"""
    top_raw = max(b["extranonce"])
    step = _nice_step(top_raw)
    top = math.ceil(top_raw / step) * step
    label = "Extra nonce of every block from 1 to " + _n(b["totals"]["blocks_in_range"]) + ", by block height"
    return ('<div class="chart">' + _legend([LISTED, OTHERS])
            + '<p class="cap">Extra nonce (up) against block height (across), one dot per block</p>'
            + _scatter(b, WIDE, top, label) + _scatter(b, NARROW, top, label) + "</div>")


def _weeks(b):
    """(dates, listed, other, listed_sat) by week, without a last week that the list's range cuts short"""
    w = b["weeks"]
    dates = [_day(s) for s in w["start"]]
    n = len(dates)
    if n and (_day(b["totals"]["last_day"]) - dates[-1]).days < 6:
        n -= 1
    return dates[:n], w["listed"][:n], w["other"][:n], w["listed_sat"]


def when_html(b) -> str:
    dates, listed, other, sat = _weeks(b)
    if len(dates) < 2:
        return '<p class="note">The weekly series is unavailable.</p>'
    ticks, ticks_n = _month_ticks(dates, 2), _month_ticks(dates, 4)
    series = [(LISTED[0], LISTED[1], listed), (OTHERS[0], OTHERS[1], other)]
    blocks = area_chart(dates, series, unit="", label="Blocks found each week, on the list and not on the list",
                           x_ticks=ticks, x_ticks_narrow=ticks_n, key="sb-weeks", what="blocks")
    share = area_chart(dates, series, unit="%", label="Share of each week's blocks that is on the list",
                          x_ticks=ticks, x_ticks_narrow=ticks_n, key="sb-share", normalize=True, ref="sb-weeks")
    all_dates = [_day(s) for s in b["weeks"]["start"]]
    cum, acc = [], 0
    for v in sat:
        acc += v
        cum.append(acc / 1e8)
    step = _nice_step(cum[-1])
    line = line_chart(all_dates, cum, colour=LISTED[1], label="Bitcoin mined in the blocks on the list, running total",
                         x_ticks=_month_ticks(all_dates, 2), x_ticks_narrow=_month_ticks(all_dates, 4), lo=0.0,
                         hi=math.ceil(cum[-1] / step) * step, end_label=f"{_n(cum[-1])} BTC", key="sb-cum",
                         name="Mined on the list so far", unit="", fmt="int", what="BTC")
    m = b["months"]
    half = lambda i, j: (sum(m["listed"][i:j]), sum(m["listed"][i:j]) + sum(m["other"][i:j]))          # noqa: E731
    mon = lambda k: MONTHS[int(m["month"][k][5:7]) - 1] + " " + m["month"][k][:4]                       # noqa: E731
    full = len(m["month"]) - (1 if _day(b["totals"]["last_day"]).day < 28 else 0)              # whole months of the range
    (a1, n1), (a2, n2) = half(0, 6), half(full - 6, full)
    none = [d for d, v in zip(dates, listed) if v == 0]
    gap = f" In the week of {_long(none[0])} it found none." if len(none) == 1 else ""
    return (f'<h3>Blocks a week</h3><p class="note">Every block from {_e(_n(b["totals"]["first_block"]))} to '
            f'{_e(_n(b["totals"]["last_block"]))}, by the week it was found (a week starts on Monday, UTC). The last week of '
            f'the range is cut short and is not drawn.</p>'
            f'<div class="chart">{_legend([LISTED, OTHERS])}{blocks}</div>'
            f'<h3>Share of each week\'s blocks</h3><p class="note">From {_e(mon(0))} through {_e(mon(5))} the pattern found '
            f'{_e(_pct(a1, n1, 0))} of all blocks. From {_e(mon(full - 6))} through {_e(mon(full - 1))}, as other miners '
            f'arrived, it found {_e(_pct(a2, n2, 0))}.{_e(gap)} The last block on the list is from '
            f'{_e(_long(_day(b["totals"]["last_day"])))}.</p>'
            f'<div class="chart">{_legend([LISTED, OTHERS])}{share}</div>'
            f'<h3>Bitcoin mined on the list, running total</h3>'
            f'<div class="chart">{line}</div>')


def readings_html(b) -> str:
    """The three readings, one box each"""
    t, r = b["totals"], b["speed_rule"]
    lanes = [i for i, v in enumerate(b["lanes"]["listed"]) if v]

    def box(label, value, sub):
        return (f'<div class="fb"><div class="fl">{_e(label)}</div><div class="fv">{_e(value)}</div>'
                f'<div class="fs">{_e(sub)}</div></div>')

    return ('<div class="flow">'
            + box("The header's nonce", f"{len(lanes)} lanes of {len(b['lanes']['listed'])}",
                  f"Every block on the list has its nonce in lane {', '.join(str(i) for i in lanes[:-1])} or {lanes[-1]}")
            + box("The extra nonce", "Its own counter",
                  "It climbs along its own line, apart from the lines other miners' clients draw")
            + box("Nonce over time", f"{_pct(t['fast'], t['blocks'], 0)} fast",
                  f"{_n(t['fast'])} blocks on the list imply {_mhs(r['mhs'])} MH/s or more over at least a minute. "
                  f"{_n(r['fast_outside'])} of the {_n(r['outside'])} blocks outside the lanes do")
            + "</div>")


def flow_html(b) -> str:
    t = b["totals"]

    def box(label, value, sub, cls=""):
        return (f'<div class="fb {cls}"><div class="fl">{_e(label)}</div><div class="fv">{_e(value)}</div>'
                f'<div class="fs">{_e(sub)}</div></div>')

    arrow = '<div class="fa" aria-hidden="true">→</div>'
    return ('<div class="flow">'
            + box("The starting list", _n(t["seed_blocks"]), "Ben Sigman's public list, built on Sergio Demian Lerner's "
                  "research and Jameson Lopp's block list")
            + arrow + box("Removed", "−" + _n(t["removed"]), "Read as another miner's: on a stock client's run, in a retired "
                          "lane, or shown by a spend")
            + arrow + box("Added", "+" + _n(t["added"]), f"Found by the audit, the score and two plain rules; "
                          f"{t['restored']} of them removed earlier and put back")
            + arrow + box("This list", _n(t["blocks"]), f"Version {b['source']['version']}", "end") + "</div>")


def steps_html(b) -> str:
    """The dated changes, as the repository's changelog tells them (its own words; collect() has checked each row's
    arithmetic and its totals against inputs/changes.csv)"""
    cell = lambda v, sign: f"{sign}{_n(v)}" if v else "—"                                    # noqa: E731
    rows = "".join(
        f'<tr><td>{_e(_long(_day(st["date"])) if st["date"] else "Start")}</td>'
        f'<td class="num">{_e(cell(st["removed"], "−"))}</td><td class="num">{_e(cell(st["added"], "+"))}</td>'
        f'<td class="num">{_n(st["blocks"])}</td><td class="txt">{_e(st["what"])}</td></tr>'
        for st in b["changelog"]["steps"])
    return ('<div class="tbl"><table><thead><tr><th>Date (UTC)</th><th class="num">Removed</th><th class="num">Added</th>'
            '<th class="num">Blocks after</th><th>What happened</th></tr></thead><tbody>' + rows + "</tbody></table></div>")


def versions_html(b) -> str:
    """The releases, newest first, each with the changelog's opening paragraph"""
    rows = []
    for v in b["changelog"]["versions"]:
        rows.append(f'<tr><td>{_e(v["version"])}</td><td>{_e(_long(_day(v["date"])) if v["date"] else "Not released yet")}</td>'
                    f'<td class="num">{_e(_n(v["blocks"]) if v["blocks"] else "No change")}</td>'
                    f'<td class="txt">{_e(v["summary"])}</td></tr>')
    return ('<div class="tbl"><table><thead><tr><th>Version</th><th>Released (UTC)</th><th class="num">Blocks on the list</th>'
            '<th>What changed</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


KEPT = ("On this list, set aside by Conor Grogan's ledger", YELLOW)
BOTH = ("On this list and on his main list", ORANGE)
NEITHER = ("On neither", SUBTLE)


def _january(b, g, lo: int, hi: int, top: float, label: str) -> str:
    W, H, ML, MR, MT, MB, fs = g["W"], g["H"], g["ML"], g["MR"], g["MT"], g["MB"], g["fs"]
    pw, ph = W - ML - MR, H - MT - MB
    on, kept = set(b["listed"]), set(b["diff"]["grogan"]["only_mine"])
    x = lambda h: ML + (h - lo) / (hi - lo) * pw                                              # noqa: E731
    y = lambda v: MT + (1 - v / top) * ph                                                     # noqa: E731
    frame, v, step = [], 0.0, _nice_step(top)
    while v <= top + 1e-9:
        frame.append(f'<line x1="{ML}" x2="{W - MR}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{BORDER}" stroke-width="1"/>'
                     f'<text x="{ML - 7}" y="{y(v) + fs / 3:.1f}" text-anchor="end" font-size="{fs}" fill="{MUTED}">'
                     f'{_e(_axis_label(v, ""))}</text>')
        v += step
    every = 100 if g["cls"] == "wide" else 200
    for hx in range(lo + (-lo % every), hi + 1, every):
        frame.append(f'<text x="{x(hx):.1f}" y="{H - 7}" text-anchor="middle" font-size="{fs}" fill="{MUTED}">'
                     f'{_e(_n(hx))}</text>')
    dots = {"both": [], "neither": [], "kept": []}
    for h in range(lo, hi + 1):
        en = b["extranonce"][h - 1]
        k = "kept" if h in kept else "both" if h in on else "neither"
        dots[k].append((h, en))
    r = 2.2 if g["cls"] == "wide" else 2.6
    path = lambda pts, colour, width: (f'<path d="{"".join(f"M{x(h):.1f} {y(en):.1f}h0" for h, en in pts)}" '          # noqa: E731
                                       f'stroke="{_e(colour)}" stroke-width="{width:g}" stroke-linecap="round" fill="none"/>')
    marks = "".join(
        f'<circle cx="{x(h):.1f}" cy="{y(en):.1f}" r="{r + 1:g}" fill="{_e(KEPT[1])}" stroke="{BG_ELEV}" stroke-width="1" '
        f'tabindex="0" data-tip="{_tip([f"Block {_n(h)}", f"Extra nonce {_n(en)}", KEPT[0]])}"/>' for h, en in dots["kept"])
    return _svg(g, "".join(frame) + path(dots["neither"], NEITHER[1], r * 2) + path(dots["both"], BOTH[1], r * 2) + marks, label)


def january_html(b) -> str:
    """The stretch of January 2009 where two counters ran side by side: every block's extra nonce, by which list has it"""
    j = b["january"]
    lo, hi = j["from"], j["to"]
    on, kept = set(b["listed"]), set(b["diff"]["grogan"]["only_mine"])
    n_kept = sum(1 for h in range(lo, hi + 1) if h in kept)
    n_both = sum(1 for h in range(lo, hi + 1) if h in on and h not in kept)
    n_none = (hi - lo + 1) - n_kept - n_both
    peak = max(b["extranonce"][lo - 1:hi])
    step = _nice_step(peak)
    top = math.ceil(peak / step) * step
    label = f"Extra nonce of blocks {_n(lo)} to {_n(hi)}, by block height"
    days = _span(_day(j["from_day"]), _day(j["to_day"]))
    return (f'<h3>The largest difference: {n_kept} blocks of January 2009</h3>'
            f'<p class="note">From block {_e(_n(lo))} to block {_e(_n(hi))} ({_e(days)}) this list keeps {n_kept} blocks that '
            f"Conor Grogan's ledger sets aside as collisions. At those heights the {n_both} blocks that are on both "
            f'lists climb on two extra-nonce lines, which reads as two counters running side by side. The {n_kept} sit on '
            f'those same two lines. The {n_none} blocks on neither list are scattered below and above them.</p>'
            '<div class="chart">' + _legend([(f"{BOTH[0]}: {n_both}", BOTH[1]), (f"{KEPT[0]}: {n_kept}", KEPT[1]),
                                               (f"{NEITHER[0]}: {n_none}", NEITHER[1])])
            + f'<p class="cap">Extra nonce (up) against block height (across), blocks {_e(_n(lo))} to {_e(_n(hi))}</p>'
            + _january(b, WIDE, lo, hi, top, label) + _january(b, NARROW, lo, hi, top, label) + "</div>")


# ── the block lookup ──────────────────────────────────────────────────────────────────────────────────────────────────
def _sep(n: int) -> str:
    return f"{n:,}"


def _k3(k: int) -> str:
    """thousandths as a number with three places, by whole-number arithmetic (the script twin does the same)"""
    return f"{k // 1000:,}.{k % 1000:03d}"


def _k5(k: int) -> str:
    """hundred-thousandths as a number with five places: a score as the scores file prints it"""
    return f"{k // 100000}.{k % 100000:05d}"


def lookup_view(lk: dict, cfg: dict, h: int) -> list:
    """One block's rows for the lookup, [[label, value]], from the lookup file. The script twin is SBL.view"""
    i = h - 1
    c = lk["code"][i]
    lane = lk["lane"][i]
    last = lk["lane_last"].get(str(lane))
    gap = 600 if h == 1 else lk["dt"][i - 1]
    m = lk["mhs"][i]
    s = lk["score"].get(str(h))
    t = lk["t0"] + sum(lk["dt"][:i])
    out = [["Mined", dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M") + " UTC"]]
    flags = [cfg["flags"][k] for k in range(3) if (c >> (7 + k)) & 1]
    if c & 1:
        name = lk["basis"][((c >> 10) & 15) - 1]
        out.append(["This list", "On the list: " + "; ".join([cfg["basis"].get(name, name)] + flags)])
    else:
        out.append(["This list", "Not on the list"])
    out.append(["Other lists", f"Conor Grogan: {cfg['grogan'][(c >> 3) & 3]} · Wicked: {cfg['wicked'][(c >> 1) & 1]}"])
    out.append(["Group", cfg["groups"][(c >> 5) & 3]])
    out.append(["Nonce lane", f"Lane {lane}" + (", outside the pattern's lanes" if last is None
                                               else ", in use" if h <= last else f", retired after block {_sep(last)}")])
    out.append(["Extra nonce", _sep(lk["en"][i])])
    out.append(["Since the block before",
                f"{_sep(gap)} seconds (nominal: block 1 came five days after the genesis block)" if h == 1
                else f"{_sep(gap)} seconds" + (" (its clock is not after the clock of the block before)" if gap <= 0 else "")])
    out.append(["Implied hash rate", "None" if m < 0 else f"{_k3(m)} MH/s"])
    out.append(["Score", "None: only a block in dispute has a score" if s is None else _k5(s)])
    out.append(["Reward", f"Unspent at block {_sep(lk['tip'])}" if (c >> 2) & 1 else "Spent"])
    return out


def lookup_html(b, inline="", src=""):
    """The lookup's controls. `inline` = the lookup's data as text, to carry it inside the page; without it the script
    fetches the data from `src` the first time a block is looked up"""
    last = b["totals"]["blocks_in_range"]
    cfg = json.dumps(LOOKUP_WORDS, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    data = ""
    if inline:
        data = ('<script type="application/json" id="lk-data">'
                + inline.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026") + "</script>")
    tries = "".join(f'<button type="button" data-lk="{h}">Block {_e(_n(h))}</button>' for h in (1, 9, 170, 26796))
    return (f'<div id="lk" data-src="{_e(src)}" data-last="{last}">'
            f'<div class="lkf"><label for="lk-h">Block height, 1 to {_e(_n(last))}</label>'
            f'<input id="lk-h" type="number" inputmode="numeric" min="1" max="{last}" step="1" placeholder="170" autocomplete="off">'
            f'<button type="button" id="lk-go">Look up</button>{tries}</div>'
            f'<p class="cap" id="lk-msg" role="status"></p><div class="lko" id="lk-out" hidden></div></div>'
            f'<script type="application/json" id="lk-cfg">{cfg}</script>{data}')


def compare_html(b) -> str:
    rows = "".join(
        f'<tr><td>{_a(c["url"], c["name"])}</td><td class="num">{_n(c["blocks"])}</td><td class="num">{_n(c["both"])}</td>'
        f'<td class="num">{_n(c["only_mine"])}</td><td class="num">{_n(c["only_theirs"])}</td></tr>' for c in b["compare"])
    return ('<div class="tbl"><table><thead><tr><th>List</th><th class="num">Blocks</th><th class="num">On both</th>'
            '<th class="num">Only on this list</th><th class="num">Only on theirs</th></tr></thead><tbody>'
            + rows + "</tbody></table></div>")


def score_html(b) -> str:
    s = b["score"]
    g = s["groups"]
    total = sum(g.values())
    parts = [("Agreed: in a lane in use and on all three lists", g["agreed"], ORANGE),
             ("In dispute: in a lane in use, not on all three", g["disputed"], YELLOW),
             ("Other: nonce outside the lanes in use", g["other"], SUBTLE)]
    split = (CHART_WM
             + _legend([(f"{n}: {_n(v)} ({_pct(v, total)})", c) for n, v, c in parts])
             + '<div class="split" role="group" aria-label="Every block of the range by group">'
             + "".join(f'<div style="flex:{v} 0 0;background:{_e(c)}" tabindex="0" aria-label="{_e(n)}: {_e(_n(v))} blocks" '
                       f'data-tip="{_tip([n, f"{_n(v)} blocks", f"{_pct(v, total)} of blocks 1 to {_n(total)}"])}"></div>'
                       for n, v, c in parts) + "</div></div>")
    rows = "".join(
        '<tr><td>{}</td><td class="num">{}</td><td class="num">{}</td><td class="num">{}</td><td class="num">{}</td></tr>'.format(
            _e("{:g} to {:g}".format(x["from"], x["to"])), _n(x["found"]), _n(x["on_list"]), _n(x["unspent"]),
            _e("{:,.1f}".format(x["others_expected"])))
        for x in s["bands"])
    table = ('<div class="tbl"><table><thead><tr><th>Score</th><th class="num">Blocks in dispute</th>'
             '<th class="num">On this list</th><th class="num">Reward unspent</th>'
             '<th class="num">Other miners\' blocks expected</th></tr></thead><tbody>' + rows + "</tbody></table></div>")
    return split + table


def _others(q) -> str:
    out = []
    if q["grogan"]:
        out.append(f"Grogan ({q['grogan']})")
    if q["wicked"]:
        out.append("Wicked")
    return ", ".join(out) or "—"


def questions_html(b) -> str:
    qs = b["open_questions"]
    counts = b["open_question_counts"]
    chips = [f'<button type="button" data-oq="all" aria-pressed="true">All<b>{len(qs)}</b></button>']
    for key, (short, long_) in QUESTIONS.items():
        if counts.get(key):
            chips.append(f'<button type="button" data-oq="{_e(key)}" aria-pressed="false" title="{_e(long_)}">'
                         f'{_e(short)}<b>{counts[key]}</b></button>')
    head = (("Block", ""), ("Mined (UTC)", ""), ("Why it is here", ""), ("Listed", ""), ("Other lists", ""),
            ("Nonce lane", ""), ("MH/s", "num"), ("Score", "num"), ("Reward", ""))
    rows = []
    for q in qs:
        short = QUESTIONS.get(q["question"], (q["question"], ""))[0]
        lane = (q["lane"] or "Outside") + ("" if q["lane_status"] in ("active", "outside") else f" ({q['lane_status']})")
        if q["score"] is not None:
            score = _e(_score(q["score"])) + (f' <span class="s">low {_e(_score(q["score_low"]))}</span>'
                                              if q["score_low"] is not None else "")
        else:
            score = _e(f"{_score(q['as_if'])} if in a lane" if q["as_if"] is not None else "Not scored")
        cells = (_a(f"{MEMPOOL}/block/{q['hash']}", _n(q["height"])), _e(_long(_day(q["date"]))), _e(short),
                 _e("Yes" if q["on_list"] else "No"), _e(_others(q)), _e(lane),
                 _e("—" if q["mhs"] is None else _mhs(q["mhs"])), score, _e(_cap(q["status"])))
        spans = "".join(
            f'<span data-l="{_e(name)}" class="{(cls + (" ok" if name == "Reward" and q["status"] == "unspent" else "")).strip()}">{c}</span>'
            for (name, cls), c in zip(head, cells))
        rows.append(f'<div class="q" data-q="{_e(q["question"])}" data-h="{q["height"]}"><div class="qr">{spans}</div>'
                    f'<p class="qn">{_e(_cap(q["note"]))}</p></div>')
    header = '<div class="qr hd">' + "".join(f'<span class="{cls}">{_e(name)}</span>' for name, cls in head) + "</div>"
    return ('<div id="oq"><div class="chips">' + "".join(chips) + '</div>'
            f'<p class="cap" id="oq-n">All {len(qs)} blocks</p>'
            '<div class="ql">' + header + "".join(rows) + "</div></div>")


def spend_groups(b) -> list:
    """The spent rewards by the transaction that spent them, in chain order: [{"height", "txid", "rewards": [the data
    file's spend rows], "btc"}]"""
    by = {}
    for sp in b["spends"]:
        g = by.setdefault((sp["spent_height"], sp["spent_txid"]),
                          {"height": sp["spent_height"], "txid": sp["spent_txid"], "rewards": [], "btc": 0.0})
        g["rewards"].append(sp)
        g["btc"] += float(sp["btc"])
    return [by[k] for k in sorted(by)]


def spends_dated(b) -> bool:
    """does every spend carry the time of its block? (The repository records it from version 1.3; before that the
    page prints block heights only)"""
    return bool(b["spends"]) and all(sp.get("spent_time") for sp in b["spends"])


def _when(sp, dated: bool) -> str:
    """", Jul 23, 2010" after a spend's block height, or nothing"""
    return f", {_long(_day(sp['spent_time']))}" if dated else ""


def _blocks_list(heights) -> str:
    hs = [_n(h) for h in heights]
    return ("block " + hs[0]) if len(hs) == 1 else "blocks " + ", ".join(hs[:-1]) + " and " + hs[-1]


def spent_charts_html(b) -> str:
    """Every spend of a reward on the list, three ways: where the spends sit on the whole chain, how much each
    spending transaction moved, and each reward from the block it was mined in to the block it was spent in. The axes
    are block heights; a spend's date is printed beside its height once the data has it (the repository records
    the time of a spend's block from version 1.3)"""
    groups = spend_groups(b)
    if not groups:
        return '<p class="note">No reward on the list has been spent.</p>'
    dated = spends_dated(b)
    tip = b["tip"]["height"]
    last = groups[-1]["height"]
    spent_btc = sum(g["btc"] for g in groups)

    def tx_tip(g):
        n = len(g["rewards"])
        return [f"Spent at block {_n(g['height'])}{_when(g['rewards'][0], dated)}", f"{_n(g['btc'])} BTC",
                f"{n} reward{'s' if n != 1 else ''}: {_blocks_list(r['height'] for r in g['rewards'])}",
                f"Transaction {g['txid'][:12]}…"]

    # 1. the whole chain, genesis to the block the spend status was read at
    marks = "".join(f'<i style="left:{g["height"] / tip * 100:.3f}%" tabindex="0" data-tip="{_tip(tx_tip(g))}" '
                    f'aria-label="{_e(" · ".join(tx_tip(g)))}"></i>' for g in groups)
    quiet = (f'<div class="quiet" style="left:{last / tip * 100:.3f}%">No spend in the {_e(_n(tip - last))} blocks since '
             f'block {_e(_n(last))}{_e(_when(groups[-1]["rewards"][0], dated))}</div>')
    refs = "".join(f'<span class="c" style="left:{h / tip * 100:.2f}%">{_e(_n(h))}</span>' for h in range(210_000, tip, 210_000)
                   if (tip - h) / tip > 0.08)
    whole = (CHART_WM
             + _legend([("A block in which a reward on the list was spent", ORANGE)])
             + f'<div class="strip" role="group" aria-label="Every spend of a reward on the list, by block height">{quiet}{marks}</div>'
             + f'<div class="sax"><span style="left:0">Block 0</span>{refs}<span style="right:0">Block {_e(_n(tip))}</span></div></div>')

    # 2. by spending transaction, in chain order
    by_tx = (CHART_WM
             + '<p class="cap">Bitcoin spent by each transaction; the label is the block the transaction is in</p>' + _hbars([
        {"name": f"In block {_n(g['height'])}", "short": _n(g["height"]), "v": g["btc"], "colour": ORANGE,
         "num": f"{_n(g['btc'])} BTC", "tip": tx_tip(g)} for g in groups], cls="tx") + "</div>")

    # 3. each reward, from mined to spent
    top = math.ceil(last / 10_000) * 10_000
    rows = []
    for sp in b["spends"]:
        m, x = sp["height"], sp["spent_height"]
        tip_lines = [f"Block {_n(m)}", f"{float(sp['btc']):,.0f} BTC", f"Mined at block {_n(m)}, {_long(_day(sp['date']))}",
                     f"Spent at block {_n(x)}{_when(sp, dated)}, {_n(x - m)} blocks later"]
        rows.append(
            f'<div class="row" data-tip="{_tip(tip_lines)}"><div class="name">{_name("Block " + _n(m), _n(m))}</div>'
            f'<div class="track" tabindex="0" aria-label="{_e(" · ".join(tip_lines))}">'
            f'<div class="ln" style="left:{m / top * 100:.3f}%;width:{(x - m) / top * 100:.3f}%"></div>'
            f'<div class="d m" style="left:{m / top * 100:.3f}%"></div><div class="d s" style="left:{x / top * 100:.3f}%"></div></div>'
            f'<div class="num">{_e(_n(x))}</div></div>')
    step = _nice_step(top, 4)
    axis = "".join(f'<span class="{"c" if v else ""}" style="left:{v / top * 100:.2f}%">{_e(_n(v))}</span>'
                   for v in range(0, top, int(step)))
    each = (CHART_WM
            + '<div class="legend"><span><i class="dot" style="background:' + _e(ORANGE) + '"></i>Mined</span>'
            '<span><i class="ring"></i>Spent</span><span>The number on the right is the block of the spend</span></div>'
            '<div class="bars db">' + "".join(rows) + f'<div class="sax">{axis}</div></div></div>')
    return (f'<h3>Every spend, on the whole chain</h3><p class="note">Each line is a block in which a reward on the list was '
            f'spent. The bar runs from the genesis block to block {_e(_n(tip))}, where the spend status was read. All '
            f'{_e(_n(len(groups)))} such blocks are in the first {_e(_pct(last, tip))} of it, some too close together to '
            f'tell apart at this scale.</p>' + whole
            + f'<h3>By spending transaction</h3><p class="note">The {_e(_n(len(b["spends"])))} rewards left in '
              f'{_e(_n(len(groups)))} transactions, {_e(_n(spent_btc))} BTC in all. One of them, in block '
              f'{_e(_n(max(groups, key=lambda g: g["btc"])["height"]))}, spent '
              f'{_e(_n(len(max(groups, key=lambda g: g["btc"])["rewards"])))} rewards at once.</p>' + by_tx
            + '<h3>From mined to spent</h3><p class="note">One row for each spent reward: the block it was mined in, the block '
              'it was spent in, and the wait between the two.</p>' + each)


def spends_html(b) -> str:
    dated = spends_dated(b)                                  # a "Spent (UTC)" column once the repository records the time
    rows = "".join(
        "<tr><td>" + _a(MEMPOOL + "/block/" + s["hash"], _n(s["height"])) + "</td><td>" + _e(_long(_day(s["date"]))) + "</td>"
        + '<td class="num">' + _e("{:,.2f}".format(float(s["btc"]))) + '</td><td class="num">' + _n(s["spent_height"]) + "</td>"
        + ("<td>" + _e(_long(_day(s["spent_time"]))) + "</td>" if dated else "")
        + "<td>" + _a(MEMPOOL + "/tx/" + s["spent_txid"], s["spent_txid"][:12] + "…") + "</td></tr>"
        for s in b["spends"])
    return ('<div class="tbl"><table><thead><tr><th>Block</th><th>Mined (UTC)</th><th class="num">Reward, BTC</th>'
            '<th class="num">Spent at block</th>' + ("<th>Spent (UTC)</th>" if dated else "")
            + "<th>Spending transaction</th></tr></thead><tbody>" + rows + "</tbody></table></div>")


# ── the page ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def render(b, price=None, lookup_text="", site=None):
    """The whole page from collect()'s data. `price` = a bitcoin price in USD for the dollar figure on one card, or None
    (then no dollar figure). `lookup_text` = the lookup's data, to carry it inside the page; a site that serves that
    data as a file of its own leaves it empty and names the file in `site`. `site` = what surrounds the page's own
    content: any of SITE's keys"""
    site = dict(SITE, **(site or {}))
    t, src, tip = b["totals"], b["source"], b["tip"]
    repo = "https://" + src["repo"]
    at = site["files"]
    mined, unspent = t["total_sat"] / 1e8, t["unspent_sat"] / 1e8
    first, last = _day(t["first_day"]), _day(t["last_day"])
    read = dt.datetime.fromisoformat(tip["read_utc"].replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    asof = f"block {tip['height']:,} ({read.strftime('%Y-%m-%d %H:%M')} UTC)"
    usd = f" · about ${unspent * price / 1e9:,.1f} billion at the latest daily close" if price else ""
    s = b["score"]
    oq_n = len(b["open_questions"])
    spent_last = max(x["spent_height"] for x in b["spends"]) if b["spends"] else None
    spent_last_day = _when(max(b["spends"], key=lambda x: x["spent_height"]), True) if spends_dated(b) else ""
    meta_desc = (f"The {_n(t['blocks'])} early Bitcoin blocks attributed to the Patoshi pattern, the mining fingerprint widely "
                 f"believed to be Satoshi Nakamoto's: the bitcoin they hold, the evidence, the open questions, and how to "
                 f"check it all against your own node.")

    headline = "".join([
        _card("Blocks on the list", _n(t["blocks"]),
                 f"Heights {t['first_block']:,} to {t['last_block']:,} · {_long(first)} to {_long(last)} · "
                 f"{_pct(t['blocks'], t['blocks_in_range'])} of the blocks in that range"),
        _card("Mined", f"{_n(mined)} BTC", f"{_pct(mined, MAX_SUPPLY_BTC, 2)} of the 21 million bitcoin there will ever be"),
        _card("Never spent", f"{_n(unspent)} BTC", f"{t['unspent']:,} rewards · {_pct(unspent, mined)} of what was mined{usd}", "hot"),
        _card("Spent", f"{_n(t['spent_sat'] / 1e8)} BTC", f"{t['spent']} rewards, all in 2009 and 2010"),
    ])
    second = "".join([
        _card("On both other public lists", _n(t["on_both_others"]),
                 f"{_pct(t['on_both_others'], t['blocks'])} of this list is on Conor Grogan's list and on Wicked's"),
        _card("From the starting list", _n(b["compare"][2]["both"]),
                 f"Of Ben Sigman's {b['compare'][2]['blocks']:,} · {b['compare'][2]['only_mine']:,} added and "
                 f"{b['compare'][2]['only_theirs']:,} removed since"),
        _card("Blocks in dispute", _n(s["disputed"]),
                 f"In a lane in use but not on all three lists · {s['at_half']:,} score one half or more"),
        _card("Open questions", _n(oq_n), "Blocks picked out for a second look, each with its readings"),
    ])

    head = site["head"].replace("{description}", _e(meta_desc))
    top = site["top"] or ('<div class="top"><span class="brand name">Satoshi blocks</span>\n<span class="nav">'
                          + _a(repo, src["repo"]) + "</span></div>")
    pinned = " ({}, commit {})".format(src["tag"], src["commit"][:12]) if src.get("tag") and src.get("commit") else ""
    foot = "".join("<p>" + para + "</p>\n" for para in site["foot"])

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(site["title"])}</title>
<meta name="description" content="{_e(meta_desc)}">
{head}<style>{CSS}</style>
</head>
<body>
<div class="wrap">

{top}

<h1>Satoshi Blocks</h1>
<p class="lede">In 2013 Sergio Demian Lerner showed that one miner found most of the blocks of Bitcoin's first year, and that
its software left a fingerprint in every block it found. He named that miner Patoshi, and it is widely believed to be
Satoshi Nakamoto. This page shows the {_e(_n(t['blocks']))} blocks attributed to that pattern, the bitcoin they hold, and the
evidence block by block.</p>
<p class="lede dim">The pattern says which blocks one miner found. It does not say who holds the keys, and nothing here proves
ownership. The list, the method and the tools to check both against your own node are public:
{_a(repo, src['repo'])}, version {_e(src['version'])}. Spent and unspent as of {_e(asof)}. Hover over a chart, or tap it, for
the figures at that point.</p>

<div class="cards">{headline}</div>
<div class="cards">{second}</div>

<h2>When the blocks were mined</h2>
{when_html(b)}

<h2>The fingerprint</h2>
<p class="note">Three things set these blocks apart, and all three are in data that any full node holds: the block header's
nonce, the extra nonce in the block's first transaction, and the time since the block before it.</p>
{readings_html(b)}

<h3>Nonce lanes</h3>
<p class="note">Read a certain way, a block's nonce falls in one of {len(b['lanes']['listed'])} equal lanes. Other miners'
nonces spread evenly across all of them. The pattern's sit in five, lanes 0, 2, 3, 4 and 5, and it never used lane 1. Three of
the five were retired before the pattern stopped, and a block in a lane after its retirement is read as another miner's.</p>
{lanes_html(b)}

<h3>The extra-nonce counter</h3>
<p class="note">The early client kept a counter, the extra nonce, that climbed while the program ran and began again near zero
when it restarted. For most miners it rose by one with every block on the chain. The pattern's counter climbed at its own,
faster pace, so its blocks draw their own steep lines, apart from everyone else's.</p>
{counter_html(b)}

<h3>Speed</h3>
<p class="note">A client that starts each block at nonce zero needs about as many hashes as the nonce it ends on, so the nonce
over the seconds since the last block is roughly the hash rate it needed. Most other blocks imply well under 1 MH/s, a single
machine of the time. Most of the pattern's imply several times that. A block in a lane in use that implies
{_e(_mhs(b['speed_rule']['mhs']))} MH/s or more over at least a minute is on the list by that alone:
{_e(_n(t['fast']))} of the list's blocks pass that test.</p>
{rate_html(b)}

<h2>How the list was made</h2>
<p class="note">The list is not the output of a formula. It began as a public list and was corrected in dated steps, each one
decided block by block and each one recorded with its reason. It started with events: in December 2026 two rewards on the
starting list moved, and each spend showed that the block was another miner's.</p>
{flow_html(b)}
{steps_html(b)}
<p class="note">Every change, with the evidence for it: {_a(at + '/inputs/changes.csv', 'inputs/changes.csv')}. The full
account: {_a(at + '/METHODOLOGY.md', 'METHODOLOGY.md')}.</p>

<h2>How it compares</h2>
<p class="note">Three public lists name the pattern's blocks. {_e(_n(t['on_both_others']))} blocks are on this list and on
both of the other two current ones, {_e(_pct(t['on_both_others'], t['any_of_three']))} of the {_e(_n(t['any_of_three']))}
blocks that any of the three names.</p>
{compare_html(b)}
<p class="note">The other lists were read on Dec. 30, 2026: Conor Grogan's ledger at commit <code>ebdaaf8</code> and Wicked's
file of that day. "Only on this list" and "only on theirs" are differences of judgment, block by block, and most of them are
among the open questions below.</p>
{january_html(b)}

<h2>The score, for the blocks in dispute</h2>
<p class="note">Every block of the range is read the same way and put in one of three groups. Only the blocks in dispute get a
score: the share of pattern blocks among disputed blocks that read alike. It is fitted to a count, never reads whether a
reward was spent, and is not a verdict on any one block. A score between about 0.2 and 0.9 is the method saying it does
not know.</p>
{score_html(b)}
<p class="note">{_e(_n(s['at_half']))} of the {_e(_n(s['disputed']))} disputed blocks score one half or more;
{_e(_n(s['at_half_on_list']))} of those are on this list and {_e(_n(s['at_half_unspent']))} of their rewards are unspent.
The last column is how many of each band's blocks the count says are other miners' whose nonce landed in a lane by chance.</p>

<h2>Look up a block</h2>
<p class="note">Every block from 1 to {_e(_n(t['blocks_in_range']))}, on the list or not: when it was mined, its nonce lane,
its extra nonce, the hash rate it implies, which lists carry it, its score if it is in dispute, and whether its reward has
been spent.</p>
{lookup_html(b, lookup_text, site["lookup_src"])}

<h2>Open questions</h2>
<p class="note">{_e(_n(oq_n))} blocks worth a second look: blocks on the list that sit on another miner's run or score low,
every block another list carries and this one does not, and a few on no list that read like the pattern. None of them is
decided. A spend would settle most of them. If you can settle one,
{_a(repo + '/issues', 'open an issue')}.</p>
{questions_html(b)}

<h2>The {_e(_n(t['spent']))} spent rewards</h2>
<p class="note">{_e(_n(t['spent']))} rewards on the list have been spent, {_e(_n(t['spent_sat'] / 1e8))} BTC in all, the last
of them at block {_e(_n(spent_last) if spent_last else '—')}{_e(spent_last_day)}. Block 9's is the best known: its coins funded the first
payment on the chain, to Hal Finney, in block 170. A reward that moves today is checked against the pattern before
anything else: both rewards that moved in December 2026 turned out to be another miner's.</p>
{spent_charts_html(b)}
<h3>The spent rewards, one by one</h3>
{spends_html(b)}

<h2>Version history</h2>
<p class="note">Each release of the list is a tag in the repository. This page shows version {_e(src['version'])}.</p>
{versions_html(b)}

<h2>Check it yourself</h2>
<p class="note">Everything on this page can be rebuilt from a Bitcoin Core node and the files in the repository. The checker
runs on the Python standard library alone.</p>
<pre>git clone https://{_e(src['repo'])}
cd satoshi-blocks
python3 verify.py                                 # offline: about a minute
python3 verify.py --node http://127.0.0.1:8332    # also against your own node</pre>
<ul class="plain">
<li>{_a(at + '/data/satoshi_blocks.csv', 'data/satoshi_blocks.csv')}: the list, one row per block, with each reward's
outpoint, public key and address, its readings and how it came onto the list.</li>
<li>{_a(at + '/data/open_questions.csv', 'data/open_questions.csv')}: the open questions above, with every reading.</li>
<li>{_a(at + '/data/scores_1_54316.csv.gz', 'data/scores_1_54316.csv.gz')}: every block of the range with every reading,
on the list or not.</li>
<li>{_a(at + '/METHODOLOGY.md', 'METHODOLOGY.md')}, {_a(at + '/DATA.md', 'DATA.md')} and
{_a(at + '/CHANGELOG.md', 'CHANGELOG.md')}: the method, the columns and what changed in each version.</li>
</ul>
<p class="note">The list stands on other people's work: Sergio Demian Lerner found the pattern, Kim Nilsson its nonce
boundaries, Jameson Lopp and Ben Sigman published the list this one started from, Conor Grogan the table of lane
retirements and an independent ledger, and Wicked the Patoshi Pattern page. Eli Nagar, Dale Powell and mononaut caught
errors, flagged a moved reward and proposed tests. The repository's README credits each in full. Code under the MIT license, data and documents under
Creative Commons Attribution 4.0.</p>

<div class="foot">
<p>List version {_e(src['version'])}{_e(pinned)}. Spend status read at {_e(asof)},
block hash {_e(tip['hash'])}.</p>
{foot}</div>

</div>
<div class="tip" id="tip" role="tooltip"></div>
<script>{JS}</script>
</body>
</html>
"""
    return page.replace(WM, _e(site["watermark"]))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(root, "dashboard.html"), help="the page to write (default: dashboard.html here)")
    ap.add_argument("--open", action="store_true", help="open the page in a browser once it is written")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    try:
        data, lookup = collect(Local(root))
    except Problem as e:
        print("not drawn: " + str(e), file=sys.stderr)
        print("run `python3 verify.py` to see what is wrong with the files", file=sys.stderr)
        return 1
    # links to the repository's files: beside the page when it is written inside this folder, else the public copies
    # (a page written elsewhere would otherwise carry this machine's folder names)
    rel = os.path.relpath(root, os.path.dirname(out))
    files = rel.replace(os.sep, "/") if not rel.startswith("..") else "https://" + REPO_URL + "/blob/main"
    page = render(data, lookup_text=lookup, site={"files": files})
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    os.replace(tmp, out)
    t = data["totals"]
    print("{:,} blocks, {:,.2f} BTC mined, {:,.2f} BTC never spent at block {:,} (version {})".format(
        t["blocks"], t["total_sat"] / 1e8, t["unspent_sat"] / 1e8, data["tip"]["height"], data["source"]["version"]))
    print("wrote {} ({:,} bytes): open it in a browser".format(out, len(page.encode("utf-8"))))
    if a.open:
        import webbrowser
        webbrowser.open("file://" + out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
