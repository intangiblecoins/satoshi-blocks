# Methodology

How the list in `data/satoshi_blocks.csv` was made, what each number means, and where it is weak. Every figure below
comes out of the tools in this repository and can be printed again: `data/score_report.txt` holds the calibration and
check tables, `data/manifest.json` the totals, and `python3 verify.py` re-derives the rest. All dates are UTC.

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
23,961, 2.0%). Both false alarms of December 2026 (section 6) were blocks in a retired lane.

Of blocks 1 to 54,316, 25,657 have a nonce in an active lane, 2,925 in a retired lane and 25,734 outside every lane.
Only the first group can be pattern blocks, and only they are scored.

### The counter

In the early client the extra nonce is a counter that keeps climbing while the program runs and begins again near zero
when it restarts. The pattern's counter climbs at its own pace, so between two pattern blocks a third must carry an
extra nonce between theirs. I read each block against its nearest neighbors on the counter line:

- **between**: the extra nonce must lie between the nearest line block before and the nearest after;
- **edge**: when those two are out of order, the counter restarted between them, and the block may sit past either
  edge;
- **far**: no line block within 150 heights on one side, and the counter says nothing.

How much a fit is worth depends on how wide the interval is, so the chance rate is measured locally: the share of the
400 nearest other-miner blocks on each side whose extra nonce the same interval would have accepted.

Below block 2,000 two pattern counters ran side by side, so there the three nearest line blocks on each side are used
and any pair may bracket the block.

### Runs

Most other miners' counters climbed by one for every block on the chain, so all the blocks of one run of their client
share a start height. A **run-mate** is a block on no list with the same start height as the block being read. A
pattern block has a run-mate within 25 blocks 0.0% to 0.2% of the time; another miner's block, 37% to 91% of the time.

A run-mate only counts if one machine could have mined both. One process has one start height and one hash rate. If
the run's blocks never imply more than a third of the rate this block implies (with a floor of 1 MH/s), the match is
two counters crossing, not one miner. Block 25,673 implies 11.8 MH/s and shares a start height with a run whose blocks
imply 0.2 MH/s: that is a crossing.

### Implied hash rate

A client that starts every block at nonce 0 reaches nonce N after N hashes, so N over the seconds since the parent
block is roughly the hash rate it needed. Pattern nonces are spread over the whole range, so most pattern blocks imply
a rate no single 2009 machine had. 18% to 57% of agreed pattern blocks imply 4 MH/s or more; 0.0% to 0.6% of other
miners' blocks do. Below 1 MH/s the shares are 12% to 31% against 89% to 99.6%.

The rate is close to looking at the nonce's high byte, but dividing by the interval removes the slow miner who reaches
a high nonce because the block took an hour. A block whose timestamp is not after its parent's has no rate and gets
its own bin. Block 1 came five days after the genesis block, which is not a mining interval, and is given a nominal
ten minutes.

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
agreed, should be pattern blocks. That share is the prior: 0.53, 0.01, 0.10, 0.06 and 0.08 for the five periods. In
period 2 almost every pattern block is already agreed, so an unlisted block there needs strong readings to score at
all.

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
only that their headers alone would not have picked them out. They are not flagged. The 58 blocks on my list that are
*not* agreed and score below one half carry `weak = 1`.

## 5. The check

Spending is never an input to the score. It is the test of it. Other miners spent most of what they mined; the
pattern's rewards have almost all stayed put. If the score works, it should sort the disputed blocks by spend status
without having seen it.

Of the 3,376 blocks in an active lane that are not agreed, by cautious score:

| Cautious score | Blocks | Unspent |
|---|---|---|
| below 0.01 | 3,172 | 423 (13.3%) |
| 0.01 to 0.1 | 42 | 30 (71.4%) |
| 0.1 to 0.5 | 36 | 28 (77.8%) |
| 0.5 to 0.9 | 37 | 36 (97.3%) |
| 0.9 to 0.99 | 35 | 35 (100%) |
| 0.99 and above | 54 | 54 (100%) |

Other miners' blocks outside every lane are 8% to 27% unspent, depending on the period. The bottom band looks like
them. The top two bands are 89 of 89 unspent. This could have failed and did not.

The one spent block between 0.5 and 0.9 is block 14,450, which went out at block 56,173 in the same transaction as
nine rewards on the list. A spend like that argues for the block, not against it, and I added it for that reason
(section 6).

## 6. How the list was built

The list is not the score cut at a threshold. It started from a published list and was corrected in dated steps, each
of which I decided by hand. `inputs/changes.csv` holds all 615 changes; `verify.py` replays them from the starting list
to today's.

