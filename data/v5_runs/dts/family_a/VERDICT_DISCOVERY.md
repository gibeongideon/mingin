# Family A: discovery verdict (written 2026-12-06, BEFORE any holdout is opened)

## Addendum 1: index cost model corrected

The fixed point spread first used was the 2026 census value, which overcharged early years about 4×. It was replaced by census basis points applied to price:

| Index | bp |
|---|---|
| US500s | 1.94 |
| USTECs | 0.64 |
| US30s | 0.49 |
| US2000s | 4.68 |

The grid, the pass bar and the selection rule are unchanged. Report: `report_idx.txt`, cells in `cells_idx.csv`.

## Passes the discovery bar

There is one passer: **NAS100 `OR60_atr1_EOD_v0`**.
- Rule: 60-minute opening range; long on the first 5-minute close above it; stop at entry − 1× ATR(14 session bars); no target; flat 15:55.
- Results:
  - net Sharpe +0.85, +0.61 at 2× cost
  - H1 +0.32, H2 +1.36
  - family max-stat p 0.005 (192 cells)
  - EV +0.211R against a +0.087R drift baseline
  - 3,083 trades, 2003-2025

## Fails the bar

| Candidate | Why it fails |
|---|---|
| Stocks (real-share) | Best net t +2.74, family p 0.120. EV is below the drift baseline: a 2024-25 bull artifact. |
| Stocks (CFD) | All negative. |
| SPX500 | Best net p 0.122. |
| US30 | Net about +0.5 but EV ≈ drift (0.130 vs 0.134); p 0.224. |
| US2000 | p 0.717. |
| 4-index book | Best net p 0.697; the averaging dilutes the NAS100 effect. |
| SHORT / BOTH, SIP overlays | Negative net. SIP relvol is real-share +0.39 but fails at 2× cost. |

## Family E input (frozen)

`OR60_atr1_EOD_v1.5`, the best 4-index-book cell by discovery net Sharpe.

## Holdout to open once

NAS100 `OR60_atr1_EOD_v0`, 2025-11-14 .. 2026-11-13.

## Family E: discovery verdict (written before its holdout)

**Pre-registered frozen cell `OR60_atr1_EOD_v1.5`:**
- Family max-stat p 0.097 across 28 instrument-sessions, so it FAILS the strict p < 0.05 family bar.
- These instruments individually meet the per-instrument bar: BTC +0.79, SPX +0.62, XAU(NY) +0.47, US30 +0.37, NAS +0.30.
- FX, oil, JP225, AU200, UK100 and all London opens fail.

**EXPLORATORY (not pre-registered):** the NAS100 survivor cell `OR60_atr1_EOD_v0` on the same panel.
- BTC: net +1.25, 2× +0.85, H1 +1.56, H2 +0.83, family p 0.000.

**Holdout opened once for:**
- the frozen cell on BTC / SPX / XAU / US30 / NAS
- the NAS cell on BTC / DE30_NY / US30 / XAU
