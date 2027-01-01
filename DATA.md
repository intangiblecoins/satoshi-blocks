# Data dictionary

All times are UTC. All heights are block heights on the Bitcoin main chain. Files ending in `.gz` are gzipped CSV.
`data/manifest.json` records the version, the totals, the chain tip the spend status was read at, the sources, and a
content hash of each of 19 files: 14 in `data/` and the five in `inputs/`. For a `.gz` file the content hash is of the
unzipped contents. `data/SHA256SUMS` has the checksums of the same 19 files as stored, and of the manifest.

## `data/satoshi_blocks.csv`

The list: 22,486 rows, one per block, in height order.

| Column | Meaning |
|---|---|
| `height` | Block height. |
| `time_utc` | The block's timestamp. |
| `block_hash` | The block's hash. |
| `coinbase_txid`, `vout` | The outpoint of the block reward. `vout` is always 0. |
| `value_btc` | The reward: 50 BTC, plus fees in the four blocks whose transactions paid any. |
| `pubkey` | The 65-byte uncompressed public key the reward is locked to, in hex. |
| `address` | The address form of that key (base58, version 0). A display convention: see the note in the README. |
| `nonce` | The header nonce, as an unsigned integer. |
| `extranonce` | The extra nonce from the coinbase input script. |
| `lane` | The nonce lane, `S0`, `S2`, `S3`, `S4` or `S5`. |
| `implied_mhs` | Nonce divided by seconds since the parent block, in millions of hashes a second. Empty when the block's clock is not after its parent's. Block 1, which came five days after the genesis block, is given a nominal 600 seconds. |
| `agreed` | 1 when the block was on all three lists as read on December 30, 2026, taking mine as it stood before that day's changes; else 0 (the block is then "disputed"). 24 blocks I added afterwards (22 that day, two the day after) are on all three lists now and still count as disputed. |
| `score`, `score_cautious` | For a disputed block: the fitted share of pattern blocks among disputed blocks that read like it, 0 to 1, and the same taken two standard errors low. Not a verdict on the block: it does not read spending, and for a block that is not on this list it runs high. Empty for an agreed block, which has no score. See METHODOLOGY.md section 4. |
| `score_lists_low` | For a disputed block: the lowest of its `score` and the scores it gets when "agreed" is taken from any two of the three lists, or from Conor Grogan's alone, instead of from all three. A choice under which the block itself counts as agreed gives it no score and is left out. Never above `score`. Empty for an agreed block. |
| `score_lists_runs` | For a disputed block: how many of those four other choices leave it in dispute and so score it, 0 to 4. A low number means `score_lists_low` tested little. Empty for an agreed block. |
| `one_neighbor` | For a disputed block: 1 when its score crosses one half if the nearest counter-line block on one side is taken away. Empty for an agreed block. |
| `grogan` | The block's label on Conor Grogan's ledger at commit `ebdaaf8`: `high`, `med`, `borderline` or empty. His main list is `high` plus `med`. |
| `wicked` | 1 when the block was on Wicked's updated list on December 30, 2026, else 0. |
| `basis` | How the block came to be on this list: `seed` (on the starting list and never removed), `seed-restored` (on the starting list, removed, put back), or the rule and date that added it: `audit-2026-12-07`, `comparison-2026-12-30`, `score-2026-12-30`, `cospend-2026-12-30`, `speed-2026-12-30`, `run-2026-12-31`. |
| `weak` | 1 when the block is disputed and its `score` is below 0.5. Computed from the score. |
| `fast` | 1 when the block passes the speed rule: an active lane, and nonce / seconds since the parent of 1.8 million or more over at least 60 seconds. The test is on the whole numbers, not on the rounded `implied_mhs`. Block 1 is tested with its nominal 600 seconds. |
| `on_run` | 1 when the block sits on another miner's run: `run_mates_100` in the scores file is 3 or more, or it is 2 or more and `run_mate` is 25 or less. A match read as two counters crossing leaves no run-mates, so no flag. A block with this flag stays on the list only if at least one of that run's other blocks within 100 heights was spent; for 32 of the 33 all of them were, and all 33 rewards are themselves unspent (METHODOLOGY.md section 6). |
| `status` | `unspent` or `spent`, at the tip in `data/tip.json`. |
| `spent_height`, `spent_txid` | For a spent reward, the block and transaction that spent it. |

`data/satoshi_pubkeys.txt` and `data/satoshi_addresses.txt` are the `pubkey` and `address` columns, one per line, in
the same order.

