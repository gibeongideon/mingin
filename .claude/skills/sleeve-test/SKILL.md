---
name: sleeve-test
description: >-
  The book yardstick: does a candidate strategy's daily return series EARN A SLOT in the live book
  (BOOK = XAU+BTC champion, NAS = NAS100 ORB)? Reports correlation to every live sleeve, the Sharpe-3
  headroom rho < (s/3)^2, the equal-risk combined Sharpe with and without it, the matched-vol paired t,
  the last-12-month slice and the Goat 2-step pass rate. Use when the user asks "does this improve the
  book", "should we add this", "diversifier", "path to Sharpe 3", "is this sleeve worth running", or after
  any strategy passes /quant-validate and before it is deployed.
---

# sleeve-test

Standalone Sharpe is the wrong question. A sleeve is worth what it ADDS at equal risk (RANK #2, #26).

## Run
```bash
.venv/bin/python scripts/sleeve_test.py path.csv:COLUMN               # vs the live BOOK+NAS
.venv/bin/python scripts/sleeve_test.py path.csv:COLUMN --base BOOK   # vs the book alone
.venv/bin/python scripts/sleeve_test.py --self-test                   # NAS on BOOK: 1.47 -> 1.89, t +1.85, Goat 88.0 -> 98.2%
```
- The CSV must hold daily NET returns (after the venue's cost and swap) with a date index, and 0 on flat days.
- The live sleeves come from `data/v5_runs/dts/combine/sleeves_daily.csv` (BOOK, PDH, NAS, BTCO, 2016-01 → 2026-11). Rebuild it with `scripts/dts_combine.py` when the live book changes.

## Reading the result
- **Residual alpha (HAC t):** the Newey-West OLS of the candidate on the base sleeves (§3ff, borrowed from tradermonty). It answers "is there return the book doesn't explain". It is necessary but NOT sufficient: NAS has HAC t +4.40 but a matched-vol t of only +1.85. The slot bar stays the matched-vol t.
- **EARNS A SLOT:** matched-vol t ≥ 1.65 against the base. Propose a forward test on a demo account (/mt5-deploy). It is not proof.
- **LEAD:** t between 1.0 and 1.65. **NO SLOT:** t below 1.0, even with a high standalone Sharpe.
- **Headroom:** a candidate whose correlation to the base is above (s/3)² cannot help reach Sharpe 3, however good it looks alone.
- The candidate must already have passed /quant-validate. This test judges fit, not edge, and selection on in-sample combinations inflates it.

## Known results
- NAS on BOOK: EARNS A SLOT (t +1.85).
- BTC-ORB on BOOK+NAS: NO SLOT (t +0.32; correlation 0.09 against a headroom of 0.087).
