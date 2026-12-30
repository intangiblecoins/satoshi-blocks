# Methodology

How the list in `data/satoshi_blocks.csv` was made, what each number means, and where it is weak. Every figure below
comes out of the tools in this repository and can be printed again: `data/score_report.txt` holds the calibration and
check tables, `data/manifest.json` the totals, and `python3 verify.py` re-derives the rest. All dates are UTC.

This is the method of version 1.1. What changed since 1.0, and why, is in section 10.

## 1. What is being identified

In 2013 Sergio Demian Lerner showed that one miner found most of the blocks of 2009, and that this miner's software
behaved differently from the client everyone else ran. He later named the miner "Patoshi". The pattern has three
visible parts, all in data any node holds:

- **Nonce lanes.** The header nonces fall in five narrow ranges and avoid the rest.
- **A private extra-nonce counter.** The extra nonce in the coinbase climbs along its own line, faster than and apart
  from the lines other miners' clients draw.
- **Speed.** The nonces are spread across the whole range, as if several ranges were searched at once.

The list is the set of blocks that carry this fingerprint. That is a statement about who mined a block. The belief
that the miner was Satoshi Nakamoto rests on other evidence: the miner was there from block 1, and its rewards include
block 9's, which Satoshi sent to Hal Finney in the first payment on the chain. Nothing in this repository proves who
holds a key.

## 2. The data

`tools/extract_chain.py` reads blocks 0 to 55,000 from a Bitcoin Core node over REST and writes one row per block:
hash, time, nonce, transaction count, coinbase transaction id, coinbase input script, extra nonce, and the first
output's type, public key, address and value. Every one of those 55,001 coinbases is a single pay-to-public-key output
with an uncompressed key.

- The **extra nonce** is the second push of the coinbase input script (the first is the difficulty bits), one or two
  bytes read little-endian.
- The **start height** of a block is its height minus its extra nonce.
- The **implied hash rate** is the nonce divided by the seconds since the parent block's timestamp.
- **Spent or unspent** is asked of the node's UTXO set for each coinbase's output 0, at one tip, recorded in
  `data/tip.json`.

I checked the extraction against two other copies of the same data. All 55,001 blocks agree with Conor Grogan's
verified block database on time, nonce, transaction count, extra nonce, coinbase id and address, and with my own index
on time, nonce and transaction count. `verify.py` rebuilds each coinbase transaction id from its script, value and key,
and with `--node` compares the table with your node block for block.

## 3. The readings

### Lanes

Read the nonce's four bytes in header order (the header stores it little-endian) and divide by 2,500 x 65,536. The
pattern's blocks give 0, 2, 3, 4 or 5; it never used 1, and everything from 6 up is outside. In the usual shorthand:
the nonce's lowest byte is 0 to 9 or 19 to 58.

The lanes were not all used to the end. Conor Grogan's ledger documents when each was retired, and I use his table:

| Lane | Last block in use |
|---|---|
| S5 | 18,015 |
| S4 | 21,308 |
| S3 | 25,735 |
| S2 | 54,316 |
| S0 | 54,316 |

A block in a lane after its retirement is not a pattern block. The chain bears this out: of the unlisted blocks in a
retired lane that the counter can be read for, 54 of 2,678 fit it (2.0%), the same as blocks outside every lane (474 of
23,961, 2.0%). Both false alarms of December 2026 (section 7) were blocks in a retired lane.

Of blocks 1 to 54,316, 25,657 have a nonce in an active lane, 2,925 in a retired lane and 25,734 outside every lane.
Only the first group can be pattern blocks, and only they are scored.

### The counter

In the early client the extra nonce is a counter that keeps climbing while the program runs and begins again near zero
when it restarts. The pattern's counter climbs at its own pace, so between two pattern blocks a third must carry an
extra nonce between theirs. I read each block against its nearest neighbors on the counter line:

- **between**: the extra nonce must lie between the nearest line block before and the nearest after;
- **edge**: when those two are out of order, the counter restarted between them, and the block may sit past either
  edge.

