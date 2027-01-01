# Satoshi blocks

A list of the 22,486 early Bitcoin blocks I attribute to the Patoshi pattern, with the public key and address of every
reward, how each block got onto the list, and the tools to check all of it against your own node.

"Patoshi" is the name Sergio Demian Lerner gave to one early miner whose blocks share a fingerprint in their nonces and
extra nonces. That miner is widely believed to be Satoshi Nakamoto. The pattern says which blocks one miner found. It
does not say who holds the keys, and nothing here proves ownership.

| | |
|---|---|
| Blocks on the list | 22,486, heights 1 to 54,316 (January 9, 2009 to May 3, 2010) |
| Mined | 1,124,302.49 BTC |
| Unspent | 22,467 rewards, 1,123,352.49 BTC, at block 982,359 (December 30, 2026) |
| Spent | 19 rewards, 950 BTC, all in 2009 and 2010 |
| Also on two other public lists | 22,304 blocks |

All dates in this repository are UTC. This is version 1.3; [CHANGELOG.md](CHANGELOG.md) says what changed. It adds the
time of each spend and a tool that draws the list as a web page. The list and the scores are those of version 1.2.

## Download

| File | What it is |
|---|---|
| [`data/satoshi_blocks.csv`](data/satoshi_blocks.csv) | The list. One row per block: height, time, block hash, reward outpoint, value, public key, address, nonce, extra nonce, lane, whether the three lists agreed on it, its score if they did not, how it got on the list, flags, spent or unspent. |
| [`data/satoshi_pubkeys.txt`](data/satoshi_pubkeys.txt) | The 22,486 public keys, one per line, in height order. |
| [`data/satoshi_addresses.txt`](data/satoshi_addresses.txt) | The address form of each key, one per line, same order. |
| [`data/open_questions.csv`](data/open_questions.csv) | 120 blocks picked out for a second look: blocks on my list that sit on a run or score low, every block another list carries and mine does not, and a few on no list that read like the pattern. |
| [`data/scores_1_54316.csv.gz`](data/scores_1_54316.csv.gz) | Every block from 1 to 54,316 with every reading, on the list or not, and the score of each of the 3,376 blocks in dispute. [`data/score_report.txt`](data/score_report.txt) and the four `data/check_*.txt` files have the tables and checks behind it and behind the list. |
| [`data/chain_0_55000.csv.gz`](data/chain_0_55000.csv.gz) | The chain data everything is computed from, read from Bitcoin Core. |
| [`inputs/changes.csv`](inputs/changes.csv) | Every block added to or removed from the list, with the date and the reason. |

Column by column: [DATA.md](DATA.md).

**About the addresses.** These rewards are pay-to-public-key outputs. The coins sit under the key itself. The address
is the usual way to name that key, and it is what explorers show, but it is a different script: coins later sent *to*
one of these addresses are not the block reward, and they are not counted here. Use the outpoint (`coinbase_txid`,
`vout`) when you want the reward itself.

## See it as a page

```
python3 tools/dashboard.py        # writes dashboard.html here: open it in a browser
```

One file, drawn from the data in this repository: the list and what it holds, when the blocks were mined, the three
readings as charts, how the list was made and how it compares with the other two, the score of the blocks in dispute,
a lookup of any block from 1 to 54,316, the open questions, and every spend of a reward on the list. It needs only
Python, and the page asks the network for nothing. Before it draws, it counts every total again and compares it with
`data/manifest.json`; if one differs it writes nothing and points you to `verify.py`.

## How the list was made

The full account is in [METHODOLOGY.md](METHODOLOGY.md). In short:

1. **Starting point.** The public list of 21,953 blocks published by Ben Sigman, built on Sergio Demian Lerner's
   research and Jameson Lopp's curated block list. It ends at block 49,973.
2. **Corrections, each dated and explained.** Between December 4 and December 31, 2026 I removed 54 blocks and added
   587 (six of them blocks I had removed and put back). It began with events: two rewards on the list moved that
   month, and each spend showed the block was another miner's. [`inputs/changes.csv`](inputs/changes.csv) has every
   change.
3. **One reading for every block.** Every block from 1 to 54,316 is read the same way from its header and coinbase:
   is its nonce in a lane the pattern was still using, does its extra nonce sit on the pattern's counter, does it
   share a start height with other miners' blocks, and what hash rate does its nonce imply, over how long.
4. **A score for the blocks in dispute.** Of the blocks in those lanes, 22,281 were on all three lists when the
   score was calibrated (mine as it stood that morning) and 3,376 were not. Each of the 3,376 is either a pattern
   block the lists did not all carry or another miner's block whose nonce landed in a lane by chance. The score is
   fitted to a count: the blocks outside the lanes say how many other miners' blocks should sit inside them at each
   level of the readings, and whatever the lanes hold beyond that are pattern blocks. 218 of the 3,376 score one half
   or more, and 192 of those are on my list.
