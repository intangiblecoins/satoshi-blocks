# Satoshi blocks

A list of the 22,462 early Bitcoin blocks I attribute to the Patoshi pattern, with the public key and address of every
reward, how each block got onto the list, and the tools to check all of it against your own node.

"Patoshi" is the name Sergio Demian Lerner gave to one early miner whose blocks share a fingerprint in their nonces and
extra nonces. That miner is widely believed to be Satoshi Nakamoto. The pattern says which blocks one miner found. It
does not say who holds the keys, and nothing here proves ownership.

| | |
|---|---|
| Blocks on the list | 22,462, heights 1 to 54,316 (January 9, 2009 to May 3, 2010) |
| Mined | 1,123,102.49 BTC |
| Unspent | 22,443 rewards, 1,122,152.49 BTC, at block 982,332 (December 30, 2026) |
| Spent | 19 rewards, 950 BTC, all in 2009 and 2010 |
| Agreed by two other public lists | 22,298 blocks |

All dates in this repository are UTC.

## Download

| File | What it is |
|---|---|
| [`data/satoshi_blocks.csv`](data/satoshi_blocks.csv) | The list. One row per block: height, time, block hash, reward outpoint, value, public key, address, nonce, extra nonce, lane, score, how it got on the list, spent or unspent. |
| [`data/satoshi_pubkeys.txt`](data/satoshi_pubkeys.txt) | The 22,462 public keys, one per line, in height order. |
| [`data/satoshi_addresses.txt`](data/satoshi_addresses.txt) | The address form of each key, one per line, same order. |
| [`data/open_questions.csv`](data/open_questions.csv) | The 148 blocks where my list, my score and the other lists do not line up. |
| [`data/scores_1_54316.csv.gz`](data/scores_1_54316.csv.gz) | Every block from 1 to 54,316 with every reading and both scores, on the list or not. |
| [`data/chain_0_55000.csv.gz`](data/chain_0_55000.csv.gz) | The chain data everything is computed from, read from Bitcoin Core. |
| [`inputs/changes.csv`](inputs/changes.csv) | Every block added to or removed from the list, with the date and the reason. |

Column by column: [DATA.md](DATA.md).

**About the addresses.** These rewards are pay-to-public-key outputs. The coins sit under the key itself. The address
is the usual way to name that key, and it is what explorers show, but it is a different script: coins later sent *to*
one of these addresses are not the block reward, and they are not counted here. Use the outpoint (`coinbase_txid`,
`vout`) when you want the reward itself.

## How the list was made

The full account is in [METHODOLOGY.md](METHODOLOGY.md). In short:

1. **Starting point.** The public list of 21,953 blocks published by Ben Sigman, built on Sergio Demian Lerner's
   research and Jameson Lopp's curated block list. It ends at block 49,973.
2. **Corrections, each dated and explained.** Between December 4 and December 30, 2026 I removed 53 blocks and added
   562 (two of them blocks I had removed and put back). It began with events: two rewards on the list moved that
   month, and each spend showed the block was another miner's. [`inputs/changes.csv`](inputs/changes.csv) has every
   change.
3. **One reading for every block.** Every block from 1 to 54,316 is scored the same way from its header and coinbase
   alone: is its nonce in a lane the pattern was still using, does its extra nonce sit on the pattern's counter, does
   it belong to another miner's run, and what hash rate does its nonce imply. Spending is never an input.
4. **Spending is the check.** Among the 3,376 blocks that are not on all three lists but sit in an active lane, the
   lowest scores are 13% unspent, which is what other miners' blocks look like. The 89 highest are 89 of 89 unspent.

The list is not the output of a threshold. It is my judgment, block by block, and the score is published beside it so
you can see where the two differ. 58 blocks on the list score below one half and carry a `weak` flag.

## How it compares

Read against Conor Grogan's ledger at commit `ebdaaf8` and Wicked's file of December 30, 2026:

| List | Blocks | On both | Only on mine | Only on theirs |
|---|---|---|---|---|
| [Conor Grogan](https://github.com/jconorgrogan/satoshi-bitcoin-ledger), main list | 22,368 | 22,325 | 137 | 43 |
| [Wicked](https://wickedsmartbitcoin.com/patoshi_pattern), updated list | 22,488 | 22,433 | 29 | 55 |
| [Ben Sigman](https://github.com/bensig/patoshi-addresses) (my starting point) | 21,953 | 21,903 | 559 | 50 |

The first two lists both carry 22,298 of my blocks. Two blocks are on mine alone (28,799 and 49,415). Wicked's
count leaves out the genesis block, whose reward cannot be spent and which no list here counts.

`tools/compare_lists.py` prints this from their own files, so you can run it again when either list moves.

## Open questions

[`data/open_questions.csv`](data/open_questions.csv) lists every disagreement I know of, with each block's readings:

- **58 blocks on my list that score below one half** (`listed-weak`). 48 of them imply less than 1 MH/s, which is
  what a stock client looks like. 50 of them still fit the pattern's counter and only 6 have another miner's run
  within 100 blocks, so little argues against them; little in the header argues for them either.
- **88 blocks on another list and not on mine.** 38 have a nonce outside every lane or in a lane after it was retired.
  Of the other 50, 37 score below one half. The 13 worth a second look score between 0.5 and 0.9 on the cautious score,
  and all are on Conor Grogan's main list.
- **2 blocks on no list that score above one half** (174 and 53,363).

I have not decided these. If you can settle one, open an issue.

Two questions were settled while I was assembling this repository, and both blocks are on the list. Block 170, the
block that carries the first payment on the chain, is on Wicked's list only and scores 0.98; my first pass had read
only the blocks Conor Grogan lists and missed it. Block 14,450 was spent at block 56,173 in the same transaction as
nine rewards already on the list.

## Check it yourself

Everything runs on the Python standard library (3.9 or later).

```
python3 verify.py                                 # offline: about a minute
python3 verify.py --node http://127.0.0.1:8332    # also against your own Bitcoin Core node
```

Offline, it rebuilds every coinbase transaction id from its script, value and key, derives every address from its key,
replays the dated changes from the starting list to today's list, and runs the score again to the last digit. With a
node (it needs only `rest=1` in `bitcoin.conf`, no password and no transaction index) it re-reads all 55,001 blocks and
asks whether each reward is still unspent. If a reward on this list has moved since the recorded tip, it says so.

To rebuild the data from nothing but your node and the `inputs/` folder:

```
python3 tools/extract_chain.py chain  --node http://127.0.0.1:8332 --out data/chain_0_55000.csv.gz
python3 tools/extract_chain.py status --node http://127.0.0.1:8332 --chain data/chain_0_55000.csv.gz \
                                      --out data/coinbase_status.csv.gz --tip-out data/tip.json
python3 tools/score.py --chain data/chain_0_55000.csv.gz --lists inputs/calibration.csv \
                       --status data/coinbase_status.csv.gz --out data/scores_1_54316.csv.gz --report data/score_report.txt
python3 tools/build_data.py
```

## Credit

- **Sergio Demian Lerner** ([@SergioDemianLerner](https://github.com/SergioDemianLerner)) found the pattern in 2013 and described the
  miner behind it. He credits **Kim Nilsson** with identifying the nonce boundaries.
- **Jameson Lopp** ([@jlopp](https://github.com/jlopp)) curated the block list and **Ben Sigman** ([@bensig](https://github.com/bensig)) published it
  with public keys. That list is where this one started.
- **Conor Grogan** ([@jconorgrogan](https://github.com/jconorgrogan)) published an open, reproducible ledger in December 2026. His
  table of when each nonce lane was retired removed twelve blocks from my list and explains both of December's false
  alarms. His list is independent of mine and I use it as one of the three the score is calibrated on.
- **Wicked** ([@w-s-bitcoin](https://github.com/w-s-bitcoin)) publishes the Patoshi Pattern page and its data, used and referenced
  here with his permission.
- **mononaut** ([@mononaut](https://github.com/mononaut)) of mempool.space flagged block 30,250 publicly on the day its reward moved.

What I took from each, and under what terms: [THIRD_PARTY.md](THIRD_PARTY.md).

## License

Code: MIT ([LICENSE](LICENSE)). Data and documents: Creative Commons Attribution 4.0 ([LICENSE-DATA](LICENSE-DATA)).
If you use the list, cite this repository and the version in [`data/manifest.json`](data/manifest.json).

Maintained by [@intangiblecoins](https://github.com/intangiblecoins). Corrections are welcome as issues.