How much a fit is worth depends on how wide the interval is, so the chance rate is measured locally: the share of the
400 nearest other-miner blocks on each side whose extra nonce the same interval would have accepted.

The counter is **not read** in two cases, and then it counts neither for nor against a block:

- **far**: no line block within 150 heights on one side.
- **cluster**: blocks 26,794 to 26,818. The pattern's counter starts again at least four times in that stretch: it
  reads 243 at block 26,793, then 19 at 26,796, 12 at 26,798, 14 at 26,815 and 6 at 26,819. The two line blocks that
  bracket the stretch say nothing about a block inside it. Block 26,819, the first after the last restart, is read as
  usual. A block inside the stretch is never used as a line block for others.

Below block 2,000 two pattern counters ran side by side, so there the three nearest line blocks on each side are used
and any pair may bracket the block. The reading is weaker there than anywhere else (section 9).

### Runs

Most other miners' counters climbed by one for every block on the chain, so all the blocks of one run of their client
share a start height. A **run-mate** is a block on no list with the same start height as the block being read. A
pattern block has a run-mate within 25 blocks 0.0% to 0.2% of the time; another miner's block, 37% to 91% of the time.

A run-mate only counts if one machine could have mined both. One process has one start height and one hash rate. If
the run's blocks never imply more than a third of the rate this block implies (with a floor of 1 MH/s), the match is
two counters crossing, not one miner. Block 25,673 implies 11.8 MH/s and shares a start height with a run whose blocks
imply 0.2 MH/s: that is a crossing.

**The reading is binned together with the size of the extra nonce**: 20 or less, 21 to 100, over 100. Nine bins in
all (three for the nearest run-mate: within 25, within 100, none; times three sizes). A small extra nonce is what any
client shows just after it starts, and far more of other miners' blocks than of the pattern's are in that state. So a
block with no run-mate at all still gets a ratio that depends on its extra nonce:

| No run-mate, extra nonce | Period 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| 20 or less | x0.38 | x0.51 | x0.84 | x0.34 | x0.07 |
| 21 to 100 | x1.61 | x1.31 | x4.22 | x1.32 | x0.10 |
| over 100 | x6.79 | x16.78 | x51.40 | x16.16 | x2.71 |

This marks down every pattern block found just after the pattern's own restarts, by as much as fourteen times in the
last period. It is a real cost of the score and the reason the speed rule of section 6 exists beside it.

### Implied hash rate

A client that starts every block at nonce 0 reaches nonce N after N hashes, so N over the seconds since the parent
block is roughly the hash rate it needed. Pattern nonces are spread over the whole range, so most pattern blocks imply
a rate no single 2009 machine had. 18% to 57% of agreed pattern blocks imply 4 MH/s or more; 0.0% to 0.6% of other
miners' blocks do. Below 1 MH/s the shares are 12% to 31% against 89% to 99.6%.

The rate is close to looking at the nonce's high byte, but dividing by the interval removes the slow miner who reaches
a high nonce because the block took an hour. A block whose timestamp is not after its parent's has no rate and gets
its own bin. Block 1 came five days after the genesis block, which is not a mining interval, and is given a nominal
ten minutes.

The score's rate bins do not look at how long the interval was. That matters at the short end: a block found a few
seconds after its parent implies a high rate whoever mined it (section 6).

### Transactions

Whether the block carries any transaction beside its coinbase. It barely separates the two populations and has almost
no weight.

## 4. The score

Each reading is calibrated on two populations it did not help to choose:

- **agreed**: the 22,281 blocks that three lists carried on December 30, 2026: mine as it stood before I used this
  score, Conor Grogan's main list, and Wicked's updated list. Each agreed block is read leave-one-out: it is never one
  of the neighbors it is judged against.
- **other**: the 25,703 blocks on no list whose nonce is outside every lane. These are other miners' by construction.

