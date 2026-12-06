---
name: prop-sim
description: >-
  Prop-firm challenge and funded-stage simulator for any daily return series or combination of sleeves:
  pass rate, median months to pass, daily-limit breach rate, max-loss breach rate, timeout rate, with or
  without the intraday daily guard. Presets for Goat Funded 2-step (the user's current test standard), FTMO
  and FundingPips 2-step @5% daily. Use when the user asks "will this pass a challenge", "pass rate",
  "which prop account", "how long to pass", "daily drawdown risk", "is it worth paying for funded", or when
  a new sleeve or overlay must be judged on the prop yardstick instead of Sharpe.
---

# prop-sim

Sharpe does not predict pass rate; the dial-scaled LEFT TAIL does (memory: book-shootout). Always report:
- pass %
- median months
- day %
- dd %
- time %

## Quick use
```bash
# any CSV with a date index; listed columns are combined at equal risk (each at 10% vol)
.venv/bin/python scripts/prop_sim.py <csv> BOOK,NAS --firm goat2step --dials 0.07,0.09
```
- Firms (`scripts/prop_sim.py::FIRMS`): goat2step, ftmo, fp2step5.
- Add a firm by copying its rules: targets, daily, maxloss, split, consistency.
- The daily series for the live book and the dts sleeves is `data/v5_runs/dts/combine/sleeves_daily.csv`. It has columns BOOK, PDH, NAS, BTCO and is written by `scripts/dts_combine.py`.

## Engines underneath
| need | script |
|---|---|
| challenge pass/fail, guard + cushion | `scripts/v5_gft_check.py::challenge`, `funded`, `funded_promo` |
| block-bootstrap paths (mean block 5) | `scripts/v5_lab001_check.py::paths` |
| static vs trailing max loss, buffers | `scripts/v5_lab001_buffer.py` |
| the deployed XAU+BTC book series | `scripts/v5_account_chooser_2026_10.py::xau_btc_book` |
| live guard maths | `src/v5/challenge_guards.py` (`cushion_multiplier`, NY+7 reset) |

## Rules of thumb from past runs
- **The 2% intraday daily guard** removes daily-limit failures almost entirely. Goat book: day breaches 44% → 0% at a 7% dial.
- **5% daily accounts** (FundingPips Standard, FTMO) are worth about +12pp of pass rate over 3% daily.
- **5% max-DD mandates are infeasible** at useful returns (memory: cushion-engine-5pct-dd-infeasible).
- **Test at the firm's own costs and symbols** (Goat .x suffix, $0.34 gold), not FTMO's (user rule 2026-11-28).

Validate any sleeve with /quant-validate first; prop-sim judges sizing and the left tail, not edge.