5. **Spending is the check.** The score never reads spend status, and neither does the rule that picked the score's
   form. From the unspent rates of agreed and other blocks I estimate the share of pattern blocks in each band of the
   score, and the mean score is within two standard deviations of that estimate in all six bands. Of the 218 blocks
   at one half or more, 15 are spent, where their scores predict about 12. (I had seen spending results before I
   settled on that rule, and spending helped build two of the three lists, mine included; the methodology says where
   each matters.)
6. **Two plain rules beside the score.** A block in an active lane that implies 1.8 MH/s or more over at least a
   minute is on the list: 59% of the pattern's agreed blocks look like that, while 5 of the 28,659 blocks outside
   those lanes reach that speed over a minute. And a block on the list that sits on another miner's run stays only
   if at least one of that run's other blocks within 100 heights was spent. For 32 of the 33 such blocks all of them
   were, and all 33 rewards are themselves unspent. Two of the 33, blocks 26,824 and 30,183, came onto the list on
   December 31 by a stricter form of that test (three or more such blocks, every one spent, and an extra nonce that
   fits the counter), after Dale Powell pointed out in issue #2 that the rule had never been turned on blocks that
   were not already on it.

The list is not the output of a threshold. It is my judgment, block by block, and the score is published beside it so
you can see where the two differ. A score is the share of pattern blocks among disputed blocks that read alike. It is
not a verdict on one block; it does not know whether a reward has moved; and it depends on which blocks are in
dispute, so each score comes with the lowest value it takes, itself included, under the other choices of lists that
still score the block. A score between about 0.2 and 0.9 is the method saying it does not know.

14 blocks on the list are in dispute and score below one half; they carry a `weak` flag. 26 blocks that are not on
the list score one half or more: 14 of them are spent, and for a block that is not on the list the score runs high.
Eight of the 12 unspent ones stay at one half or more under every choice of lists that leaves them in dispute and do
not hang on a single neighbor, but so do four of the 14 spent ones, so that is not proof. I have not added them: they are open questions, and the
methodology (section 8) says what stands against each.

## How it compares

Read against Conor Grogan's ledger at commit `ebdaaf8` and Wicked's file of December 30, 2026:

| List | Blocks | On both | Only on mine | Only on theirs |
|---|---|---|---|---|
| [Conor Grogan](https://github.com/jconorgrogan/satoshi-bitcoin-ledger), main list | 22,368 | 22,344 | 142 | 24 |
| [Wicked](https://wickedsmartbitcoin.com/patoshi_pattern), updated list | 22,488 | 22,443 | 43 | 45 |
| [Ben Sigman](https://github.com/bensig/patoshi-addresses) (my starting point) | 21,953 | 21,906 | 580 | 47 |

The first two lists both carry 22,304 of my blocks, 98.9% of every block any of the three of us names. Three blocks
are on mine and on neither of theirs (26,796, 28,799 and 49,415), and block 26,796 is on no other list at all. Wicked's
count leaves out the genesis block, whose reward cannot be spent and which no list here counts.

The largest single difference with Conor Grogan's ledger is one week: 47 blocks from January 23 to 26, 2009 that his
ledger sets aside as collisions and mine keeps. At those heights (1,403 to 1,921) the 409 blocks on his own main list
climb on exactly two extra-nonce lines, with none left over, and the 47 sit on those same two lines: of the 456 blocks
together, two rising lines hold 455. Of 47 blocks drawn at random from those on no list at the same heights, the two
lines hold 2 at most. I read that as two counters running side by side, and the 47 as blocks on them. (Version 1.1.0
said here that 44 of the 47 climb on a line "of their own". They do climb, but the line is not their own.)

`tools/compare_lists.py` prints the overlaps with Conor Grogan's and Wicked's lists from their own files, which you
supply, and says whether those files still match the snapshot in `inputs/calibration.csv`, so you can run it again
when either list moves. It does not read Ben Sigman's file: that row is my starting list.

## Open questions

[`data/open_questions.csv`](data/open_questions.csv) has the readings of 120 blocks worth a second look. It is not
every difference between the lists: a block on my list that another list lacks is there only if it sits on a run or
scores below one half.

- **33 blocks on my list that sit on another miner's run** (`listed-on-a-run`). They are on the list because of what
  happened to the rest of each run: for 32 of them every other block of that run within 100 heights was spent and
  this one never was, which is what two counters crossing looks like. For the last, block 6,347, four of five were.
  All 33 rewards are unspent. A spend would settle any of them, and these are the blocks most likely to raise a
  false alarm.
- **10 more blocks on my list that score below one half** (`listed-weak`). All 14 weak blocks imply less than 1 MH/s,
  which is what a stock client looks like, and all but one fit the pattern's counter. Little argues against them;
  little in the header argues for them either.
- **65 blocks on another list and not on mine.** 38 have a nonce outside every lane or in a lane after it was retired.
  One is a block all three lists once carried that I removed under the run rule. Of the other 26, 10 score below one
  half. Sixteen score one half or more: seven unspent (196, 2,172, 26,341, 26,660, 26,663, 26,668 and 27,474) and
  nine spent. Two of these 26 came close to being added on December 31 (METHODOLOGY.md section 6). Block 27,474,
  which scores 0.56, has two spent blocks on its start height where the test asks for three. Block 26,866, the third
  block of issue #2, passes the test with a counter fit at an edge where most other blocks would fit too.
- **12 blocks on no list.** Ten score one half or more: 164, 169, 174, 2,923 and 53,363 are unspent, the other five
  are spent. Block 17,782 implies 1.66 MH/s over a minute, just under the speed rule, and scores next to nothing. And
  block 47,843, whose nonce is outside every lane, reads like a pattern block in every other way; so does 47,887,
  which Wicked lists.

I have not decided these. If you can settle one, open an issue.

## Check it yourself

Everything runs on the Python standard library (3.9 or later).

```
python3 verify.py                                 # offline: about a minute
python3 verify.py --node http://127.0.0.1:8332    # also against your own Bitcoin Core node
```

Offline, it rebuilds every coinbase transaction id from its script, value and key, derives every address from its key,
rebuilds the header hash of every block with one transaction, works the starting list out from today's list and the
dated changes and replays them, runs the score again to the last character, re-derives every score a second way from
its own row's three ratios and the eight fitted numbers, and checks the speed rule for every block and the run rule
for every block on the list. It prints `data/check_list.txt` again and compares it; the other three
`data/check_*.txt` files are checked by checksum only, and their tools print them again. With a node (it needs `rest=1` in `bitcoin.conf` and the early blocks on disk, so not a pruned node; no
password and no transaction index) it re-reads all 55,001 blocks, checks that the recorded tip is on your chain, and
asks whether each of the 55,001 rewards is still unspent. A reward that has moved since the recorded tip is reported
as news, not as a failure.

To build the data afresh from your node and the `inputs/` folder, run the commands below. They overwrite the files in
`data/`, and the two node steps record your node's tip and the time of reading, so the result is a new snapshot, not
a copy of this one. If a reward on the list has moved since, the last step stops until `inputs/spends.csv` records
the spend. Run without the two node steps, the other six give back the published files byte for byte.

```
python3 tools/extract_chain.py chain  --node http://127.0.0.1:8332 --out data/chain_0_55000.csv.gz
python3 tools/extract_chain.py status --node http://127.0.0.1:8332 --chain data/chain_0_55000.csv.gz \
                                      --out data/coinbase_status.csv.gz --tip-out data/tip.json
python3 tools/score.py --chain data/chain_0_55000.csv.gz --lists inputs/calibration.csv \
                       --status data/coinbase_status.csv.gz --out data/scores_1_54316.csv.gz \
                       --fit data/score_fit.json --report data/score_report.txt
python3 tools/check_forms.py            # each of these three takes about a minute on eight cores
python3 tools/check_known_answer.py
python3 tools/check_sensitivity.py
python3 tools/check_list.py             # a few seconds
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
- **Eli Nagar** ([@elinagar](https://github.com/elinagar)) checked version 1.0 against his own node the day it came out and
  [found four things](https://github.com/intangiblecoins/satoshi-blocks/issues/1): 19 blocks the list lacked, a test
  scored where I had said it does not apply, a rule I had applied to some blocks and not to others, and two parts of
  the score the documents left out. The speed rule is his. Version 1.1 is the result, and the rewritten score of
  version 1.2 is the repair those last two points called for.
- **Dale Powell** ([@Tataku](https://github.com/Tataku)) of EXHUME checked version 1.1 against his own copy of the
  chain and [sent four things back](https://github.com/intangiblecoins/satoshi-blocks/issues/2): a test of the two
  counters of January 2009 on a whole stretch of blocks, a measured error rate for the run rule, a count by
  elimination of how many blocks may still be missing, and the point that the run rule had never been turned on
  blocks off the list. `tools/check_list.py` prints the first three, and blocks 26,824 and 30,183 are on the list
  because of the fourth.

What I took from each, and under what terms: [THIRD_PARTY.md](THIRD_PARTY.md).

## License

Code: MIT ([LICENSE](LICENSE)). Data and documents: Creative Commons Attribution 4.0 ([LICENSE-DATA](LICENSE-DATA)).
If you use the list, cite this repository and the version in [`data/manifest.json`](data/manifest.json).

Maintained by [@intangiblecoins](https://github.com/intangiblecoins). Corrections are welcome as issues.