Time is cut into five periods (blocks 1 to 1,999; to 18,015; to 25,735; to 40,000; to 54,316), because the miner and
its competition both changed. In each period every reading becomes a likelihood ratio: its share among agreed blocks
over its share among other blocks, with half a count added to each bin. For the counter, the "other" side is the
block's own local chance rate.

| Reading (agreed / other) | Period 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Counter fits | 99.1% / 4.2% | 100.0% / 0.6% | 99.9% / 2.1% | 99.8% / 1.6% | 99.9% / 2.4% |
| Run-mate within 25 | 0.2% / 63.8% | 0.1% / 76.1% | 0.2% / 91.2% | 0.1% / 81.0% | 0.0% / 37.1% |
| Implied rate 4 MH/s or more | 39.5% / 0.0% | 28.1% / 0.4% | 18.4% / 0.6% | 41.6% / 0.0% | 56.8% / 0.1% |
| Implied rate below 1 MH/s | 15.3% / 99.6% | 20.6% / 93.9% | 31.0% / 88.7% | 21.2% / 99.1% | 11.5% / 98.2% |
| Carries transactions | 1.2% / 1.2% | 0.5% / 0.3% | 0.4% / 0.4% | 1.2% / 0.9% | 6.7% / 6.6% |

The ratios multiply onto a **prior** that comes from the lanes themselves. Other miners' nonces land in a lane by
chance at a known rate (each lane is 2,500 of 65,536 values), so the number of other-miner blocks outside every lane
tells how many to expect inside the active ones. Whatever the active lanes hold beyond that, among blocks not already
agreed, should be pattern blocks. That share is the prior.

**The prior is never taken below 1% or above 95%.** The floor matters, and not only at the margin:

| Period | Prior as computed | Prior used | Cautious prior as computed | Cautious prior used |
|---|---|---|---|---|
| 1 | 0.529 | 0.529 | 0.408 | 0.408 |
| 2 | 0.010 | 0.010 | -0.061 | 0.010 |
| 3 | 0.101 | 0.101 | 0.014 | 0.014 |
| 4 | 0.061 | 0.061 | -0.003 | 0.010 |
| 5 | 0.083 | 0.083 | 0.023 | 0.023 |

In periods 2 and 4 the cautious prior computes below zero: at two standard deviations, the lanes there hold no more
blocks than other miners alone would put in them. The 1% is then a floor I chose, not a measurement. Without it no
block in those periods could pass the cautious score at all. Six of the blocks I added on the score on December 30
are in those two periods (2,140, 26,837, 26,875, 29,342, 30,129 and 34,795), so their place on the list rests on that
choice as well as on their readings.

The counter is read in **two passes**. The first reads each block against the agreed blocks only. The 83 not-agreed
blocks that the first pass scores 0.9 or more (cautious) then join the counter line, and everything is read again.

Two numbers are published for every scored block:

- `score`: the product as described.
- `score_cautious`: every reading that favors the pattern is taken with the other miners' share at its upper bound
  (three more than counted, the rule of three for a count of zero), the transactions reading is dropped, and the prior
  is lowered by two standard deviations of the expected other-miner count. A reading against the pattern is taken at
  face value.

**What the score is for.** It was built to judge blocks that the lists disagree about. An agreed block gets a score
too, computed as if it were a candidate, with the same low prior. 363 of the 22,281 agreed blocks score below one half
that way. That does not make them doubtful: three lists built in different ways carry them, and the score is saying
only that their headers alone would not have picked them out. They are not flagged. The 63 blocks on my list that are
*not* agreed and score below one half carry `weak = 1`.

## 5. The check

Spending is never an input to the score. It is the test of it. Other miners spent most of what they mined; the
pattern's rewards have almost all stayed put. If the score works, it should sort the disputed blocks by spend status
without having seen it.

Of the 3,376 blocks in an active lane that are not agreed, by cautious score:

