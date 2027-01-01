#!/usr/bin/env python3
"""Read the early chain from your own Bitcoin Core node and write the tables everything else here is computed from.

It needs only `rest=1` in bitcoin.conf: no RPC password, no wallet, no transaction index. Standard library only.

    # the chain table: one row per block, heights 0 to 55,000 (about two minutes on a local node)
    python3 tools/extract_chain.py chain  --node http://127.0.0.1:8332 --out data/chain_0_55000.csv.gz

    # which of those block rewards are unspent right now, and the tip that answer is true at
    python3 tools/extract_chain.py status --node http://127.0.0.1:8332 --chain data/chain_0_55000.csv.gz \
                                          --out data/coinbase_status.csv.gz --tip-out data/tip.json

    # the transaction that spent a reward and the time of its block, found in the block you name (one line per
    # reward: height,spent_height)
    python3 tools/extract_chain.py spends --node http://127.0.0.1:8332 --chain data/chain_0_55000.csv.gz \
                                          --hints inputs/spends.csv --out /tmp/spends_found.csv
"""
import argparse
import csv
import http.client
import json
import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import btc  # noqa: E402

LAST_HEIGHT = 55_000
CHAIN_COLUMNS = ["height", "hash", "time", "nonce", "tx_count", "coinbase_txid", "coinbase_script", "extranonce",
                 "outputs", "out_type", "pubkey", "address", "value_sat"]
UTXO_BATCH = 15                      # Bitcoin Core answers at most 15 outpoints per getutxos call


class Node:
    """A Bitcoin Core REST endpoint over one kept-alive connection"""

    def __init__(self, url):
        u = urllib.parse.urlparse(url)
        if u.scheme != "http" or not u.hostname:
            raise SystemExit("--node must look like http://127.0.0.1:8332")
        self.host, self.port, self.conn = u.hostname, u.port or 8332, None

    def get(self, path, tries=4):
        for attempt in range(tries):
            try:
                if self.conn is None:
                    self.conn = http.client.HTTPConnection(self.host, self.port, timeout=60)
                self.conn.request("GET", "/rest/" + path)
                r = self.conn.getresponse()
                body = r.read()
                if r.status != 200:
                    raise RuntimeError(f"HTTP {r.status} for {path}: {body[:120]!r}")
                return json.loads(body)
            except (OSError, http.client.HTTPException, RuntimeError):
                self.conn = None
                if attempt == tries - 1:
                    raise
                time.sleep(0.5 * (attempt + 1))

    def tip(self):
        c = self.get("chaininfo.json")
        return c["blocks"], c["bestblockhash"]



def block_row(node, height):
    bh = node.get(f"blockhashbyheight/{height}.json")["blockhash"]
    b = node.get(f"block/{bh}.json")
    if b["height"] != height:
        raise RuntimeError(f"asked for block {height}, got {b['height']}")
    cb = b["tx"][0]
    script = bytes.fromhex(cb["vin"][0]["coinbase"])
    out = cb["vout"][0]
    kind, pubkey, address = btc.decode_output(bytes.fromhex(out["scriptPubKey"]["hex"]))
    en = btc.extranonce(script)
    return [height, b["hash"], b["time"], b["nonce"], b["nTx"], cb["txid"], script.hex(), "" if en is None else en,
            len(cb["vout"]), kind, pubkey, address, round(out["value"] * 100_000_000)]


def cmd_chain(a):
    node = Node(a.node)
    tip, _ = node.tip()
    if tip < a.last:
        raise SystemExit(f"the node is at block {tip:,}; it must be past {a.last:,}")
    t0 = time.time()
    with btc.open_out(a.out) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CHAIN_COLUMNS)
        for h in range(a.last + 1):
            w.writerow(block_row(node, h))
            if h % 5000 == 0 and h:
                print(f"  block {h:,} ({time.time() - t0:.0f} s)", file=sys.stderr)
    print(f"wrote {a.last + 1:,} blocks to {a.out} in {time.time() - t0:.0f} s")


