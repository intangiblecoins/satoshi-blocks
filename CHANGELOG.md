# Changelog

Versions of the list. Each release is a tag; `data/manifest.json` carries the version and the chain tip the spend
status was read at. Dates are UTC.

## 1.3.0 (2027-01-01)

A time for each spend, and the list as a web page. No block, score or spend status changed.

- **`inputs/spends.csv` has a new column, `spent_time_utc`**: the timestamp of the block each spending transaction is
  in. The file already named that block. The chain table here ends at block 55,000 and 13 of the 19 spends are in
  later blocks (56,173, 56,180 and 69,714), so the date of a spend could not be read from this repository alone.
- `tools/extract_chain.py spends` writes the column from your node. `verify.py` checks it offline against the chain
  table for the six spends in blocks that table holds, and with `--node` against your node for all 19.
- **`tools/dashboard.py` draws the list as one web page**, `dashboard.html`, from the files here: the totals, charts of
  the three readings, the comparison with the other lists, the score's bands, a lookup of any block from 1 to 54,316,
  the open questions and every spend. Standard library only. The page carries its own data, asks the network for
  nothing, and prints no public key and no address.
- Nothing else moved: the list, the scores and the spend status are those of 1.2.0, read at the same tip.

## 1.2.0 (2026-12-31)

The score, rewritten, and two blocks added after issue #2.

