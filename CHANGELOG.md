# Changelog

Versions of the list. Each release is a tag; `data/manifest.json` carries the version and the chain tip the spend
status was read at. Dates are UTC.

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