Totals: 1,124,302.49 BTC mined; 22,467 rewards unspent, 1,123,352.49 BTC; 19 spent, 950 BTC. Count rewards, not
address balances: people have sent coins to many of these addresses (8.15 BTC to block 170's alone). Those are not
block rewards and are not counted here.

## `data/open_questions.csv`

120 rows, picked by the rules under `question`. It is not every difference between the lists: a block on this list
appears only if it is flagged `on_run` or `weak`. Every block that Conor Grogan's main list or Wicked's carries and
this list does not is here, and so are a few blocks on none of the three.

| Column | Meaning |
|---|---|
| `height` | Block height. |
| `question` | `listed-on-a-run`: on this list with `on_run = 1`. `listed-weak`: on this list with `weak = 1` and not on a run. `candidate-grogan`, `candidate-wicked`, `candidate-both`: on that list (or both) and not on this one. `unlisted-fast`: on none of the three lists (a `borderline` label on Conor Grogan's ledger does not count as being on his list), in an active lane, 1.5 MH/s or more over at least a minute. `unlisted-high`: on none, score 0.5 or more, and not already `unlisted-fast`. `other-reads-as-pattern`: on none, nonce not in a lane in use, and `as_if_disputed` 0.99 or more. The first category that fits is the one given. |
| `on_list` | 1 when the block is on this list. |
| `grogan`, `wicked` | As above. |
| `lane`, `lane_status` | The lane, and `active`, `retired` or `outside`. `lane` is empty for a block outside every lane. Only `active` blocks that are not agreed are scored. |
| `extranonce`, `implied_mhs` | As above. |
| `interval_s` | Seconds since the parent block's timestamp. |
| `counter`, `counter_fit` | The extra nonce is read against the nearest counter-line block before and the nearest after (the three nearest on each side below block 2,000), within 150 heights. `between`: some pair of them, one before and one after, is in rising order, and the extra nonce fits if it lies within any such pair, ends included. `edge`: no pair is in order, so the counter restarted between them, and the extra nonce fits if it is at or above the nearest earlier block's or at or below the nearest later block's. `far`: not read, because one side has no counter-line block within 150 heights. `counter_fit` is 1 when the extra nonce fits, 0 when it does not, empty when the counter is not read. |
| `run_mate` | Blocks to the nearest run-mate within 100; empty when there is none there, or when the match is read as two counters crossing. A run-mate is an other block with the same start height. |
| `run_mates_100` | How many run-mates lie within 100 blocks; 0 when the match is read as a crossing. |
| `run_others_100`, `run_others_spent` | For a block on a run: how many other blocks share its start height within 100 heights, at any rate, and how many of those were spent. Empty otherwise. |
| `weak`, `fast` | As above; `weak` is empty for a block that is not on the list. |
| `score`, `score_cautious`, `score_lists_low`, `score_lists_runs`, `one_neighbor` | As above; empty when the block is not disputed. |
| `as_if_disputed` | For an other block: the score its readings would get if its nonce were in a lane in use. Empty otherwise. |
| `status` | `unspent` or `spent`. |
| `note` | The readings in words, plus a hand-written chain fact where `inputs/notes.csv` has one. |

## `data/scores_1_54316.csv.gz`

54,316 rows: every block from 1 to 54,316, on the list or not, with every reading. Written by `tools/score.py`.

| Column | Meaning |
|---|---|
| `height` | Block height. |
| `group` | `other`: nonce not in a lane in use at this height (28,659 blocks), whatever any list says. `agreed`: in a lane in use and on all three lists as read on December 30, 2026, mine as it stood before that day's changes (22,281). `disputed`: in a lane in use and not agreed (3,376). |
| `period` | 1 to 5: blocks 1 to 1,999; 2,000 to 18,015; 18,016 to 25,735; 25,736 to 40,000; 40,001 to 54,316. |
| `lane`, `lane_status` | As above. |
| `extranonce`, `start_height` | The extra nonce, and the height minus it. |
| `interval_s` | Seconds since the parent block's timestamp (600 for block 1). |
| `implied_mhs` | As above. |
| `rate_cell` | The cell of the rate reading: `short`, `mid` or `long` (the interval is under 60 seconds, 60 to 119, or longer), a slash, and the rate (`lt5.5` to `ge7`: log10 of hashes a second); or `clock` when there is no rate. |
| `counter`, `counter_fit` | As above. `far` means the counter was not read for this block. |
| `counter_chance` | How often a nearby other block's extra nonce would be accepted by the same interval: (fits + 1) / (blocks + 2) over up to 400 other blocks on each side, so never zero. Empty when the counter is not read. |
| `counter_width` | For a `between` reading that fits: the width of the narrowest interval the extra nonce sits in. Empty otherwise. |
| `restarts_in_view` | How many times the counter falls among the six counter-line blocks around this one: 0, 1, or 2 for two or more. |
| `on_line` | 1 when the block is on the counter line: agreed, or a disputed block that the rate and run readings alone put at 100 to 1 or better. |
| `run_mate`, `run_mates_100` | As above. |
| `run_mates_100_any_rate` | Run-mates within 100 blocks at any hash rate, including the crossings that `run_mates_100` leaves out. |
| `run_top_mhs` | The highest rate, held over a minute or more, among the other blocks within 100 with the same start height; empty when there is no such block or none with a rate held that long. A block that implies more than three times that (and more than 1 MH/s), itself over a minute or more, is read as a crossing. |
| `txs` | 1 when the block carries a transaction beside its coinbase. Not a reading. |
| `clock_back` | 1 when the block's timestamp is earlier than its parent's. |
| `lr_counter`, `lr_run`, `lr_rate` | The three ratios. `lr_run` and `lr_rate`: the share of agreed blocks in the same period that read this way over the share of other blocks that do. `lr_counter`: for a fit, the fit rate of counter-line blocks in the same period with as many restarts in view, over `counter_chance`; for a miss, the two miss rates in the same order; 1 when the counter is not read. A block's own count is taken out first, and half a count is added to each cell (METHODOLOGY.md sections 3 and 4). |
| `log10_l` | The base-10 logarithm of their product. Not used by the score, which weighs the ratios separately. |
| `stands_for` | For an other block: how many other miners' blocks in the lanes in use at its height it stands for, lanes x 2500 / (65536 - lanes x 2500). Empty otherwise. |
| `as_if_disputed` | For an other block: the score its readings would get in a lane. Empty otherwise. |
| `score`, `score_cautious`, `score_lists_low`, `score_lists_runs`, `one_neighbor` | For a disputed block, as above. Empty otherwise. |

`data/score_fit.json` holds the eight fitted numbers of the lane count (`numbers` and `values`: a level for each
period, `b_run`, `b_rate_counter`, `c`), their covariance and the group sizes. A disputed block's score is
g / (1 + g) with ln g = its period's level + b_run x ln(lr_run) + b_rate_counter x ln(lr_rate x lr_counter) + c if
its counter is `far`; `verify.py` redoes every score that way.

`data/score_report.txt` is what `tools/score.py` printed: the groups, the readings, the fit, and the checks (found
against expected by band, period and kind of counter reading; the spread of other blocks over the never-used lanes;
the retired lanes; what the lists know and the score does not; spending).

`data/check_forms.txt`, `data/check_known_answer.txt` and `data/check_sensitivity.txt` are what the three
`tools/check_*.py` printed: the 20 forms the lane count could have taken and the rule that picked one; the whole
method rerun on made-up worlds where the answer is known; and the whole method rerun with each hand-set choice
changed. `verify.py` checks their checksums and does not rerun them.

`data/check_list.txt` is what `tools/check_list.py` printed: three checks on the list that Dale Powell proposed in
issue #2. The two counters of blocks 1,400 to 1,915, tested on the whole stretch; how often a block treated as
another miner's is itself unspent when the rest of its run was spent, and what the same screens find among blocks
off the list; and a count by elimination of the unspent blocks still missing.
It takes a few seconds, and `verify.py` prints it again and compares.

## `data/chain_0_55000.csv.gz`

55,001 rows: blocks 0 to 55,000 as read from Bitcoin Core by `tools/extract_chain.py`.

| Column | Meaning |
|---|---|
| `height`, `hash`, `time`, `nonce`, `tx_count` | From the block. `time` is Unix seconds. |
| `coinbase_txid` | The coinbase transaction's id. |
| `coinbase_script` | The coinbase input script, in hex. |
| `extranonce` | Its second push, little-endian. |
| `outputs` | How many outputs the coinbase has (always 1 in this range). |
| `out_type`, `pubkey`, `address` | The first output's type (always `p2pk` in this range), key and address form. |
| `value_sat` | The first output's value in satoshis. |

## `data/coinbase_status.csv.gz` and `data/tip.json`

For each of the same 55,001 blocks (`height`, `coinbase_txid`, `vout`), whether output 0 of its coinbase is in the
UTXO set (`unspent` 1 or 0), all read at one chain tip, which `data/tip.json` records with its hash and the time of reading. The genesis block's reward is
not spendable and reads 0.

## `inputs/`

The judgments, snapshots and notes a node cannot give you, and the spend records. (Given the heights in `spends.csv`,
`tools/extract_chain.py spends` finds the spending transactions, and the times of their blocks, on a node again.)

| File | Columns | Meaning |
|---|---|---|
| `list.csv` | `height`, `basis` | Which blocks are on the list. This is the judgment being published. |
| `changes.csv` | `date`, `height`, `action`, `rule`, `detail` | Every change since the starting list: `removed`, `added` or `restored`, the rule applied and the evidence. 641 rows. |
| `calibration.csv` | `height`, `mine`, `grogan`, `wicked` | The three lists as read on December 30, 2026: `mine` is this list before that day's changes. A block in a lane in use and on all three is "agreed"; the readings are calibrated on those. |
| `spends.csv` | `height`, `spent_height`, `spent_txid`, `spent_time_utc` | The spending transaction of each of the 19 spent rewards, the block it is in, and that block's timestamp (new in version 1.3). |
| `notes.csv` | `height`, `note` | Hand-written chain facts appended to an open question's note. Empty in this version. |