| Cautious score | Blocks | Unspent |
|---|---|---|
| below 0.01 | 3,167 | 418 (13.2%) |
| 0.01 to 0.1 | 41 | 29 (70.7%) |
| 0.1 to 0.5 | 40 | 32 (80.0%) |
| 0.5 to 0.9 | 38 | 37 (97.4%) |
| 0.9 to 0.99 | 36 | 36 (100%) |
| 0.99 and above | 54 | 54 (100%) |

Other miners' blocks outside every lane are 8% to 27% unspent, depending on the period. The bottom band looks like
them. The top two bands are 90 of 90 unspent. This could have failed and did not.

The one spent block between 0.5 and 0.9 is block 14,450, which went out at block 56,173 in the same transaction as
nine rewards on the list. A spend like that argues for the block, not against it, and I added it for that reason.

## 6. Two rules beside the score

The score has two blind spots, both described above: it marks down blocks found just after a restart, and its rate
bins ignore how short an interval was. Two plain rules cover them. `verify.py` checks both for every block.

### The speed rule

**A block whose nonce is in an active lane, and that implies 1.8 MH/s or more over at least a minute since its
parent, is on the list.** The rule is Eli Nagar's ([issue #1](https://github.com/intangiblecoins/satoshi-blocks/issues/1)).

- Among the agreed blocks, 13,222 of 22,281 pass it (59%).
- Among the 25,703 blocks that cannot be the pattern's, 5 pass it.
- When he proposed it, 19 blocks in an active lane passed it without being on the list. All 19 were unspent, and no
  spent block passed. From the other miners' rate, fewer than one of the 19 should be theirs. 18 of the 19 were on
  Conor Grogan's main list; block 26,796 was on no list.
- The minute is what makes it work. The same speed over less than a minute picks out 24 blocks that are not on the
  list, and 22 of them were spent: a block found seconds after its parent looks fast whoever mined it.
- It does not hang on the exact figure. From 1.5 MH/s up nothing spent passes; between 1.5 and 1.8 three more blocks
  pass (164, 2,172 and 17,782), all unspent. They are open questions, not on the list.

Both numbers were chosen after looking at the data, by him and then by me. That is why the rule sits beside the score
and is named as a rule: 13,303 blocks on the list pass it, and for 19 of them it is the reason they are there
(`basis = speed-2026-12-30`).

### The run rule

**A block on the list that sits on another miner's run stays only if that run's other blocks were spent and it never
was.** "Sits on a run" means it shares its start height with three or more unlisted blocks within 100 at a matching
rate, or with two or more of which the nearest is within 25.

Two things can put a pattern block on another miner's start height. One is chance: the pattern's counter and a stock
client's counter cross. Among 22,281 agreed blocks, 28 have three or more run-mates (0.13%), against 12,566 of 25,703
other-miner blocks (49%). The other is error: the block is that miner's, and an older list took it for the pattern's
because it was unspent.

Spending tells the two apart, and here I use it as an input. A miner who spent every other block of a run and left
exactly one is not the likely owner of that one. A miner whose whole run is unspent may simply never have moved
anything.

- 34 blocks on the list sit on a run (`on_run = 1`). For 32 of them every other block of the run within 100 heights
  was spent; for two (6,347 and 15,823) all but one were. All 34 stay, flagged.
- Block 3,725 sat on a run whose other three blocks are unspent like it. It left the list.
- Six blocks left the list on December 30 for sitting on runs. Four of them (1,921, 13,812, 25,053 and 29,566) have
  the first profile: 3, 5, 10 and 7 other blocks, all spent. They are back. The other two (25,816 and 29,353) sit on
  runs whose other blocks are all unspent, and stay off.

These 34 are the blocks most likely to produce a false alarm. Block 30,250, one of December's two, was exactly this
kind of block, on a run whose other rewards were then still unspent. Block 30,256 is on the list and on the
neighboring run; all 14 of that run's other blocks within 100 have been spent.

## 7. How the list was built

