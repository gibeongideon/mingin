# PREREG: scalper re-backtest and improvement (§3fj)
Written 2026-12-09T13:13:33Z, BEFORE results. Script: scripts/v5_scalp_v2.py

## Why
The user asked to "backtest the scalper again and improve if possible". Live record so far:
- 360626 (s account): 8 trades, -0.13R.
- 360631 (raw account): 5 trades, +0.27R.

Both are far too few to judge (they need about 1,000-3,300 trades).

## Data and model
- OANDA XAUUSD M1, 2007 .. 2026-11-13.
- The LIVE model unchanged: HistGB with 10 features (ml_features), target TP1A before SL1A within 240 min.
- Yearly expanding walk-forward refits from 2012, purged, train on every 5th row.
- Engine (v5_scalp_detector.run_detector): LONG ONLY, TP 2A / SL 4A, 240-min cap, enter at the next bar open.

## Cells (8, one family)
- Entry: p crosses UP through thr, with thr in {0.55, 0.60 (= LIVE), 0.65, 0.70}.
- Size: FLAT (live) or LIN, where w = clip((p - 0.5) / 0.1, 0.5, 2), normalised to mean 1 within the cell.

## Costs (per side, round trip in bp at the trade price)
- **GOAT $0.34 (the judging cost, user rule).**
- Switch-s $0.24.
- Switch raw $0.19 (spread ~$0.12 + $0.07 commission).

## Windows
- Selection = 2012-2022 walk-forward OOS.
- Confirmation = 2023-01-01 .. 2026-11-13. This was part of §3fc's 2019-26 holdout, so it is NOT virgin data. Say so.
- 2026 YTD is reported separately.

## Pass bar
- A cell must beat the LIVE cell (thr 0.60 FLAT) on mean bp/trade at Goat cost in BOTH selection and confirmation.
- Its excess over random long entries (run_pool, the same days) must have t >= 2 in confirmation.
- Family: gross max-stat over the 8 cells' daily P&L minus the random-long daily P&L (controls.family_p).
- If no cell beats the LIVE cell, keep the live bot unchanged.