| Date | Change | Blocks after | Rule |
|---|---|---|---|
| start | Ben Sigman's public list, blocks 3 to 49,973 | 21,953 | |
| 2026-12-04 | 4 removed | 21,949 | Each reward was spent, years ago, in one transaction with other miners' rewards from its own run |
| 2026-12-05 | 3 removed | 21,946 | Block 30,178's reward moved; it and two neighbors sit exactly on stock-client runs and off the counter |
| 2026-12-07 | 527 added, 27 removed | 22,446 | A full audit against the counter and the run test, extending the list to block 54,316 |
| 2026-12-07 | 1 removed | 22,445 | Block 30,250's reward moved; it sits where the counter crosses another miner's run |
| 2026-12-30 | 12 removed, 8 added | 22,441 | Lane retirement (the 12); inside the counter with no run-mate (the 8) |
| 2026-12-30 | 25 added, 6 removed | 22,460 | The score: 25 at 0.9 or more (cautious); 6 on dense stock runs at a matching rate |
| 2026-12-30 | 2 added | 22,462 | Block 170 on the score (0.98); block 14,450 on its spend with nine listed rewards |

Things to know about those steps:

- **The starting list is not mine.** It is Ben Sigman's file, block for block: I compared the two key by key.
- **Several steps used spending as an input.** The 527 blocks added on December 7 had to be unspent, among other
  tests, and 8 of the 27 removed that day had been spent. The removals of December 4 and the two forced by moving
  rewards rest on spends, and so does the addition of block 14,450. Every block on the list has also been read by the
  score, which does not use spending; its `score` column is that reading.
- **The December 7 candidates came from a longer list in my own address-label data.** I did not search every block
  that day. The score of December 30 does read every block, which is how block 170 turned up: on Wicked's list only,
  cautious score 0.98, one run-mate within 100 blocks at a much lower rate. My first pass that day had read only the
  blocks Conor Grogan lists, so it missed it.
- **Twelve blocks left on December 30 because of Conor Grogan's lane table**, and 34 of the 35 blocks added that day
  are on his main list (block 170 is the exception). Two were blocks I had removed on December 7 (166 and 30,129) and
  put back.
- **Both false alarms were retired-lane blocks.** Blocks 30,178 and 30,250 were on the starting list, in lanes S5 and
  S4, long after those lanes stopped. Their rewards moved in December 2026 in another miner's sweep. A list that had
  applied the retirement table would have carried neither.

## 7. Where the list and the score disagree

`data/open_questions.csv` has every case, with its readings.

- **58 on the list scoring below one half** (`listed-weak`). 48 imply less than 1 MH/s. 50 fit the counter; 8 do not,
  and of those 7 are in January 2009 or in the cluster of three restarts at blocks 26,798 to 26,819, where the counter
  test does not apply. I kept them because nothing positive argues against them. A spend would settle any of them.
- **88 on another list and not on mine.** 38 are outside every lane or in a retired lane and cannot be pattern blocks
  by the rule in section 3. Of the 50 in an active lane, 37 score below one half (26 of them below 0.01) and 15 are
  spent. The other 13 score between 0.5 and 0.9, all on Conor Grogan's main list: 25,673, 25,735, 25,817, 25,823,
  26,335, 26,341, 26,663, 26,668, 26,881, 37,783, 37,793, 48,308 and 51,479.
- **2 on no list scoring above one half**: 174 (0.59) and 53,363 (0.60, found nine seconds after its parent, which
  makes any block look fast).

## 8. Limits

- **Timestamps are the miner's to set.** The implied rate depends on two of them. It is good evidence in bulk and weak
  for any single block, weakest for a block found seconds after its parent.
- **The thresholds were chosen after the fact.** The period boundaries, the 4 MH/s and 1 MH/s cuts, the 150-block and
  100-block windows and the 0.9 line were all set in December 2026 with the data in view.
- **The three lists are not independent.** Mine and Wicked's both descend from the same public list; Conor Grogan's is
  built from mining data alone. "Agreed" means none of the three disputes a block, which is weaker than three
  independent confirmations.
- **A wrongly listed block cannot be a run-mate.** Run-mates are drawn from blocks on no list. If a list carries
  several blocks of one stock-client run, they do not count against each other.
- **January 2009 is unstable.** With two pattern counters overlapping, scores there move when the inputs move. Dropping
  Wicked's list from the calibration (`tools/score.py --drop-wicked`) changes the band of 8 of 3,366 blocks, and block
  175, which I added at 0.98, falls to 0.59. Skipping the second pass (`--one-pass`) changes 8 of 3,376, and six blocks
  below 2,000 leave the top band. Above block 2,000 neither change moves a block across 0.9.
- **Three restarts in 25 blocks** (26,798, 26,815, 26,819) defeat the counter test. Nothing is concluded there from
  the counter alone.
- **Spending decides, eventually.** Every false alarm so far was settled by a spend, not by the header data. This list
  will be wrong about some block until that block's reward moves.

## 9. Doing it again

`README.md` has the four commands that rebuild `data/` from a node and `inputs/`. The three files in `inputs/` that a
node cannot give you are judgments and snapshots:

- `inputs/list.csv`: which blocks are on the list. This is the thing being published.
- `inputs/calibration.csv`: the three lists as read on December 30, 2026. `tools/compare_lists.py` rebuilds the
  `grogan` and `wicked` columns from their own files; the `mine` column is my list before the comparison.
- `inputs/changes.csv`: the dated history.

`inputs/spends.csv` (the transaction that spent each of the 19 spent rewards) can be checked against a node with
`verify.py --node`. `inputs/notes.csv` is where a hand-written chain fact can be attached to an open question; it is
empty in this version.
