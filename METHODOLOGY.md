# Methodology

How the list in `data/satoshi_blocks.csv` was made, what each number means, and where it is weak. The tables of
sections 4 to 6 are drawn, rounded, from five files that tools in this repository print and can print again:
`data/score_report.txt` by `tools/score.py`, and `data/check_forms.txt`, `data/check_known_answer.txt`,
`data/check_sensitivity.txt` and `data/check_list.txt` by the four `tools/check_*.py`. `data/manifest.json` holds the
totals. `python3 verify.py` re-derives the list, the scores, the fitted numbers, the score report and
`data/check_list.txt`; the other three check files it tests by checksum only, and running their tools again is the
way to check those. Most other figures in the running text are
plain counts over the published files: the scores, the open questions, the spend status in
`data/coinbase_status.csv.gz`, and the files of release 1.1 where 1.1 is quoted. A few come from side tests of mine
that no tool here prints, and each of those says so where it appears. All dates are UTC.

This is the method of version 1.2, which version 1.3 did not change. What changed in 1.1 and in 1.2, and why, is in
sections 10 and 11.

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
pattern's blocks give 0, 2, 3, 4 or 5; it never used 1, and everything from 6 up is outside. In the usual shorthand,
which is only roughly the same thing: the nonce's lowest byte is 0 to 9 or 19 to 58.

The lanes were not all used to the end. Conor Grogan's ledger documents when each was retired, and I use his table:

| Lane | Last block in use |
|---|---|
| S5 | 18,015 |
| S4 | 21,308 |
| S3 | 25,735 |
| S2 | 54,316 |
| S0 | 54,316 |

I treat a block in a lane after its retirement as another miner's. Both false alarms of December 2026 (section 7)
were blocks in a retired lane.

Of blocks 1 to 54,316, 25,657 have a nonce in a lane in use at their height, 2,925 in a retired lane and 25,734
outside every lane. Only the first group is treated as possible pattern blocks. The other 28,659 I call **other**
blocks: they are treated as other miners' whatever any list says about them, and everything this method knows about
other miners is measured on them.

"Treated as" is the right word, not "proven". Two blocks outside every lane read like the pattern all the same: 47,843
and 47,887. Their nonces are in lane 1, which the pattern is not known to have used. They imply 38.8 and 50.3 MH/s
over 58 and 54 seconds, their extra nonces sit on the pattern's counter, and both rewards are unspent. They are the
only two other blocks that would score 0.99 or more if they were in a lane; the next ones down, 39,730 and 3,909, are
slow and spent. I do not list the two, because the lane rule is the one rule here that has never produced a false
alarm, but both are in the open questions. A few blocks in retired lanes raise the same question (section 5).

### The counter

In the early client the extra nonce is a counter that keeps climbing while the program runs and begins again near zero
when it restarts. The pattern's counter climbs at its own pace, so between two pattern blocks a third must carry an
extra nonce between theirs. I read each block against its nearest neighbors on the counter line:

- **between**: the extra nonce must lie between the nearest line block before and the nearest after;
- **edge**: when those two are out of order, the counter restarted between them, and the block may sit past either
  edge: at or above the earlier block's extra nonce, or at or below the later one's.

The **line** is the agreed blocks plus 100 disputed blocks that the other two readings alone put at 100 to 1 or better.
No block is ever read against itself.

How much a fit is worth depends on how wide the interval is, so the chance rate is measured locally: among the nearest
other blocks (up to 400 on each side), those whose extra nonce the same interval would have accepted, counted as
(fits + 1) / (blocks + 2), so it is never zero.

How much a miss costs depends on where the block stands. A line block with no restart in view among the six line
blocks around it almost never misses: 2 of 21,214. With one restart in view, 13 of 871 miss (1.5%); with two or more,
8 of 286 (2.8%). The reading uses the rate for the block's own situation and period. Version 1.1 instead switched the
counter off by hand for blocks 26,794 to 26,818, where the pattern restarts at least four times. That special case is
gone: those blocks are now read like any other block beside a restart.

The counter is **not read** unless there is a line block within 150 heights on each side; one missing side is enough.
That happens for 156 of the 3,376 disputed blocks, 152 of them after block 25,735, in and around stretches where the
pattern was not mining. An unread counter counts as a ratio of 1, and what it means is fitted in section 4.

Below block 2,000 two pattern counters ran side by side, so there up to three line blocks on each side are used,
still within 150 heights. If any pair of them, one before and one after, is in rising order, the reading is
**between** and the extra nonce must lie within one such pair, ends included. Only when no pair is in order is it an
**edge** reading, against the nearest block on each side. Block 169 shows the difference: its nearest line blocks,
168 and 170, carry extra nonces 3 and 2, out of order, but 165 carries 1, and 1 to 2 holds block 169's own 1. The
reading is weaker there than anywhere else (section 9).

### Runs

Most other miners' counters climbed by one for every block on the chain, so all the blocks of one run of their client
share a start height. A **run-mate** is an other block with the same start height as the block being read. A pattern
block has a run-mate within 25 blocks 0.0% to 0.2% of the time; another miner's block, 35% to 90% of the time.

Only an other block can be a run-mate. A block in a lane in use never is, on a list or not, because two pattern blocks
share a start height all the time: 4% to 38% of agreed blocks, depending on the period, have another agreed block with
their start height within 25. (Version 1.1 let any block on no list be a run-mate. That made a block's score depend
on whether somebody had listed its neighbor.)

This rule has a cost, and block 39,657 is the plain case. It shares its start height with block 39,672, 15 blocks
later, at the same 0.4 MH/s; both are spent. That is one stock client's run, but both nonces happen to sit in a lane,
so neither counts against the other, and 39,657 scores 0.96 where version 1.1 gave it 0.001. Sixteen open questions
carry a note of this kind ("also shares its start height with disputed block(s) ..."). Blocks 26,663 and 26,668 are
the same case and are unspent: one start height, five blocks apart, 0.61 and 0.51 MH/s, both in a lane.

I tried three other rules (`data/check_sensitivity.txt`). Letting any block on no list be a run-mate, or any block
that is not agreed, fits where the blocks are worse and brings the lists back in. The third needs no list: score
everything once, then let a disputed block that scored under 0.1 count as a run-mate. It fits slightly better (by
1.4 units of log-likelihood, well inside the noise), takes 39,657 down to 0.51, and moves one other block across one
half. I left it out because it makes a block's score depend on other blocks' scores, with one more number set by
hand, for a gain that small. So the miss stays, and the note makes it visible.

Run-mates are dropped when one machine could not have mined both. One process has one start height and one hash
rate. The test is a single comparison: this block's rate against the fastest rate among the other blocks with its
start height within 100 heights, counting only rates held over a minute or more, on both sides. If this block
implies more than three times that rate, and more than 1 MH/s, the match is read as two counters crossing and the
block is given no run-mates at all. Where there is nothing to compare, because this block or every one of those
blocks was found in under a minute, the run-mates stay. Block 25,673 implies 11.8 MH/s and shares a start height
with a run whose blocks imply 0.2 MH/s: that is a crossing. Block 30,243 implies 167 MH/s, but over 21 seconds, so
nothing is compared and it keeps its 11 run-mates.
Version 1.1 compared raw rates, and so excused block 35,503 from its own run for implying 1.005 MH/s over 41 seconds.
(With the minute mark moved to 30 seconds it would be excused again: the repair holds at the marks I chose.)