- **22,486 blocks** (was 22,484). 22,467 rewards unspent (1,123,352.49 BTC) at block 982,359.
- **Blocks 26,824 and 30,183 added** on December 31, after Dale Powell proposed in
  [issue #2](https://github.com/intangiblecoins/satoshi-blocks/issues/2) to turn the run rule on blocks that were not
  on the list. The test they passed is stricter than the one that keeps a block: each is unspent, fits the pattern's
  counter, and sits on a run of three or more other blocks that were all spent. Both are on Conor Grogan's main list
  and on Wicked's. By the count of blocks outside the lanes, other miners should have left about 0.1 such blocks
  unspent, at most 0.6 to 0.9. Two more stay open questions: 26,866 passes the same test with a counter fit that says
  little, and 27,474 misses it with two such blocks where three are asked (METHODOLOGY.md section 6). The rewritten
  score moved no block on or off the list.
- **`tools/check_list.py` and `data/check_list.txt`**: his three checks on the list, none of which feeds the score.
  The two counters of blocks 1,400 to 1,915 tested on the whole stretch (57 of the 58 unlisted blocks there break the
  pair, and the score gives the same answers but for 1,408, which fits and scores 0.35); the run rule measured on
  blocks outside every lane (one block in 210 to 274 is unspent where the rest of its run was spent, one in 61 under
  the condition the tools enforce); and a count by elimination of the unspent blocks still missing (about 20, give or
  take 42).
- **The rate is read with the interval** (Eli Nagar's point in issue #1): 2 MH/s over ten minutes and 2 MH/s over five
  seconds are no longer the same reading, in the rate reading and in the run reading alike.
- **The extra-nonce bins are gone** from the run reading (his point too), and the counter's miss rate now depends on
  the restarts in view, which replaces the hand-set range of blocks 26,794 to 26,818.
- **"Other" and "run-mate" no longer depend on any list.** An other block is one whose nonce is not in a lane in use;
  only an other block can be a run-mate. In 1.1, listing a block could raise its neighbor's score.
- **The score is fitted to a count.** The blocks outside the lanes in use say how many other miners' blocks to expect
  inside them at each level of the readings, and a form with eight fitted numbers turns what the lanes hold beyond
  that into a share for each disputed block. No prior, and so no floor under it. The form was picked from a family of
  20 by cross-validated likelihood, a rule that does not read spending; I had seen spending comparisons before I
  settled on that rule. 1.1's number was too low across the middle of the range.
- **Only blocks in dispute have a score** (3,376: in a lane in use and not on all three lists as they stood when the
  score was calibrated). 218 score one half or more (149 in 1.1). 14 blocks on the list are `weak` (63 in 1.1). All 19
  blocks the speed rule added score 0.88 or more (four were under one half).
- **Not every score is better.** Among the same 3,376 disputed blocks, fifteen spent ones score one half or more (four
  in 1.1). For a block that is not on the list the score runs high, and each score now comes with measures of how far
  it can be trusted: `score_lists_low`, the lowest of the score and the scores under four other choices of lists (with
  `score_lists_runs`, how many of those choices scored the block at all), and `one_neighbor`, set when passing over
  one neighbor on the counter line moves the score across one half.
- **Checks on the score, in `data/score_report.txt` and three more `data/check_*.txt` files**, each printed by a tool in the
  repository: found against expected by band, period and kind of counter reading; other miners' nonces across the 21
  never-used lanes; the retired lanes; what the lists know and the score does not; spending; the 20 forms; the whole
  method on made-up worlds with a known answer; the whole method with each hand-set choice changed (44 runs). One
  check does not come out clean. The retired lanes hold about as many blocks as predicted in all, but 28 that would
  score one half or more where 12.9 are predicted (METHODOLOGY.md section 5).
- **Two blocks outside every lane that read like the pattern** are named: 47,843 and 47,887.
- **The run rule is stated as the tools enforce it**: a listed block on another miner's run stays only if at least one
  of that run's other blocks within 100 heights was spent. The 1.1.0 entry below says "that run's other blocks were
  spent and it never was", which is what the data show for 32 of the 33 blocks (for block 6,347, four of five) but is
  more than the rule requires. `verify.py` checks the speed rule for every block from 1 to 54,316 and the run rule for
  the blocks on the list, not "the two rules for every block".
- **`data/open_questions.csv` is described as what it is**: 120 blocks picked by stated rules, not every difference
  between the lists.
- Data: `data/scores_1_54316.csv.gz` has new columns (`rate_cell`, `restarts_in_view`, `on_line`, `log10_l`,
  `stands_for`, `as_if_disputed`, `score_lists_low`, `score_lists_runs`, `one_neighbor`), a new meaning for `group`
  (`other`, `agreed`, `disputed`) and for `run_mate` (within 100 only), and no longer has `lr_txs`, `prior`,
  `pass1_score` or `pass1_cautious`. New files `data/score_fit.json` and four `data/check_*.txt`. A new value of `basis`,
  `run-2026-12-31`. `data/satoshi_blocks.csv`
  has new columns `score_lists_low`, `score_lists_runs` and `one_neighbor`, `agreed` now comes before `score`, and its
  score columns are empty for agreed blocks. `on_run` is now 33 blocks (34): four agreed blocks no longer count as
  sitting on a run, one more does, and the two new blocks sit on runs. `data/open_questions.csv` has 120 rows (164), four new columns and one new
  category.
- `verify.py` re-derives every score from its own row's ratios and the fitted numbers, checks that the likelihood has
  zero slope at those numbers, compares the report character for character, and tests the fitting routine on made-up
  data. It also rebuilds the header hash of every block with one transaction (53,683 of the 55,001) from the chain
  table's own row and checks it against its difficulty, with no node, and prints `data/check_list.txt` again to compare. With `--node` it now checks the spend status of
  all 55,001 rewards, not only the list's, and that the recorded tip is on your chain. `tools/score.py` has `--agreed`
  and `--run-mates` for sensitivity runs; `--one-pass` and `--drop-wicked` are gone.

## 1.1.1 (2026-12-31)

A correction to the README. No block, score or data file changed: the files in `data/` and `inputs/` are those of
1.1.0, and `data/manifest.json` still says 1.1.0.

- Version 1.1.0 said that 44 of the 47 blocks of January 23 to 26, 2009 which Conor Grogan's ledger sets aside and
  mine keeps climb on an extra-nonce line "of their own", and read that as a second counter beside the first. They
  do climb, but the line is not their own. At those heights (1,403 to 1,921) the 409 blocks on his own main list sit
  on exactly two rising extra-nonce lines, and the 47 sit on those same two: two lines hold 455 of the 456 blocks
  together, and of 47 blocks drawn at random from those on no list there, 2 at most. That is a better reason to keep
  them, and a different one.

## 1.1.0 (2026-12-30)

After [issue #1](https://github.com/intangiblecoins/satoshi-blocks/issues/1), in which Eli Nagar checked version 1.0
against his own node and raised four points. All four were right.

- **22,484 blocks** (was 22,462). 22,465 rewards unspent (1,123,252.49 BTC) at block 982,359.
- **The speed rule** (his): a block in an active lane that implies 1.8 MH/s or more over at least a minute is on the
  list. 19 blocks added, all unspent, among them block 26,796, which no other list carries.
- **The run rule**, applied to every block and not only to some: a block on another miner's run stays only when that
  run's other blocks were spent and it never was. Block 3,725 removed; blocks 1,921, 13,812, 25,053 and 29,566, removed
  on December 30, put back; 34 blocks flagged `on_run`.
- **The score no longer reads the counter inside the restart cluster**, blocks 26,794 to 26,818 (1.0 said it did not
  apply there and scored it anyway; the cluster also starts two blocks earlier than 1.0 said). Seven scores changed,
  all inside the cluster.
- **Two parts of the score are now documented**: the extra-nonce bins of the run reading and the 1% floor under the
  prior, each with what it costs. Neither was changed.
- Data: new columns `fast` and `on_run` in `data/satoshi_blocks.csv`; `weak` is computed from the score and no longer
  an input (63 blocks, was 58); `data/open_questions.csv` has 164 rows, two new categories (`listed-on-a-run`,
  `unlisted-fast`) and five new columns; `inputs/list.csv` lost its `weak` column.
- `verify.py` checks the two rules for every block.

## 1.0.0 (2026-12-30)

First public version.

- 22,462 blocks, heights 1 to 54,316. 22,443 rewards unspent (1,122,152.49 BTC) at block 982,332.
- Calibrated on three lists as read on 2026-12-30: this one before that day's changes, Conor Grogan's ledger at commit
  `ebdaaf8`, and Wicked's `patoshi_blocks.csv` of 04:20 UTC.
- 148 open questions, in `data/open_questions.csv`.

## How the list reached this point

Every change is a row of `inputs/changes.csv`, with its reason.

| Date | Removed | Added | Blocks | What happened |
|---|---|---|---|---|
| | | | 21,953 | The starting list: Ben Sigman's `patoshi_pubkeys_COMPLETE.csv`, blocks 3 to 49,973. |
| 2026-12-04 | 4 | | 21,949 | Blocks 24,504, 34,813, 35,573 and 35,599: each reward was spent in one transaction with other miners' rewards from its own extra-nonce run. |
| 2026-12-05 | 3 | | 21,946 | Block 30,178's reward moved at block 978,871. It and blocks 30,150 and 30,169 sit exactly on stock-client runs and off the pattern's counter. |
| 2026-12-07 | 27 | 527 | 22,446 | A full audit against the counter and the run test. The additions extend the list from block 49,973 to block 54,316 and include blocks 1 and 2. |
| 2026-12-07 | 1 | | 22,445 | Block 30,250's reward moved at block 979,184. It sits where the pattern's counter crosses another miner's run. |
| 2026-12-30 | 12 | 8 | 22,441 | Compared with Conor Grogan's ledger and Wicked's list. Twelve blocks were in a nonce lane after it was retired; eight sat inside the counter with no run-mate. |
| 2026-12-30 | 6 | 25 | 22,460 | Scored every disputed block. Added 25 at a cautious score of 0.9 or more (two of them, 166 and 30,129, removed on December 7 and put back). Removed six on dense stock runs at a matching hash rate. Flagged 58 as weak. |
| 2026-12-30 | | 2 | 22,462 | Block 170: cautious score 0.98, on Wicked's list only, missed earlier that day because only the blocks on Conor Grogan's list had been read. Block 14,450: spent at block 56,173 in one transaction with nine rewards on the list. |
| 2026-12-30 | 1 | 4 | 22,465 | The run rule both ways. Block 3,725 out: it sits on a run whose other three blocks are unspent like it. Blocks 1,921, 13,812, 25,053 and 29,566 back: every other block of each one's run was spent. |
| 2026-12-30 | | 19 | 22,484 | The speed rule: blocks 178, 188, 189, 190, 25,673, 25,735, 25,817, 25,823, 26,335, 26,796, 26,815, 26,817, 26,881, 37,782, 37,783, 37,793, 48,308, 50,878 and 51,479. |
| 2026-12-31 | | 2 | 22,486 | A stricter form of the run rule, turned on blocks off the list after Dale Powell's issue #2: blocks 26,824 and 30,183, each unspent, fitting the counter, on a run of three or more other blocks that were all spent. |