The list is not the score cut at a threshold. It started from a published list and was corrected in dated steps, each
of which I decided by hand. `inputs/changes.csv` holds all 639 changes; `verify.py` replays them from the starting list
to today's.

| Date | Change | Blocks after | Rule |
|---|---|---|---|
| start | Ben Sigman's public list, blocks 3 to 49,973 | 21,953 | |
| 2026-12-04 | 4 removed | 21,949 | Each reward was spent, years ago, in one transaction with other miners' rewards from its own run |
| 2026-12-05 | 3 removed | 21,946 | Block 30,178's reward moved; it and two neighbors sit exactly on stock-client runs and off the counter |
| 2026-12-07 | 527 added, 27 removed | 22,446 | A full audit against the counter and the run test, extending the list to block 54,316 |
| 2026-12-07 | 1 removed | 22,445 | Block 30,250's reward moved; it sits where the counter crosses another miner's run |
| 2026-12-30 | 12 removed, 8 added | 22,441 | Lane retirement (the 12); inside the counter with no run-mate (the 8) |
| 2026-12-30 | 25 added, 6 removed | 22,460 | The score: 25 at 0.9 or more (cautious); 6 on stock runs at a matching rate |
| 2026-12-30 | 2 added | 22,462 | Block 170 on the score (0.98); block 14,450 on its spend with nine listed rewards |
| 2026-12-30 | 1 removed, 4 put back | 22,465 | The run rule, both ways (section 6) |
| 2026-12-30 | 19 added | 22,484 | The speed rule (section 6) |

Things to know about those steps:

- **The starting list is not mine.** It is Ben Sigman's file, block for block: I compared the two key by key.
- **Several steps used spending as an input.** The 527 blocks added on December 7 had to be unspent, among other
  tests, and 8 of the 27 removed that day had been spent. The removals of December 4 and the two forced by moving
  rewards rest on spends, and so do the addition of block 14,450 and the run rule. Every block on the list has also
  been read by the score, which does not use spending; its `score` column is that reading.
- **The December 7 candidates came from a longer list in my own address-label data.** I did not search every block
  that day. The score of December 30 does read every block, which is how block 170 turned up: on Wicked's list only,
  cautious score 0.98, one run-mate within 100 blocks at a much lower rate. My first pass that day had read only the
  blocks Conor Grogan lists, so it missed it.
- **Twelve blocks left on December 30 because of Conor Grogan's lane table.** Of the 52 blocks added that day by the
  comparison, the score, the co-spend and the speed rule, 50 are on his main list (blocks 170 and 26,796 are not).
- **Both false alarms were retired-lane blocks.** Blocks 30,178 and 30,250 were on the starting list, in lanes S5 and
  S4, long after those lanes stopped. Their rewards moved in December 2026 in another miner's sweep. A list that had
  applied the retirement table would have carried neither.
- **I applied the run test unevenly on December 30 and Eli Nagar caught it.** I removed six blocks on runs and left
  thirty-one others with the same reading, because the six were the only ones the other two lists did not all carry.
  Section 6 is the rule I should have applied to all of them.

## 8. Where the list and the score disagree

`data/open_questions.csv` has every case, with its readings.

- **34 on the list that sit on another miner's run** (`listed-on-a-run`), kept by the run rule. 30 of them are agreed
  by all three lists; the other four are the ones put back. Most score close to zero.
- **59 more on the list scoring below one half** (`listed-weak`). Of all 63 weak blocks, 52 imply less than 1 MH/s and
  54 fit the counter. Nine do not fit it: eight are in January 2009 (26, 27, 28, 29, 178, 188, 189 and 190), where the
  counter test is at its weakest, and one is block 28,799. Nine pass the speed rule and are weak only because of the
  counter or a small extra nonce. A spend would settle any of them.
- **67 on another list and not on mine.** 38 are outside every lane or in a retired lane and cannot be pattern blocks
  by the rule in section 3. Of the 29 in an active lane, 26 score below one half (21 of them below 0.01) and 15 are
  spent. The other three score between 0.5 and 0.9: 26,341 (found seven seconds after its parent), 26,663 and 26,668.
