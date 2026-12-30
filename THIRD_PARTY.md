# Other people's work in this repository

The code here is mine and is under the MIT license in `LICENSE`. The data and the documents are under Creative Commons
Attribution 4.0 (`LICENSE-DATA`). Three things in the data come from other people's published lists. No file of theirs
is copied here: what is here is, for each block height, whether their list carried it on the date I read it.

## Conor Grogan ([@jconorgrogan](https://github.com/jconorgrogan)), `satoshi-bitcoin-ledger`

- Source: https://github.com/jconorgrogan/satoshi-bitcoin-ledger at commit `ebdaaf8` (2026-12-30).
- What is used: the label of each block on his ledger (high, med, borderline), in the `grogan` column of
  `inputs/calibration.csv`, `data/satoshi_blocks.csv` and `data/open_questions.csv`; and his table of the block at
  which each nonce lane stops being used, in `tools/btc.py` (`LANE_LAST`).
- License: MIT. His notice:

```
MIT License

Copyright 2026 Conor Grogan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Wicked ([@w-s-bitcoin](https://github.com/w-s-bitcoin); @w_s_bitcoin on X), Patoshi Pattern

- Source: https://wickedsmartbitcoin.com/patoshi_pattern, the file `patoshi_blocks.csv` generated 2026-12-30 04:20 UTC
  (sha256 `d13761841d5a2dce0b3b19508c967d598fa3ff3716aafef73373d81981a6e02f`); the site's code is at
  https://github.com/w-s-bitcoin/wickedsmartbitcoin.
- What is used: whether each block is on his updated list (`patoshi_updated`), in the `wicked` column of the same
  three files.
- Used and referenced with his permission.

## Ben Sigman ([@bensig](https://github.com/bensig)), `patoshi-addresses`

- Source: https://github.com/bensig/patoshi-addresses at commit `414637c`, `patoshi_pubkeys_COMPLETE.csv`
  (21,953 blocks, heights 3 to 49,973). His repository credits Sergio Demian Lerner
  ([@SergioDemianLerner](https://github.com/SergioDemianLerner)), who found the pattern, and Jameson Lopp ([@jlopp](https://github.com/jlopp)), who
  curated the block list.
- What is used: his list was my starting point. A row of `inputs/list.csv` whose `basis` is `seed` or `seed-restored`
  is a block that was on it. Every key and address here is read from the chain, not from his file.
