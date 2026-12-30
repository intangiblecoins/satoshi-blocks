# Changelog

Versions of the list. Each release is a tag; `data/manifest.json` carries the version and the chain tip the spend
status was read at. Dates are UTC.

## 1.0.0 (2026-12-30)

First public version.

- 22,462 blocks, heights 1 to 54,316. 22,443 rewards unspent (1,122,152.49 BTC) at block 982,332.
- Calibrated on three lists as read on 2026-12-30: this one before that day's changes, Conor Grogan's ledger at commit
  `ebdaaf8`, and Wicked's `patoshi_blocks.csv` of 04:20 UTC.
- 148 open questions, in `data/open_questions.csv`.

## How the list reached 1.0.0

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