def read_chain(path):
    with btc.open_in(path) as f:
        return list(csv.DictReader(f))


def status_pass(node, rows):
    """{height: unspent} for every block's first coinbase output, and the set of tips the node answered at"""
    out, tips = {}, set()
    for i in range(0, len(rows), UTXO_BATCH):
        part = rows[i:i + UTXO_BATCH]
        r = node.get("getutxos/" + "/".join(f"{x['coinbase_txid']}-0" for x in part) + ".json")
        if len(r["bitmap"]) != len(part):
            raise RuntimeError("getutxos answered a different number of outpoints than asked")
        tips.add((r["chainHeight"], r["chaintipHash"]))
        for x, bit in zip(part, r["bitmap"]):
            out[int(x["height"])] = bit == "1"
    return out, tips


def cmd_status(a):
    node = Node(a.node)
    rows = read_chain(a.chain)
    for attempt in range(4):                       # the answer must hold at ONE tip: read again if a block arrived meanwhile
        status, tips = status_pass(node, rows)
        if len(tips) == 1:
            break
        print(f"  the tip moved during the read ({sorted(t[0] for t in tips)}); reading again", file=sys.stderr)
    else:
        raise SystemExit("the tip kept moving; run it again")
    (tip_height, tip_hash), = tips
    with btc.open_out(a.out) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["height", "coinbase_txid", "vout", "unspent"])
        for x in rows:
            w.writerow([x["height"], x["coinbase_txid"], 0, int(status[int(x["height"])])])
    tip = {"tip_height": tip_height, "tip_hash": tip_hash,
           "read_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with open(a.tip_out, "w") as f:
        json.dump(tip, f, indent=1)
        f.write("\n")
    n = sum(status.values())
    print(f"{n:,} of {len(rows):,} first coinbase outputs unspent at block {tip_height:,} ({tip_hash})")


def utc(ts):
    """a block's Unix time as the list prints it, 2009-01-09T02:54:25Z"""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(ts)))


def spend_in_block(node, txid, spent_height):
    """(the transaction in block `spent_height` that spends output 0 of `txid`, or None; that block's time)"""
    bh = node.get(f"blockhashbyheight/{spent_height}.json")["blockhash"]
    b = node.get(f"block/{bh}.json")
    for tx in b["tx"]:
        for vin in tx["vin"]:
            if vin.get("txid") == txid and vin.get("vout") == 0:
                return tx["txid"], b["time"]
    return None, b["time"]


def find_spend(node, txid, spent_height):
    """the transaction in block `spent_height` that spends output 0 of `txid`, or None"""
    return spend_in_block(node, txid, spent_height)[0]


def cmd_spends(a):
    node = Node(a.node)
    cb = {int(x["height"]): x["coinbase_txid"] for x in read_chain(a.chain)}
    found = missing = 0
    with open(a.hints, newline="") as f, btc.open_out(a.out) as g:
        w = csv.writer(g, lineterminator="\n")
        w.writerow(["height", "spent_height", "spent_txid", "spent_time_utc"])
        for r in csv.DictReader(f):
            h, sh = int(r["height"]), int(r["spent_height"])
            txid, when = spend_in_block(node, cb[h], sh)
            if txid is None:
                missing += 1
                print(f"  block {h:,}: no transaction in block {sh:,} spends its reward", file=sys.stderr)
            else:
                found += 1
            w.writerow([h, sh, txid or "", utc(when)])
    print(f"{found} spends found, {missing} not found")
    if missing:
        raise SystemExit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("chain")
    c.add_argument("--node", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--last", type=int, default=LAST_HEIGHT)
    c.set_defaults(fn=cmd_chain)
    s = sub.add_parser("status")
    s.add_argument("--node", required=True)
    s.add_argument("--chain", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--tip-out", required=True)
    s.set_defaults(fn=cmd_status)
    x = sub.add_parser("spends")
    x.add_argument("--node", required=True)
    x.add_argument("--chain", required=True)
    x.add_argument("--hints", required=True)
    x.add_argument("--out", required=True)
    x.set_defaults(fn=cmd_spends)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
