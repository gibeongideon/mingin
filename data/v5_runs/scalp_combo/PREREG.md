# PREREG: combined scalper (scalper + ZigZag bottom detector + matched label) (§3fk)
Written 2026-12-09T13:20:31Z, BEFORE results. Script: scripts/v5_scalp_combo.py

## Components (no parameter changed)
- **Scalper p:** the live M1 HistGB, walk-forward yearly (cached data/v5_runs/scalp_v2/p.npy).
- **P(bottom):** the ZigZag detector.
  - Features: v5_xau_turning_ml.features minus hour. Label: zigzag_swings(order 5, 1.5 ATR) + label_near(tol 3).
  - Model: HistGB(300, 0.05, 31 leaves), trailing 20,000 H1 bars.
  - Built on H1 bars resampled from the SAME OANDA M1 feed, with yearly walk-forward refits from 2012.
  - Training is cut 200 H1 bars before each test year, because ZigZag pivots are revised by later bars.
  - An H1 bar starting at T becomes usable only at T+1h (memory: cross-timeframe-resample-is-lookahead).
- **Engine:** LONG, TP2A/SL4A/240m, one trade at a time, Goat $0.34 (also raw $0.19).

## Cells
- **C0 LIVE (control):** fire when p crosses 0.60.
- **C1 GATE:** C0 fires only when P(bottom) at the last completed H1 bar is >= 0.50.
  - Control: random drop of the same number of C0 trades (1,000 draws); the gate must reach the 95th percentile.
- **C2 STACK:** the scalper model retrained (same walk-forward) with P(bottom) as an 11th feature; fire when p' crosses 0.60.
- **C3 MATCHED LABEL:** the scalper model retrained on the TRADE's own label (TP 2A before SL 4A within 240m).
  - Fire threshold = the quantile of p'' that gives the SAME number of 2012-22 fires as C0. This uses counts only, not P&L.
- **C4:** C2 + C3 (stacked features AND matched label), threshold chosen the same way.

## Windows
- Selection 2012-2022.
- Confirmation 2023 .. 2026-11-13. Already seen in §3fc/§3fj, so it is NOT virgin.

## Pass bar
- Beat C0 on bp/trade at Goat cost in BOTH windows.
- Excess over random longs, t >= 2 in confirmation.
- C1 also needs a random-drop percentile >= 95.
- Family p over C1-C4 daily excess vs C0 (controls.family_p).
- A cell that passes becomes a forward-test PROPOSAL only, on its own magic.