The reading is: nearest run-mate within 25 blocks, within 100, or none. Version 1.1 also split it by the size of the
extra nonce. That is gone. It marked down every pattern block found just after a restart, and it counted the extra
nonce twice, since the counter reading already prices it (section 10, and Eli Nagar's issue #1).

### Implied hash rate

A client that starts every block at nonce 0 reaches nonce N after N hashes, so N over the seconds since the parent
block is roughly the hash rate it needed. Pattern nonces are spread over the whole range, so most pattern blocks imply
a rate no single 2009 machine had.

The rate is read **together with the length of the interval**: under a minute, one to two minutes, or longer. Held
over a minute or more, about 2 MH/s (the cell edge is 10^6.3) separates the two populations almost completely: 41% to
67% of agreed blocks reach it, against 0.0% to 0.1% of other blocks. Under a minute it does not: there the same rate
turns up in up to 1.2% of other blocks, because a block found seconds after its parent looks fast whoever mined it. Version 1.1 read the rate alone
and gave both cases the same weight.

Below 1 MH/s the shares are 12% to 31% of agreed blocks against 89% to 99.6% of other blocks. A block whose timestamp
is not after its parent's, or whose nonce is zero, has no rate and gets its own cell. Block 1 came five days after the
genesis block, which is not a mining interval, and is given a nominal ten minutes.

Whether a block carries transactions beside its coinbase was a fourth reading in version 1.1. It never separated the
two populations (about 1.2% of each in the first period) and is no longer read. The `txs` column is still published.

## 4. The score

### Three groups

- **other**: the 28,659 blocks whose nonce is not in a lane in use. Treated as other miners' blocks, by the lane rule
  alone.
- **agreed**: the 22,281 blocks in a lane in use that three lists carried on December 30, 2026: Conor Grogan's main
  list, Wicked's updated list, and mine **as it stood before that day's changes**.
- **disputed**: the other 3,376 blocks in a lane in use. Each is either a pattern block those three lists did not all
  carry, or another miner's block whose nonce landed in a lane by chance. These are the only blocks with an open
  answer, and the only ones that get a score.

Three figures in this repository look like the same count and are not. 22,281 blocks are agreed in the sense above.
One of them, 3,725, is no longer on my list, which is why the manifest counts 22,280 agreed rows. And 24 blocks that
I added afterwards, 22 later that day and two the day after, are on all three lists as published now, which makes
the 22,304 of the README. Those 24 are still scored as disputed, because the score was calibrated before they came
on.

The lists enter in one place: they decide which lane blocks are agreed, and so which are left as disputed. Who is
"other", and who can be a run-mate, does not depend on any list. That one place matters a great deal (below).

### From three readings to three ratios

Time is cut into five periods (blocks 1 to 1,999; to 18,015; to 25,735; to 40,000; to 54,316), because the miner and
its competition both changed. For RUN and RATE the ratio is the reading's share among agreed blocks over its share
among other blocks in the same period, with half a count added to each cell. COUNTER is built differently. Its upper
side is the fit rate of the line blocks whose counter is read, the 100 disputed line blocks among them, in the same
period and with as many restarts in view (section 3). Its lower side is the block's own local chance of a fit. A
fit is worth the first over the second, a miss the two miss rates in the same order, and an unread counter 1. An
agreed or other block's own count is taken out of every table, window and rate before it is read, and a line block's
own outcome out of the fit rate. (Its indirect traces stay: a block still shapes its neighbors' readings. Taking a
line block out altogether moves its own ratios by a factor of 1.5 at the very most; that is a side test, and no tool
here prints it.) The table gives the raw shares among agreed and other blocks; for the counter that is not what the
ratio divides.

| Reading (agreed / other) | Period 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Counter fits | 99.2% / 5.0% | 100.0% / 0.6% | 100.0% / 2.2% | 99.9% / 1.7% | 99.9% / 2.3% |
| Run-mate within 25 | 0.1% / 58.6% | 0.1% / 71.1% | 0.1% / 89.7% | 0.2% / 79.1% | 0.0% / 35.4% |
| About 2 MH/s or more over a minute or longer | 65.9% / 0.0% | 58.2% / 0.0% | 41.4% / 0.1% | 55.5% / 0.0% | 66.7% / 0.0% |
| About 2 MH/s or more under a minute | 2.2% / 0.0% | 0.9% / 0.7% | 0.6% / 1.2% | 5.5% / 0.1% | 9.9% / 0.2% |
| Under 1 MH/s | 15.3% / 99.6% | 20.6% / 93.9% | 31.0% / 88.9% | 21.2% / 99.1% | 11.5% / 98.2% |

### Why the ratios are not used at face value

Version 1.1 multiplied the ratios onto a prior and published the result as a probability. That number was too low
exactly where it mattered, and version 1.1's own check showed it: of the 81 disputed blocks it scored between 0.01 and
0.5 (cautious), 61 were unspent, where other miners' blocks are 8% to 27% unspent.

The reason is selection. The ratios are calibrated on agreed blocks. A disputed pattern block is disputed because it
reads weakly: it is slow, or it sits beside a restart, or it shares a start height with somebody. Agreed blocks that
read that weakly are rare, so a number calibrated on agreed blocks takes a weak reading for strong evidence against.
For a disputed block it is not. (The data cannot tell whether these are ordinary pattern blocks picked out for reading
weakly or the work of a slower machine of the same miner. After block 25,735, 64 of the 70 disputed blocks that score
between 0.2 and 0.99 imply under 1 MH/s, against 18% of agreed blocks. Either way the conclusion for the score is the
same.)

### The lane count

The lane count rests on one assumption: other miners' nonces fall evenly enough over the nonce space for the blocks
outside the lanes in use to stand in for those inside, at every level of the readings. Section 5 tests it, and it
does not hold perfectly: the first period is uneven, and the retired lanes hold a surplus. A lane is 2,500 of 65,536
values, so each other block at height h stands for

    w(h) = lanes x 2500 / (65536 - lanes x 2500)

other miners' blocks in the lanes, where lanes is the number still in use at h (5, 4, 3 or 2). What the lanes hold
beyond that expectation, among blocks not agreed, is the estimate of the pattern blocks in dispute: 267, give or
take 119 (two standard deviations), because the expectation is itself an estimate.

A count like that says how many, not which. To give each block a number I fit a form to it. Write g for the number
of disputed pattern blocks per other miner's lane block among blocks that read alike:

    g = exp( a[period] + b_run x ln RUN + b x ln (RATE x COUNTER) + c x [counter not read] )
    score = g / (1 + g)

where RUN, RATE and COUNTER are the three ratios. Under this form a disputed or other block is in a lane in use with
probability w (1 + g) / (1 + w (1 + g)), and the eight numbers are the ones that make the actual positions of all
32,035 disputed and other blocks most likely. Nothing forces the scores to add up to the count above, and they do
not: they add up to 225.

**This is a model.** It assumes that the odds of being a pattern block follow a power of each ratio, the same power in
every period. What it does not assume is that a disputed pattern block reads like an agreed one: that would be both b
equal to 1 and no c, and the fit says otherwise.

| | Period 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Disputed blocks | 130 | 806 | 470 | 921 | 1,049 |
| Other miners' blocks expected among them (two sd) | 61.5 (15.7) | 798.5 (56.5) | 418.5 (40.9) | 868.3 (58.9) | 961.7 (62.0) |
| a (standard error) | 2.50 (0.49) | 0.96 (0.60) | 1.35 (0.55) | 0.82 (0.36) | 0.14 (0.32) |

- **b = 0.67** (standard error 0.08) for RATE and COUNTER. A block whose rate and counter read ten times better has
  4.7 times the odds of being a pattern block, not ten times.
- **b_run = 0.40** (0.07). The run reading is trusted least. Against a block that reads the same but has no
  run-mate, a run-mate within 25 blocks divides a disputed block's odds by 18 to 44 depending on the period, where
  the ratios at face value would divide them by 1,300 to 12,600. That fits what a dispute is: sharing a start height
  with somebody is one of the main reasons a pattern block is on one list and not on another.
- **c = -2.38** (1.24). Where the counter cannot be read, the odds are divided by about eleven; within two standard
  errors, by anything from 1 to 130. **c is a direction more than a size.** Of the 156 disputed blocks with an unread
  counter only two score one half or more, 37,782 and 50,878, both on the list by the speed rule, and those two alone
  keep c from running off to minus infinity. Where both count as agreed (Conor Grogan's list alone, section 5), c has
  no finite value and every other block with an unread counter scores next to nothing.
- **a** is the level: at even readings there are exp(a) disputed pattern blocks for each other miner's block in the
  lanes, from 12 in January 2009 down to 1.2 in the last period.

### How the form was chosen

By one rule that does not look at spending. The family: one level for all periods or one for each; every way of
sharing a b among the three ratios; with or without c. That is 20 forms. Each is judged by ten-fold cross-validated
likelihood: the 32,035 disputed and other blocks go into ten folds, every tenth in height order, and each fold's
lane positions are predicted from numbers fitted on the other nine. Only that fit is redone for each fold. The
readings, the counter line and the three ratios are computed once from all the blocks, so a held-out block still
shapes the ratios it is judged by; that is the same for every form. The form with the best total is the one set in
`tools/score.py`. `tools/check_forms.py` prints all 20 (`data/check_forms.txt`) and says whether the form in use is
the winner; the best five:

| Form | Numbers | Log-likelihood | Cross-validated | Gap to the best (se) |
|---|---|---|---|---|
| a level per period; RUN apart; c | 8 | -10,160.55 | -10,166.70 | |
| a level per period; a b for each ratio; c | 9 | -10,160.48 | -10,167.75 | -1.05 (0.63) |
| a level per period; one b; c | 7 | -10,164.74 | -10,170.37 | -3.68 (2.78) |
| a level per period; COUNTER apart; c | 8 | -10,164.29 | -10,171.11 | -4.42 (2.56) |
| a level per period; RUN apart; no c | 7 | -10,165.85 | -10,171.67 | -4.97 (3.06) |

The margins are small. The form in use and the one with a single b differ by 3.7 with a standard error of 2.8, and
they put 13 blocks on different sides of one half (12 out, 1 in). A heavier penalty for each fitted number (BIC, in
the same file) would prefer one level for all periods and a single b. So the form is a choice among near equals,
made by a rule that does not look at spending, and `data/check_sensitivity.txt` shows what the nearest alternatives
would do.

I did not start here. My first candidate had a single b, and I preferred it because it agreed better with spending:
it puts 9 spent blocks at one half or more where the form in use puts 15. That would have let spending pick the
score, and spending is supposed to be the check. I wrote the rule down only after that, when I had already seen how
several of these forms do, on the lanes and on spending. So the rule is blind to spending, and I was not when I
settled on the rule. What can be said for it: it is the plainest rule for a choice of this kind, and the family is
every form of its kind, not a hand-picked few.

### What is published

For each disputed block:

- `score`: g / (1 + g). **It is the share of pattern blocks among disputed blocks that read like this one in the same
  period. It is not a verdict on the block.** It does not read spending: two blocks that read alike get the same score
  even if one reward moved years ago. Where a reward has moved, that outweighs the score.
- `score_cautious`: the same with the exponent two standard errors lower. Those are the fit's standard errors only.
  They do not cover the choice of form, of constants, or of who is in dispute. They are also too small: when I
  resampled the blocks, the levels and b_run moved roughly one and a half times as far as their standard errors say
  (up to twice for the level of period 3 when whole stretches of the chain are drawn together), and c about five times
  as far, because a resample that misses both blocks c rests on has no c at all. (A side test; no tool here prints
  it.)
- `score_lists_low`: the lowest of the block's score and the scores it gets when "agreed" is taken from any two of the
  three lists, or from Conor Grogan's alone, instead of from all three. What is in dispute changes what a reading is
  worth (section 5), and this is the number that shows it block by block. A choice under which the block itself counts
  as agreed gives it no score and is left out, so `score_lists_runs` says how many of the four choices did score it.
  Only 13 of the 218 blocks at one half or more are scored by all four.
- `one_neighbor`: 1 if the score crosses one half when the nearest line block before it, or the nearest after it, is
  passed over, one at a time. Only that block's counter reading is redone; the tables and the eight fitted numbers
  stay as they are. 27 disputed blocks carry it, five of them on the list. The counter reading can hang on a single
  neighbor.

218 of the 3,376 disputed blocks score one half or more. By their own scores, 14.5 of those 218 are other miners'
blocks. All scores together add up to 225 pattern blocks; the lanes hold 267 more disputed blocks than the other
blocks predict, give or take 119.

**Agreed blocks have no score.** A score is a share among disputed blocks, and an agreed block is not one. (Version
1.1 printed a number for them and counted 363 "below one half"; that number meant nothing.) **Other blocks have no
score either.** For the checks each carries `as_if_disputed`, the score its readings would get in a lane.

The 14 blocks on my list that are disputed and score below one half carry `weak = 1`. In version 1.1 there were 63.

## 5. The checks

`data/score_report.txt` has the first five in full, and the next two are in the `data/check_*.txt` files named. The
last two are Dale Powell's, from [issue #2](https://github.com/intangiblecoins/satoshi-blocks/issues/2), and are
printed by `tools/check_list.py` into `data/check_list.txt`.

### Does the fit give back the count?

Disputed blocks found in each band of the score, against the other miners' blocks expected there (each other block
placed by the score it would get). The counted share is 1 minus expected over found. The bands are only for this
table; nothing is decided by them.

| Score | Found | Others expected (two se) | Counted share | Mean score | Spending says (two sd) |
|---|---|---|---|---|---|
| under 0.01 | 2,962 | 2,904.6 (114.8) | 0.019 | 0.001 | 0.006 (0.014) |
| 0.01 to 0.2 | 161 | 165.6 (27.2) | -0.029 | 0.045 | 0.035 (0.076) |
| 0.2 to 0.5 | 35 | 24.1 (10.5) | 0.312 | 0.333 | 0.283 (0.192) |
| 0.5 to 0.8 | 30 | 9.2 (6.4) | 0.693 | 0.701 | 0.562 (0.189) |
| 0.8 to 0.99 | 72 | 4.9 (4.7) | 0.931 | 0.926 | 0.944 (0.074) |
| 0.99 and above | 116 | 0.2 (0.8) | 0.999 | 0.998 | 0.992 (0.012) |

The report repeats the first three columns for each period and for each kind of counter reading (fits, misses, not
read): 54 cells in all, 53 of which hold a block. For each it prints what is left over, found minus expected minus
the found blocks' scores, beside the spread that figure would have if the scores were right. In none of the 53 is
the left over beyond two standard deviations. That is weaker than it sounds. The scores were fitted to these same
blocks, so fewer than one cell in twenty would stray by chance. It says the form bends enough to follow the count
everywhere I looked, and no more than that.

### What the lists know and the score does not

This is the limit that matters most for anyone using a score to judge a block. The score is a share over all
disputed blocks. Most disputed blocks with a middling or high score are on two of the three lists; a list entry is
evidence the score cannot read, and it turns out to carry most of the weight. The lists counted here are the three
the score was calibrated on: Conor Grogan's main list (a borderline label does not count), Wicked's, and mine as it
stood before the changes of December 30. Each band's mean score is over all its blocks.

| Score | On two lists | Of them spent | On one or none | Of them spent | Others expected in the band | Mean score | Least share, one or none |
|---|---|---|---|---|---|---|---|
| under 0.01 | 1 | 0 | 2,961 | 2,602 | 2,904.6 | 0.001 | 0.02 |
| 0.01 to 0.2 | 4 | 0 | 157 | 131 | 165.6 | 0.045 | 0.00 |
| 0.2 to 0.5 | 10 | 0 | 25 | 22 | 24.1 | 0.333 | 0.04 |
| 0.5 to 0.8 | 18 | 0 | 12 | 11 | 9.2 | 0.701 | 0.23 |
| 0.8 to 0.99 | 61 | 1 | 11 | 2 | 4.9 | 0.926 | 0.55 |
| 0.99 and above | 83 | 1 | 33 | 0 | 0.2 | 0.998 | 0.99 |

The last column is a floor, not an estimate. Put as many of the other miners' blocks expected in the band as will
fit among the blocks on one list or none; what is left is the least their share of pattern blocks can be, given the
expected count: max(0, 1 - expected / blocks on one list or none). Where those blocks really sit, the table cannot
say.

Between 0.5 and 0.8 the band holds 30 blocks and about 9 other miners' blocks are expected in it, which is the 0.70
the scores say. But the 18 blocks on two lists are all unspent, and 11 of the 12 on one list or none are spent.
Between 0.8 and 0.99 it is less stark: 11 blocks on one list or none, two of them spent, with a mean score of 0.93.
If all 4.9 other miners' blocks expected in the band were among those 11, their share would be 0.55; with two of
the 11 spent, probably fewer are. **For a block on one of these lists or none, a score between about 0.2 and 0.8
says very little, and one between 0.8 and 0.99 is worth somewhere between 0.55 and what it says.** From 0.99 up the
picture is different: 33 blocks on one list or none, none spent.

My own list has changed since: 30 of those 33 and 3 of those 11 are on it now. Counted with my list as published,
8 blocks between 0.8 and 0.99 are on one list or none, and 5 from 0.99 up.

The same thing seen another way: change which lists define "agreed" and score everything again.

| Agreed means on | Agreed | Disputed | At 0.5+ | In | Out | Moved by over 0.2 | Of the 218, still disputed | b_run, b, c |
|---|---|---|---|---|---|---|---|---|
| all three as calibrated (the published scores) | 22,281 | 3,376 | 218 | | | | 218 | 0.40, 0.67, -2.38 |
| Grogan's alone | 22,368 | 3,289 | 137 | 1 | 4 | 19 | 140 | 0.65, 0.65, -21.9 |
| mine and Grogan's | 22,291 | 3,366 | 210 | 1 | 0 | 1 | 209 | 0.40, 0.67, -2.35 |
| Grogan's and Wicked's | 22,308 | 3,349 | 192 | 0 | 0 | 0 | 192 | 0.42, 0.66, -2.79 |
| mine and Wicked's | 22,421 | 3,236 | 77 | 0 | 14 | 37 | 91 | 0.37, 1.20, +0.29 |

"In" and "out" count blocks disputed both ways that cross one half. The last row stands out. Leaving Conor Grogan's
list out of the definition makes 140 more blocks agreed, and they are most of the disputed blocks that read well.
With them gone, the slope for RATE and COUNTER almost doubles, the levels fall, and 14 blocks drop out; most do not
slip just under one half but fall to nearly zero (2,923 goes from 0.86 to 0.002). With Conor Grogan's list alone
(the second row) c is not determined at all, because the two blocks it rests on have become agreed. **The score
answers a question about the blocks in dispute, and the answer moves when the dispute does.** 18 of the 218 blocks
at one half or more fall under it in at least one of these runs; `score_lists_low` marks them. That 18 is a floor. A
choice that calls a block agreed does not test it: the last row, the one that moves scores most, scores only 91 of
the 218, and only 13 are scored by all four (`score_lists_runs`).

### Spending

Spending is never read by the score, nor by the rule that chose its form (section 4 says what I had seen of it by
then). Other miners spent most of what they mined; the
pattern's rewards have almost all stayed put. The last column of the first table turns each band's count of unspent
rewards back into a share of pattern blocks, from two base rates: agreed blocks' unspent share in the same period
(99.7% to 100%), and the unspent share of other blocks that fall in the same band (11.6% in the lowest band, 12% to
27% above it: other miners' blocks that read like the pattern are unspent more often than the rest). The top band
holds only two other blocks, so there the rate is that of every other block that would score 0.2 or more. Spending
agrees with the mean score within its error in every band.

A sharper form of the same check: of the 218 blocks at one half or more, 15 are spent. Their scores predict 11.7
(other blocks at that level are 79% spent). Of the 15, only block 14,450 is on the list: it went out at block
56,173 in the same transaction as nine other rewards on the list. The other 14 are not on it.

Three cautions about this check:

- **Spending did reach the lists.** The 527 blocks I added on December 7 had to be unspent, and 499 of them are among
  the 22,281 agreed blocks: every one of the 341 agreed blocks above height 49,973 came in that way. Wicked's list
  looks filtered the same way: all 31 of its blocks outside every lane are unspent. So the agreed blocks' unspent rate
  is partly built in, above block 49,973 the counter line itself was chosen with spending in view, and "on my list"
  already means "unspent" for most disputed blocks. Conor Grogan's main list is built from mining data; with "agreed"
  taken from it alone (`tools/score.py --agreed grogan`), spending still agrees with the mean score in every band.
  With "agreed" taken from mine and Wicked's (`--agreed mine-wicked`), the two lists that used spending, it does
  not: 7 of the 77 blocks at one half or more are spent where their scores predict 2.2, and in the top band spending
  says 0.979 (two sd 0.014) against a mean score of 0.999.
- **It is a weak check at the very top.** At 0.99 and above it would pass a score many times too sure. Between 0.8 and
  0.99 it would catch a score three times too sure most of the time. (From my own runs on made-up draws; no tool
  here prints them.)
- **Blocks of one run are spent together.** The ranges treat blocks as independent and are narrower than they should
  be wherever a band holds several blocks of one run.

### Are other miners' nonces even?

The lane count rests on this. The blocks outside every lane, counted in each of the 21 full lanes the pattern never
used (chi-square against an even spread, 20 degrees of freedom; 31.4 is exceeded by chance one time in twenty):

| Period | Blocks | A lane | Fewest | Most | Chi-square |
|---|---|---|---|---|---|
| 1 | 261 | 12.4 | 5 | 25 | 36.6 |
| 2 | 3,353 | 159.7 | 141 | 172 | 9.2 |
| 3 | 2,647 | 126.0 | 99 | 146 | 18.9 |
| 4 | 9,083 | 432.5 | 396 | 469 | 20.1 |
| 5 | 10,136 | 482.7 | 451 | 531 | 24.3 |

Even in periods 2 to 5. Period 1 is uneven on 261 blocks; scores below block 2,000 rest on the thinnest evidence of
all (section 9).

### The count, tested on the retired lanes

If the retirement table is right, every block in a lane after it retired is another miner's. Then the retired lanes
are a test whose answer is nearly known: the blocks outside every lane should predict how many blocks they hold.

| Lane | Found | Predicted (two sd) |
|---|---|---|
| S5 after block 18,015 | 1,030 | 1,041.0 (64.5) |
| S4 after block 21,308 | 996 | 996.8 (63.1) |
| S3 after block 25,735 | 899 | 915.0 (60.5) |

In total, a very good match: 2,925 found, 2,952.8 predicted. **Level by level it is not**, and this is the one check
that does not come out clean. The last two columns leave out, on both sides, every block carried by any list as
calibrated on, my list of that morning and Conor Grogan's borderline labels included:

| Would score | Found in retired lanes | Predicted (two se) | Leaving out blocks a calibration list carries: found | Predicted |
|---|---|---|---|---|
| 0.01 or more | 238 | 217.8 (31.5) | 227 | 215.9 |
| 0.1 or more | 65 | 57.2 (16.1) | 58 | 55.8 |
| 0.5 or more | 28 | 12.9 (7.7) | 23 | 12.2 |
| 0.9 or more | 4 | 1.6 (2.7) | 2 | 1.4 |

At one half or more the retired lanes hold about twice what the outside blocks predict. The surplus is not spread
evenly. It sits after block 25,735 (period 4 holds 12 where 3.5 are predicted, period 5 holds 14 where 8.3 are), and
above all in blocks read at a counter edge, beside a restart of the pattern's counter: 10 found where 1.4 are
predicted. It is not one run counted many times: the 28 blocks have 28 different start heights. Five of them were on
some list as calibrated on, four of those unspent, and may be pattern blocks that outlived their lane's last block.
(Two of the five, 28,752 and 49,174, were only on my own list of that morning and are on no list now.) The other 23
are all spent.

I have no explanation. Each reading taken alone matches between retired lanes and outside (run-mates, counter fits,
rates); only the combination runs high, and only in lanes the pattern once used. The retired-lane blocks are part of
"other", so the scores already carry their weight. If the lanes in use hold the same surplus, the other miners'
blocks among the 218 would be nearer 30 than 15, and scores read at a counter edge after block 25,735 are the ones to
trust least. Spending does not support that many (15 spent), but it cannot rule it out.

### The whole method, run where the answer is known

`tools/check_known_answer.py` reruns everything on made-up worlds (`data/check_known_answer.txt`). Each world keeps
the agreed blocks and the blocks outside all five real lanes; the real disputed blocks and the blocks in retired
lanes are left out. Five of the 21 never-used lanes are declared pattern lanes, with the real retirement heights.
Every other miner's block that sits in one while it is in use becomes a "disputed" block whose answer is known.
Some agreed blocks are taken off the lists and become disputed blocks whose answer is known too: of the agreed
blocks whose three ratios multiply to less than 30, every k-th in height order, and of the rest every (100 x k)-th,
for k = 1, 2 or 4. Then the tables, the counter line and the fit are all redone, and the scores are compared with
the truth. An other block stands for more in these worlds than in section 4: n / (65536 - 12500 - n), n being 2,500
for each made-up lane in use, because the five real lanes are out of the pool the others are counted in.

With nothing planted (four sets of five lanes, about 3,100 other miners' blocks each posing as disputed), one to five
blocks came out at one half or more in each, and none had a cautious score over one half. With nothing to find, the
fit has no footing, and the plain score shows it.

With blocks planted, four sets of lanes each:

| Planted | Blocks at one half or more | Of those, other miners' in truth | What their scores said |
|---|---|---|---|
| 126 | 128 to 134 | 9 to 14 | 11.4 to 13.6 |
| 252 | 256 to 264 | 12 to 17 | 14.6 to 17.5 |
| 504 | 516 to 520 | 18 to 22 | 22.5 to 22.7 |

Over the twelve planted worlds, the true share of pattern blocks against the mean score, band by band: 0.000 against
0.001 (under 0.01), 0.003 against 0.036, 0.193 against 0.322, 0.708 against 0.670, 0.951 against 0.940, and 0.994
against 0.999 (0.99 and above). So the count of other miners' blocks above one half comes out right, while **scores
between 0.01 and 0.5 run high** in these worlds, and at the very top about five times as many blocks are other
miners' as the scores say (11 of 1,782 against 2.4). Some of those are the same few blocks seen again in several
worlds, 47,843 and 47,887 among them (my own look at the tool's worlds; it does not print the heights). The cautious
score is not a guaranteed floor: in each planted world 5 to 17 other miners' blocks had a cautious score of one half
or more.

What this test cannot see: its "lane" blocks are blocks from outside the real lanes, so a difference between how
another miner's block reads inside a real lane and outside one stays hidden, which is exactly what the retired lanes
hint at; and its planted blocks are ordinary agreed blocks picked by their readings, so it says nothing about
disputed blocks that differ from agreed ones in some other way.

### How far a choice moves the scores

Every constant in `tools/score.py` that shapes a reading or the score was chosen by hand.
`tools/check_sensitivity.py` reruns the whole method with one thing changed at a time, 44 runs. For each it prints,
over the blocks disputed both ways, how many cross one half, how many scores move by more than 0.2 and the largest
single move; and, only where the same blocks are disputed, how well the changed method fits where the blocks are
(`data/check_sensitivity.txt`). The fifteen runs that move the most scores:

| Changed | In | Out | Moved by over 0.2 | Largest move |
|---|---|---|---|---|
| Agreed: mine and Wicked's (Grogan's left out) | 0 | 14 | 37 | 2,923: 0.86 to 0.00 |
| Counter: two line blocks a side after block 2,000 | 11 | 9 | 33 | 18,042: 0.00 to 0.89 |
| Form: one b for all three ratios | 1 | 12 | 27 | 24,372: 0.72 to 0.20 |
| Agreed: Grogan's list alone | 1 | 4 | 19 | 28: 0.29 to 0.85 |
| Form: one level for all periods | 6 | 6 | 16 | 77: 0.84 to 0.44 |
| Counter: one line block a side before block 2,000 | 7 | 0 | 15 | 163: 0.30 to 0.77 |
| Counter: three a side up to block 1,000 only | 7 | 0 | 14 | 163: 0.30 to 0.73 |
| Periods: 4 and 5 as one | 4 | 5 | 11 | 25,988: 0.72 to 0.42 |
| Form: no c | 4 | 3 | 10 | 21,462: 0.31 to 0.78 |
| Run-mates: any block not agreed | 5 | 0 | 10 | 39,657: 0.96 to 0.61 |
| Counter: two line blocks a side before block 2,000 | 3 | 2 | 10 | 169: 0.93 to 0.39 |
| Rate: intervals cut at 120 and 300 seconds | 4 | 2 | 9 | 25,594: 0.60 to 0.12 |
| Rate: finer cells | 6 | 1 | 8 | 77: 0.84 to 0.08 |
| Run: distances 10 and 50 instead of 25 and 100 | 2 | 3 | 8 | 13,812: 0.36 to 0.89 |
| Run: distances 25 and 300 | 1 | 4 | 8 | 53,734: 0.63 to 0.28 |

And seven of the other 29, in five rows, which move few scores or none:

| Changed | In | Out | Moved by over 0.2 | Largest move |
|---|---|---|---|---|
| Rate: intervals cut at 30 and 90 seconds | 3 | 1 | 5 | 35,503: 0.02 to 0.82 |
| Run-mates: also disputed blocks first scored under 0.1 | 1 | 0 | 2 | 39,657: 0.96 to 0.51 |
| Run: crossing floor 0.5 MH/s | 1 | 0 | 1 | 23,511: 0.38 to 0.96 |
| Run: crossing at 2 or 5 times the rate; no crossing rule | 0 | 0 | 0 | at most 0.14 |
| Counter: chance from 800 other blocks a side | 0 | 0 | 0 | 0.09 |

The number of blocks at one half or more stays between 207 and 225 in every run that keeps the same blocks in
dispute. Which blocks they are does not stay: 66 blocks cross one half in at least one run and 26 in three or more,
and single blocks swing a long way (block 77, on my list, runs from 0.08 to 0.94 across the 44). **A score between
about 0.2 and 0.9 is the method saying it does not know**, and the 26 blocks are listed in the file with the lowest
and highest score each one reached.

Some changes fit where the blocks are better than my choices do: finer rate cells by 10 units of log-likelihood,
reading the counter only within 75 heights by 5. Others fit worse by more: two line blocks a side after block 2,000
by 19. I have not tuned the constants to that measure. They are as I first set them, and the file shows what each
alternative does.

### Two counters, blocks 1,400 to 1,915

The score reads a block's counter against its nearest neighbors on the line. Dale Powell (issue #2) proposed a test
on a whole stretch instead. From block 1,400 to 1,915 the pattern ran two counters side by side, and a counter only
rises, so the pattern's blocks in that stretch must fall onto two strictly rising lines of extra nonces
(`data/check_list.txt`):

- The 458 listed blocks need exactly two lines. One line holds at most 257 of them.
- That all of them fit proves nothing about any one, because they define the pair. The test that can fail is on the
  58 blocks that are not on the list: put in one at a time, 57 break the pair. The one that does not is 1,408, which
  is spent, has a run-mate four blocks away and scores 0.35.
- Held out the other way: the 412 listed blocks that Conor Grogan's main list also carries already need two lines,
  and each of the 46 it leaves out fits beside them without a third. (Beside those 412 alone one more unlisted block
  fits, 1,412, which is spent and outside every lane.)

He chose the stretch after looking at the data, as he says, and it ends where a counter starts again. Six blocks
further, to 1,921, three lines are needed and two hold 458 of 459.

I have not put this test into the score. It would need a rule for where a stretch begins and ends that is not chosen
by eye, and the list would be defining the line that judges its own members. And in this stretch it changes no
answer: the score, reading only neighbors, puts all 46 listed blocks in dispute here at 0.97 or more, all 10
unlisted blocks in a lane at 0.35 or less, and none of the 48 other blocks would reach one half. What the test does
show is that the local reading is harder on the pattern than it need be: twelve listed blocks that it counts as
counter misses fit the pair, ten of them agreed blocks. (In version 1.1, which he checked, it was nine. The counter
line of 1.2 leaves out most of the 46 disputed blocks here, and the reading is a little worse for it.)

### How many are still missing

His count by elimination uses spending and no score (`data/check_list.txt`). 3,171 blocks in a lane in use are not on
the list. 2,769 of them have been spent, which leaves 402. Other miners' unspent blocks outside every lane, each
standing for its share of the lanes in use, say 382 of those should be there by chance. That leaves about 20
unspent pattern blocks still missing, give or take 42 (two standard deviations, counting the comparison blocks' own
noise), so none at all is well within reach. With the score's own comparison blocks and weights it is 21.

The scores say much the same by another road. Those of the unlisted blocks in dispute add up to about 38 pattern blocks,
13 among the unspent and 25 among the spent, and for a block off the list the score runs high (section 8). Neither
count says which blocks, and the first says nothing about spent pattern blocks that are missing or about other
miners' blocks that are on the list.

## 6. Two rules beside the score

Version 1.1's score had two blind spots: it marked down blocks found just after a restart, and its rate reading
ignored how short an interval was. Two plain rules covered them. Version 1.2 repairs both in the score itself, and
all 19 blocks the speed rule added now score 0.88 or more (four of them scored under one half in 1.1). For two of the
19, 37,782 and 50,878, that proves less than it seems: their counter is not read, and they are themselves the two
blocks that hold c in place (section 4). The rules stay: they are how those blocks came onto the list, and a rule
that can be checked in one line is worth keeping beside a score that cannot. `verify.py` checks the speed rule for
every block from 1 to 54,316 and the run rule for every block on the list.

### The speed rule

**A block whose nonce is in an active lane, and that implies 1.8 MH/s or more over at least a minute since its parent,
is on the list.** The rule is Eli Nagar's ([issue #1](https://github.com/intangiblecoins/satoshi-blocks/issues/1)).
(Block 1 is read with the nominal ten minutes of section 3, and passes on that footing only.)

- Among the agreed blocks, 13,222 of 22,281 pass it (59%).
- Among the 28,659 other blocks, 5 reach that speed over a minute (22,301, 22,669, 25,524, 52,843 and 54,262; two of
  them spent). None is in an active lane, so the rule does not touch them: they show how rare the reading is among
  other miners' blocks.
- When he proposed it, 19 blocks in an active lane passed it without being on the list. All 19 were unspent, and no
  spent block off the list passed (twelve spent blocks do pass it, and all twelve are on the list for other reasons).
  From the other miners' rate, fewer than one of the 19 should be theirs. 18 of the 19 were on Conor Grogan's main
  list; block 26,796 was on no list.
- The minute is what makes it work. The same speed over less than a minute picks out 24 blocks that are not on the
  list, and 22 of them were spent: a block found seconds after its parent looks fast whoever mined it.
- It does not hang on the exact figure. From 1.5 MH/s up no spent block in an active lane and off the list passes;
  between 1.5 and 1.8 three more blocks pass (164, 2,172 and 17,782), all unspent. They are open questions, not on the
  list.

Both numbers were chosen after looking at the data, by him and then by me. That is why the rule sits beside the score
and is named as a rule: 13,303 blocks on the list pass it, and for 19 of them it is the reason they are there
(`basis = speed-2026-12-30`).

### The run rule

**A block on the list that sits on another miner's run stays only if at least one of that run's other blocks within
100 heights was spent.** That is the condition the tools enforce. What the data show is stronger: for 32 of the 33
such blocks every one of those other blocks was spent, and all 33 rewards are themselves unspent. "Sits on a run"
means the block has three or more run-mates within 100 heights, or two or more of which the nearest is within 25,
run-mates being counted as in section 3: other blocks with its start height, and none when the match is read as a
crossing. (Version 1.1 counted any block on no list and compared raw rates. Under the new definitions four agreed
blocks no longer count as sitting on a run, 7,551, 14,453, 15,823 and 26,259, and one more does: 30,243, found 21
seconds after its parent, which leaves no rate to compare. No block enters or leaves the list.)

Two things can put a pattern block on another miner's start height. One is chance: the pattern's counter and a stock
client's counter cross. Among 22,281 agreed blocks, 25 have three or more run-mates (0.11%), against 13,144 of 28,659
other blocks (46%). The other is error: the block is that miner's, and an older list took it for the pattern's
because it was unspent.

Spending tells the two apart, and here I use it as an input. A miner who spent every other block of a run and left
exactly one is not the likely owner of that one. A miner whose whole run is unspent may simply never have moved
anything.

- 33 blocks on the list sit on a run (`on_run = 1`). For 32 of them every other block of the run within 100 heights
  was spent; for one (6,347) four of five were. All 33 rewards are unspent. All 33 stay, flagged. 27 of the 33 are
  agreed blocks.
- Block 3,725 sits on a run whose other blocks within 100 are unspent like it. It left the list in version 1.1.
- Six blocks left the list on December 30 for sitting on runs. Four of them (1,921, 13,812, 25,053 and 29,566) have
  the first profile: 2, 3, 10 and 7 other blocks, all spent. They are back, and they score 0.45, 0.36, 0.64 and 0.15.
  The other two (25,816 and 29,353) sit on runs whose other blocks are all unspent, and stay off.

These 33 are the blocks most likely to produce a false alarm. Block 30,250, one of December's two, was exactly this
kind of block, on a run whose other rewards were then still unspent. Block 30,256 is on the list and on the
neighboring run; all 13 of that run's other blocks within 100 have been spent.

**The rule, measured.** Dale Powell (issue #2) pointed out that the data can say how often the rule would be wrong.
Take the blocks outside every lane, which are treated as other miners' (section 3), and ask how often one of them is
unspent when the rest of its run was spent (`data/check_list.txt`):

| Blocks outside every lane that are | Blocks | Unspent | Share | And fit the counter | Unspent | Start heights | With an unspent block |
|---|---|---|---|---|---|---|---|
| on a run of three or more blocks off the list, all spent (his screen) | 11,246 | 41 | 0.36% | 168 | 0 | 1,616 | 41 |
| on a run by the rule's own test, every other block of it spent | 12,390 | 59 | 0.48% | 190 | 0 | 2,097 | 58 |
| on a run by the rule's own test, at least one other block spent (what the rule asks) | 12,894 | 210 | 1.63% | 204 | 3 | 2,172 | 118 |

So of other miners' blocks on a run that was otherwise all spent, one block in 210 to 274 is itself unspent, and
none of those that also fit the pattern's counter. Under the weaker condition the tools enforce it is one block in
61. These are rates per block, not per run: a run of ten spent blocks counts ten times. Counted by start height, one
run in 36 to 39 has such a block, and one in 18 under the weaker condition. Nor are they the chance that a block the rule keeps is another miner's. That would
also need the number of pattern blocks that cross a run, the screens share blocks, and one miner spends a run
together. (His own count, on version 1.1, was 41 of 11,241. Five more blocks pass his screen now that 30,183 is on
the list and no longer counts among their run's blocks.)

**The rule, turned on candidates.** Until December 31 the rule only kept blocks that were already on the list. His
second point was that blocks off the list had never been asked the same question.

The rule as the tools enforce it cannot answer it. Of the blocks in a lane in use that were off the list that
morning, 28 unspent ones sit on a run with at least one spent block, and the outside blocks say chance alone gives
23. With every other block of the run spent it is 13 against 7, more than chance but nothing to add a block on. The
rule keeps; it does not pick. His screen asks for more, and so did I: three or more blocks off the list with the
block's start height within 100, every one of them spent, and an extra nonce that fits the pattern's counter. A
block that passes it and is itself unspent is a candidate. There were three: 26,824, 26,866 and 30,183
(`data/check_list.txt`).

What chance gives for that screen: the 168 outside blocks that pass it stand for about 21 other miners' blocks in
the lanes, and at the outside blocks' unspent share 0.08 of them would be unspent. That figure is soft in two ways.
None of the 168 is itself unspent, which at 95% only bounds their share below 1.8%, so the fair range runs up to
about 0.6, and to about 0.9 counted by start height, since one miner spends a run together. And the lanes held 33
blocks that pass the screen where 21 are due, so the outside blocks run low here.

I added 30,183 and 26,824 (`basis = run-2026-12-31`): two blocks, where chance gives about 0.1 and at most 0.6 to
0.9. Both are on Conor Grogan's main list and on Wicked's. Block 30,183 has six run-mates, all spent, and implies
twice the rate of the fastest of them. Block 26,824 has three, all spent, and shares its start height with 26,837, a
fast pattern block already on the list.

The header alone would not have decided it, and I do not want to suggest that it did. Where a run crosses the
pattern's counter, a block of that run fits the counter too: two of 30,183's own run-mates do, and both were spent.
Eight more blocks on Conor Grogan's main list pass the same screen with readings of the same kind, 24,372 among them
with a tighter counter fit and a fast listed block beside it, and all eight were spent. What sets the two apart is
that their rewards never moved while every other block of their runs did. Their scores, 0.57 and 0.36, could not see
that, and 30,183's falls under one half when one counter neighbor is passed over.

Two blocks were left out:

- **26,866** passes the screen, but its counter fit is at an edge where 70% of other blocks would fit. For it the
  screen comes down to the run and the spends, and without the counter test chance gives as many such blocks as
  there were (6 found, 5.6 due). Of the blocks already on the list, 29,566 is the weakest on the same test (23%).
- **27,474** is the near miss. Both other lists carry it, it is unspent, it fits the counter where 3.9% of other
  blocks would, and it scores 0.56. But only two blocks share its start height within 100, both spent, 93 and 98
  heights away, and the screen asks for three. Three is the run test's own number, in the tools since version 1.1 and
  before the issue, and I have not moved it to let in one more. Fewer run-mates is less evidence against a block,
  not more, so this line is drawn by the rule and not by the evidence. Of the open questions it is the first I would
  look at again. Block 26,660 misses the screen's other number the same way: on Conor Grogan's main list, unspent,
  scoring 0.58, with one spent block on its start height exactly 100 heights away and two more just past that.

Keeping and adding are therefore not the same test. A block stays on the list with one spent run-mate. A block came
onto it only with three or more, all spent, and a counter fit. Thirty of the 33 blocks on a run would pass the
stricter test, the four put back on December 30 among them. The three that would not are 6,347, with four of five
spent, and 8,146 and 39,648, with two blocks on their start height each. (The screen counts every block off the
list, the rule only other blocks. Block 1,921 has two run-mates by the rule and a third such block by the screen.)

## 7. How the list was built

The list is not the score cut at a threshold. It started from a published list and was corrected in dated steps, each
of which I decided by hand. `inputs/changes.csv` holds all 641 changes. The starting list is not a file here:
`verify.py` works it out from today's list and the first change at each height, checks that it has 21,953 blocks
from 3 to 49,973, and replays the changes from it, in order, to today's list. That shows the history agrees with
itself.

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
| 2026-12-31 | 2 added | 22,486 | A stricter form of the run rule, turned on blocks off the list after Dale Powell's issue #2 (section 6) |

Things to know about those steps:

- **The starting list is not mine.** It is Ben Sigman's file, block for block: I compared the two key by key. (No tool
  here repeats that comparison.)
- **Several steps used spending as an input.** The 527 blocks added on December 7 had to be unspent, among other
  tests, and 8 of the 27 removed that day had been spent. The removals of December 4 and the two forced by moving
  rewards rest on spends, and so do the addition of block 14,450, the run rule and the two blocks added on
  December 31. The score does not read spending,
  but 499 of those 527 blocks are among the agreed blocks it is calibrated on (section 5).
- **The December 7 candidates came from a longer list in my own address-label data.** I did not search every block
  that day. The score of December 30 did read every block, which is how block 170 turned up: on Wicked's list only,
  cautious score 0.98 at the time, one run-mate within 100 blocks at a much lower rate. My first pass that day had
  read only the blocks Conor Grogan lists, so it missed it.
- **Version 1.2 adds two blocks and removes none.** The score was rewritten without touching the list. The two blocks
  of December 31 came on afterwards, by the stricter test of section 6 and not by the score. The scores quoted in the table above are
  those of the day, from the version 1.1 score.
- **Twelve blocks left on December 30 because of Conor Grogan's lane table.** Of the 54 blocks added or put back that
  day by the comparison, the score, the co-spend and the speed rule, 52 are on his main list (blocks 170 and 26,796
  are not).
- **Both false alarms were retired-lane blocks.** Blocks 30,178 and 30,250 were on the starting list, in lanes S5 and
  S4, long after those lanes stopped. Their rewards moved in December 2026 in another miner's sweep. A list that had
  applied the retirement table would have carried neither.
- **I applied the run test unevenly on December 30 and Eli Nagar caught it.** I removed six blocks on runs and left
  thirty-one others with the same reading, because the six were the only ones the other two lists did not all carry.
  Section 6 is the rule I should have applied to all of them.

## 8. Where the list and the score disagree

`data/open_questions.csv` has the readings of 120 blocks, picked by the rules below. It is not every difference
between the lists: a block on my list that another list lacks is there only if it sits on a run or scores below one
half. Blocks 26,796 and 28,799, on my list alone, are not in it.

- **33 on the list that sit on another miner's run** (`listed-on-a-run`), kept by the run rule. 27 are agreed by all
  three lists; four are the ones put back and two came on by the stricter test of section 6.
- **10 more on the list scoring below one half** (`listed-weak`). All 14 weak blocks imply less than 1 MH/s, 13 fit
  the counter, and all 14 are unspent, which is no surprise: being unspent is part of how most of them got on the
  list. A spend would settle any of them.
- **65 on another list and not on mine.** 38 are not in a lane in use and are other blocks by the rule in section 3
  (one of them is 47,887; nine would score one half or more if they were in a lane). One, 3,725, is an agreed block I
  removed under the run rule. Of the 26 disputed ones, 10 score below one half, 26,866 among them (section 6).
  Sixteen score one half or more: seven unspent (196, 2,172, 26,341, 26,660, 26,663, 26,668 and 27,474) and nine
  spent.
- **12 on no list.** Ten score one half or more: 164, 169, 174, 2,923 and 53,363 are unspent; 18,252, 39,657, 44,146,
  52,688 and 53,734 are spent. Block 164 also implies 1.56 MH/s over a minute, just under the speed rule, as does
  17,782, which scores 0.001. And 47,843 is outside every lane (section 3). Three of the twelve carry the label
  `borderline` on Conor Grogan's ledger, which is not his main list.

So 26 blocks that are not on my list score one half or more: 12 unspent and 14 spent. By their own scores about 5 of
the 26 should be other miners' blocks (the sum of 1 minus each score), which would mean about 4 spent; 14 are. That
is not the score failing by its own definition: over all 218 it predicts 11.7 spent and 15 are. It is the list at
work. My list was built with spending in view, so it already holds nearly every unspent block that reads well, and
what is left off it is mostly what was spent. **For a block that is not on my list, the score runs high.** The table
in section 5 shows the same selection at work, but it sorts by the lists as calibrated on, not by my list as it is
now (three of these 26 were on two of those lists), so it does not measure these 26.

Two cautions the data offer (a score that stays at one half or more under every choice of lists that leaves the
block in dispute, and no reliance on a single neighbor) leave eight of the 12 unspent ones: 164, 169, 174, 196,
26,341, 26,663, 26,668 and 53,363. **Passing those two is not proof.** The same two also pass four of the 14 spent
blocks: 18,522, 24,372, 26,679 and 39,657, the last being the known miss of section 3. And each of the eight has
something against it that this document describes elsewhere:

- 164, 169, 174 and 196 are in heights 1 to 200, where the scores are sound for the group and not block by block
  (section 9). 164 misses the counter, and 169 falls to 0.39 when two line blocks a side are read in January 2009
  instead of three.
- 26,663 and 26,668 share a start height with each other at stock rates, as 39,657 does with 39,672 (section 3). Two
  spent stock-rate blocks further off, 26,389 and 26,392, have the same start height.
- 26,341 and 53,363 were found 7 and 9 seconds after their parents. They are the only two unspent among the 24 fast
  blocks under a minute that section 6 sets aside.
- 53,363 is also read at a counter edge after block 25,735, the readings to trust least (section 5).
- 196 counts as agreed, and so goes untested, under two of the four other choices of lists; 26,341, 26,663 and 26,668
  under one.

Those eight are the open question this version leaves. I have not added them, and none should be added on its score
alone.

## 9. Limits

- **Timestamps are the miner's to set.** The implied rate depends on two of them. It is good evidence in bulk and weak
  for any single block, weakest for a block found seconds after its parent.
- **The choices were made after the fact.** The period boundaries, the rate cells, the one- and two-minute marks, the
  run distances and the crossing rule, the reach and the neighbors of the counter reading, the 100 to 1 that puts a
  block on the counter line, and the speed rule's 1.8 MH/s and one minute were all set in December 2026 with the data
  in view. `data/check_sensitivity.txt` shows how far each one moves the scores. The speed rule's two figures are not
  in that file: they belong to the list, not to the score.
- **The score is a fitted share, not a verdict.** It says what part of the disputed blocks that read like this one
  are pattern blocks, under a form with eight numbers. It cannot tell two blocks with the same readings apart, and it
  does not know that one of them was spent.
- **The score depends on what is in dispute, and it cannot read a list.** Declare other blocks agreed and the same
  readings count for something else; `score_lists_low` shows it for each block. Between about 0.2 and 0.8, a block
  on one list or none (of the three as calibrated on) is far more likely to be another miner's than its score says,
  and between 0.8 and 0.99 its score may be worth as little as 0.55 (section 5).
- **The three lists are not independent, and two of them used spending.** Mine and Wicked's both descend from the
  same public list, and both appear to have dropped spent blocks or required unspent ones. Conor Grogan's is built
  from mining data alone. "Agreed" means none of the three disputes a block, which is weaker than three independent
  confirmations.
- **Retired lanes hold more pattern-like blocks than predicted**, about twice as many at a score of one half or more,
  and more than half of the surplus sits beside a counter restart after block 25,735 (section 5). Unexplained. If
  it carries over to the lanes in use, about 30 of the 218 blocks at one half or more are other miners', not 15.
- **Only in-lane blocks beside a known other miner's block are caught by the run reading.** Two blocks of one stock
  run that both land in a lane do not count against each other (39,657, section 3).
- **The counter can hang on one neighbor.** 27 disputed blocks change side of one half when a single line block is
  taken away (`one_neighbor`). Block 25,673 is one of them, on the list by the speed rule, and 30,183 is another, on
  the list by the test of section 6.
- **c rests on two blocks** (section 4), and the levels of periods 2 and 3 on a few dozen.
- **A wrongly agreed block is trusted three times over.** It calibrates the readings, it sits on the counter line,
  and it is never a run-mate. Nothing here would catch it except a spend.
- **The run rule leans on other people's spending.** It is right as long as a miner who spent a whole run would also
  have spent the one block I keep. One lost key or one forgotten wallet breaks it for that block. Among blocks
  treated as other miners', one in 210 to 274 whose run was otherwise all spent is itself unspent, and one in 61
  under the weaker condition the tools enforce (section 6).
- **January 2009 is the weakest stretch.** Two pattern counters overlap there. (From block 1,400 to 1,915 a test on
  the whole stretch gives the same answers as the score, but for 1,408, which fits the pair and scores 0.35: section
  5.) Heights 1 to 200 hold 31 disputed
  blocks and only 6 other blocks, so the readings there are calibrated on the later days of the period (blocks 201
  to 1,999), and 29 of the
  31 score one half or more largely because that stretch holds almost nothing but the pattern. As a group that is
  sound: about 1.4 other miners' blocks are expected among the 31. Block by block it is not: four of the six other
  blocks there would themselves score one half or more (12, 78, 131 and 186; only 78 is spent). Heights 201 to 1,000 hold 20
  disputed blocks, none at one half or more. One level a covers the whole period.
- **Spending decides, eventually.** Every false alarm so far was settled by a spend, not by the header data. This list
  will be wrong about some block until that block's reward moves.

## 10. What changed in version 1.1

Eli Nagar checked version 1.0 against his own node and opened
[issue #1](https://github.com/intangiblecoins/satoshi-blocks/issues/1) with four points. All four were right.

1. **Nineteen blocks the list lacked.** They are on it now, by the speed rule.
2. **A test scored where I had said it does not apply.** Version 1.0 said nothing is concluded from the counter inside
   the restart cluster, and then scored blocks 26,815 and 26,817 as counter misses. In 1.1 the counter was not read
   from block 26,794 to block 26,818. The cluster also starts two blocks earlier than I had written.
3. **A rule applied to some blocks and not others.** Section 6, the run rule: one block left, four came back, 34 are
   flagged.
4. **Two parts of the score the documents left out.** The extra-nonce bins of the run reading and the 1% floor under
   the prior. Neither was changed in 1.1; both were written down with what they cost. Both are gone in 1.2.

Scores changed for seven blocks, all inside the cluster. The `weak` flag is now computed from the score (it was an
input), and the list has two new columns, `fast` and `on_run`.

## 11. What changed in version 1.2

Version 1.1 wrote down two faults of the score that Eli Nagar had pointed out, and left them in. Version 1.2 is the
repair I said was next, and what testing it turned up.

1. **The rate is read with the interval.** A fast block found seconds after its parent no longer counts like one found
   after ten minutes (section 3). The same holds now for the rates compared in the run reading.
2. **The extra-nonce bins are gone** from the run reading, and with them the markdown on blocks found after a
   restart. The counter's miss rate now depends on the restarts in view, which also replaces the hand-set range of
   blocks 26,794 to 26,818.
3. **The floor under the prior is gone**, because the prior is. The level is fitted for each period by the lane count.
4. **The lists no longer decide who is "other" or who can be a run-mate.** Both follow from the nonce alone. In 1.1 an
   outside block was dropped from the other miners' group if some list carried it, and a block on any list could not
   be a run-mate, so listing a block raised its neighbor's score. The lists still decide what is in dispute, and that
   turns out to matter more than anything else (section 5).
5. **The score is fitted to a count** (section 4), where 1.1 multiplied ratios calibrated on agreed blocks onto a
   prior. This is the large change. Version 1.1's number was too low across the middle of the range: of the 63 blocks
   it flagged as weak, 50 now score one half or more.
6. **Agreed blocks have no score**, there are new measures of how far a score can be trusted (`score_lists_low` with
   `score_lists_runs`, and `one_neighbor`), and the scores file has new columns (`DATA.md`).
7. **The checks are in the repository**: three tools print the comparison of forms, the test on made-up worlds, and
   the table of changed choices.
8. **Two blocks outside every lane that read like the pattern** are named: 47,843 and 47,887 (section 3).
9. **Issue #2.** Dale Powell's three checks on the list are in `tools/check_list.py` (sections 5 and 6), and a
   stricter form of the run rule was turned on blocks off the list for the first time. Blocks 26,824 and 30,183 came
   onto the list on December 31.

Among the 3,376 disputed blocks, 218 score one half or more where 149 did. The rewritten score moved no block on or
off the list. The two blocks of item 9 are the only change to it, and none left. Four agreed blocks lost the `on_run`
flag and one gained it (section 6).

The new score is not better for every block. Block 39,657, spent, scored 0.001 in version 1.1 and scores 0.96 now
(section 3), and among the same 3,376 disputed blocks fifteen spent ones score one half or more where version 1.1
had four. (Version 1.1 scored the agreed blocks too, and 18 spent ones among them reached one half. They have no
score now.)

## 12. Doing it again

`README.md` has the commands that rebuild `data/` from a node and `inputs/`. The files in `inputs/` that a node
cannot give you are judgments and snapshots:

- `inputs/list.csv`: which blocks are on the list. This is the thing being published.
- `inputs/calibration.csv`: the three lists as read on December 30, 2026. `tools/compare_lists.py` checks the
  `grogan` and `wicked` columns against those lists' own files, which you supply, and says where they have moved
  since; it writes nothing. The `mine` column is my list before the comparison.
- `inputs/changes.csv`: the dated history.

`inputs/spends.csv` (the transaction that spent each of the 19 spent rewards, its block and that block's time) can be
checked against a node with `verify.py --node`. `inputs/notes.csv` is where a hand-written chain fact can be attached to an open question; it is
empty in this version.