- **4 on no list.** 174 (0.59) and 53,363 (0.60, found nine seconds after its parent) score above one half. 164 and
  17,782 imply 1.56 and 1.66 MH/s over more than a minute, just under the speed rule.

## 9. Limits

- **Timestamps are the miner's to set.** The implied rate depends on two of them. It is good evidence in bulk and weak
  for any single block, weakest for a block found seconds after its parent.
- **The thresholds were chosen after the fact.** The period boundaries, the 4 MH/s and 1 MH/s cuts, the 150-block and
  100-block windows, the 0.9 line, the 1% floor, and the speed rule's 1.8 MH/s and one minute were all set in
  December 2026 with the data in view.
- **The score punishes a fresh counter.** The extra-nonce bins of the run reading mark down any block found just
  after a restart (section 3), and in two periods the cautious prior is a floor (section 4). The speed rule is a patch
  over the first, not a repair. A better score would read the rate over the interval and drop the size bins.
- **The three lists are not independent.** Mine and Wicked's both descend from the same public list; Conor Grogan's is
  built from mining data alone. "Agreed" means none of the three disputes a block, which is weaker than three
  independent confirmations.
- **A wrongly listed block cannot be a run-mate.** Run-mates are drawn from blocks on no list. If a list carries
  several blocks of one stock-client run, they do not count against each other.
- **The run rule leans on other people's spending.** It is right as long as a miner who spent a whole run would also
  have spent the one block I keep. One lost key or one forgotten wallet breaks it for that block.
- **January 2009 is unstable.** With two pattern counters overlapping, scores there move when the inputs move. Dropping
  Wicked's list from the calibration (`tools/score.py --drop-wicked`) changes the band of 8 of 3,366 blocks, and block
  175, which I added at 0.98, falls to 0.59. Skipping the second pass (`--one-pass`) changes 8 of 3,376, and six blocks
  below 2,000 leave the top band. Above block 2,000 neither change moves a block across 0.9.
- **Spending decides, eventually.** Every false alarm so far was settled by a spend, not by the header data. This list
  will be wrong about some block until that block's reward moves.

## 10. What changed in version 1.1

Eli Nagar checked version 1.0 against his own node and opened
[issue #1](https://github.com/intangiblecoins/satoshi-blocks/issues/1) with four points. All four were right.

1. **Nineteen blocks the list lacked.** They are on it now, by the speed rule.
2. **A test scored where I had said it does not apply.** Version 1.0 said nothing is concluded from the counter inside
   the restart cluster, and then scored blocks 26,815 and 26,817 as counter misses. The counter is now not read from
   block 26,794 to block 26,818. The cluster also starts two blocks earlier than I had written.
3. **A rule applied to some blocks and not others.** Section 6, the run rule: one block left, four came back, 34 are
   flagged.
4. **Two parts of the score the documents left out.** The extra-nonce bins of the run reading (section 3) and the 1%
   floor under the prior (section 4). Neither was changed; both are now written down with what they cost.

Scores changed for seven blocks, all inside the cluster. The `weak` flag is now computed from the score (it was an
input), and the list has two new columns, `fast` and `on_run`.

## 11. Doing it again

`README.md` has the four commands that rebuild `data/` from a node and `inputs/`. The files in `inputs/` that a node
cannot give you are judgments and snapshots:

- `inputs/list.csv`: which blocks are on the list. This is the thing being published.
- `inputs/calibration.csv`: the three lists as read on December 30, 2026. `tools/compare_lists.py` rebuilds the
  `grogan` and `wicked` columns from their own files; the `mine` column is my list before the comparison.
- `inputs/changes.csv`: the dated history.

`inputs/spends.csv` (the transaction that spent each of the 19 spent rewards) can be checked against a node with
`verify.py --node`. `inputs/notes.csv` is where a hand-written chain fact can be attached to an open question; it is
empty in this version.
