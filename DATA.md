# Data dictionary

All times are UTC. All heights are block heights on the Bitcoin main chain. Files ending in `.gz` are gzipped CSV.
`data/manifest.json` records the version, the totals, the chain tip the spend status was read at, the sources, and a
content hash of every file.

## `data/satoshi_blocks.csv`

The list: 22,484 rows, one per block, in height order.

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
| `implied_mhs` | Nonce divided by seconds since the parent block, in millions of hashes a second. Empty when the block's clock is not after its parent's. |
| `score`, `score_cautious` | The two scores, 0 to 1. See METHODOLOGY.md section 4. |
| `agreed` | 1 when the block was on all three lists on December 30, 2026 (the calibration set), else 0. |
| `grogan` | The block's label on Conor Grogan's ledger at commit `ebdaaf8`: `high`, `med`, `borderline` or empty. His main list is `high` plus `med`. |
| `wicked` | 1 when the block was on Wicked's updated list on December 30, 2026, else 0. |
| `basis` | How the block came to be on this list: `seed` (on the starting list and never removed), `seed-restored` (on the starting list, removed, put back), or the rule and date that added it: `audit-2026-12-07`, `comparison-2026-12-30`, `score-2026-12-30`, `cospend-2026-12-30`, `speed-2026-12-30`. |
| `weak` | 1 when the block is not `agreed` and its `score` is below 0.5. Computed from the score. |
| `fast` | 1 when the block passes the speed rule: an active lane, and nonce / seconds since the parent of 1.8 million or more over at least 60 seconds. |
| `on_run` | 1 when the block sits on another miner's run: it shares its start height with three or more unlisted blocks within 100 at a matching rate, or with two or more of which the nearest is within 25. Such a block is on the list only because that run's other blocks were spent (METHODOLOGY.md section 6). |
| `status` | `unspent` or `spent`, at the tip in `data/tip.json`. |
| `spent_height`, `spent_txid` | For a spent reward, the block and transaction that spent it. |

`data/satoshi_pubkeys.txt` and `data/satoshi_addresses.txt` are the `pubkey` and `address` columns, one per line, in
the same order.

Totals: 1,124,202.49 BTC mined; 22,465 rewards unspent, 1,123,252.49 BTC; 19 spent, 950 BTC. Count rewards, not
address balances: people have sent coins to many of these addresses (8.15 BTC to block 170's alone). Those are not
block rewards and are not counted here.

## `data/open_questions.csv`

164 rows: every block where the list, the score and the other two lists do not line up.

| Column | Meaning |
|---|---|
| `height` | Block height. |
| `question` | `listed-on-a-run`: on this list with `on_run = 1`. `listed-weak`: on this list with `weak = 1` and not on a run. `candidate-grogan`, `candidate-wicked`, `candidate-both`: on that list (or both) and not on this one. `unlisted-fast`: on no list, in an active lane, 1.5 MH/s or more over at least a minute. `unlisted-high`: on no list, cautious score 0.5 or more. |
| `on_list` | 1 when the block is on this list. |
| `grogan`, `wicked` | As above. |
| `lane`, `lane_status` | The lane, and `active`, `retired` or `outside`. Only `active` blocks are scored. |
| `extranonce`, `implied_mhs` | As above. |
| `interval_s` | Seconds since the parent block's timestamp. |
| `counter`, `counter_fit` | `between`, `edge`, `far` or `cluster`; 1 when the extra nonce fits, 0 when it does not, empty when the counter is not read (`far`, `cluster`). |
| `run_mate` | Blocks to the nearest run-mate that one machine could share with this block; empty when there is none. |
| `run_mates_100` | How many such run-mates lie within 100 blocks. |
| `run_others_100`, `run_others_spent` | For a block on a run: how many other unlisted blocks share its start height within 100 heights, at any rate, and how many of those were spent. Empty otherwise. |
| `weak`, `fast` | As above; `weak` is empty for a block that is not on the list. |
| `score`, `score_cautious` | As above; empty when the block is not scored. |
| `status` | `unspent` or `spent`. |
| `note` | The readings in words, plus a hand-written chain fact where `inputs/notes.csv` has one. |

## `data/scores_1_54316.csv.gz`

54,316 rows: every block from 1 to 54,316, on the list or not, with every reading. Written by `tools/score.py`.

| Column | Meaning |
|---|---|
| `height` | Block height. |
| `group` | `agreed` (on all three lists at calibration), `listed` (on at least one, not all), `other` (on none, nonce outside every lane), `unlisted` (on none, nonce in a lane). |
| `period` | 1 to 5: blocks 1 to 1,999; 2,000 to 18,015; 18,016 to 25,735; 25,736 to 40,000; 40,001 to 54,316. |
| `lane`, `lane_status` | As above. |
| `extranonce`, `start_height` | The extra nonce, and the height minus it. |
| `interval_s` | Seconds since the parent block's timestamp (600 for block 1). |
| `implied_mhs` | As above. |
| `counter`, `counter_fit` | As above. `far` and `cluster` mean the counter was not read for this block. |
| `counter_chance` | The share of nearby other-miner blocks whose extra nonce the same interval would accept. |
| `counter_width` | The width of the narrowest bracketing interval, for `between`. |
| `run_mate`, `run_mates_100` | As above. |
| `run_mates_100_any_rate` | Run-mates within 100 blocks at any hash rate, including the crossings that `run_mates_100` leaves out. |
| `run_top_mhs` | The highest implied rate among the block's run-mates. |
| `txs` | 1 when the block carries a transaction beside its coinbase. |
| `clock_back` | 1 when the block's timestamp is earlier than its parent's. |
| `lr_counter`, `lr_run`, `lr_rate`, `lr_txs` | The four likelihood ratios of the plain score. |
| `prior` | The period's prior. |
| `score`, `score_cautious` | The final scores (second pass). Empty when the block's nonce is not in an active lane. |
| `pass1_score`, `pass1_cautious` | The same from the first pass. |

`data/score_report.txt` is what `tools/score.py` printed: the populations, the priors, the calibration table and the
check against spend status.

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

For each of the same 55,001 blocks, whether output 0 of its coinbase is in the UTXO set (`unspent` 1 or 0), all read
at one chain tip, which `data/tip.json` records with its hash and the time of reading. The genesis block's reward is
not spendable and reads 0.

## `inputs/`

The files a node cannot give you.

| File | Columns | Meaning |
|---|---|---|
| `list.csv` | `height`, `basis` | Which blocks are on the list. This is the judgment being published. |
| `changes.csv` | `date`, `height`, `action`, `rule`, `detail` | Every change since the starting list: `removed`, `added` or `restored`, the rule applied and the evidence. 639 rows. |
| `calibration.csv` | `height`, `mine`, `grogan`, `wicked` | The three lists as read on December 30, 2026: `mine` is this list before that day's changes. The score is calibrated on these. |
| `spends.csv` | `height`, `spent_height`, `spent_txid` | The spending transaction of each of the 19 spent rewards. |
| `notes.csv` | `height`, `note` | Hand-written chain facts appended to an open question's note. Empty in this version. |
