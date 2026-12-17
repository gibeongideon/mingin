---
name: candle-clock
description: >-
  XAUUSD candle-structure study by HOUR, with no ML: every H1 candle is coded into a fixed alphabet (direction,
  body, wick side, size vs that hour's norm, relation to the prior bar, close location, shape) on the New York
  clock. It counts what follows each code at each hour (next 1/3/6h return, next-hour range, which side of the
  bar breaks first on the M5 path), with the repo's controls built in. Gives an hour-by-hour atlas, a scan for
  REPEATED behaviour with a pre-registered pass bar, and a live "what does the last candle imply now". Use when
  the user asks "what does gold do at 3am / at the NY open", "candle behaviour by hour", "does a doji at X
  repeat", "candle structure", "hourly pattern", "what usually happens after this candle", or brings an
  hour-of-day / candle-shape idea.
---

# candle-clock

This skill counts what happens after each kind of candle at each hour. There is no model and nothing to overfit; the risk is in reading the counts, so every count is printed beside the control that has killed this kind of pattern before.

```bash
python scripts/candle_clock.py atlas [--since 2015-01-01]   # hour profile: |ret|, range, drift t, bull %, body/wicks,
                                                            # continuation, where the daily HIGH/LOW prints (split up/down days)
python scripts/candle_clock.py scan                         # 672 cells x 5 targets, null, validation, second feed
python scripts/candle_clock.py scan --open-holdout          # 2024+ ONCE (logged in holdout_opened.log; --force is stamped)
ssh trader@68.183.91.240 'cd ~/MT5 && ~/miniconda3/envs/envmt5/bin/python scripts/candle_clock.py now --port 18821 --symbol XAUUSD'
```
- Outputs go to `data/v5_runs/candle_clock/`: `atlas.txt`, `report.txt`, `survivors.csv`, and `cells.csv` (every cell, git-ignored).
- `now` is read-only (`copy_rates` only, never `shutdown()`). It reports only behaviours that HELD in the holdout.
- On the VPS, `now` needs `survivors.csv` copied there after each new scan.
- **Data:** OANDA M5 2006–2026 (`data/oanda_hf/5/XAUUSD.parquet`), aggregated to H1. The second feed is the Switch H1 CSV (2016–2026).

## The built-in controls (why each one is there)
| Control | Stops | Memory |
|---|---|---|
| NY clock, asserted: peak volatility must be NY 08–10 in both feeds | the wrong clock: local-hour wrap, NY+7 server time | session-blocks-and-local-hour-wrap, mt5-server-clock-vs-host-clock |
| z measured against ALL bars of the same hour, not zero | "gold rises in Asia" passing as a candle effect | xau-drift-baseline-inverts-3r |
| daily HIGH/LOW timing printed separately for up and down days | extreme-timing patterns that are only the day's sign | extreme-timing-patterns-are-drift |
| FIRST measured against a distance-matched expectation | "closes near its high, so the high breaks first" (raw z 20; zero survived the control) | friday-lower-high-monday-low-disproven |
| max-\|z\| null over all 672 cells, target circularly shifted within each hour | searching for the best cell | trigger-search-max-stat-null |
| validation 2019–23, Switch feed, holdout 2024+ opened once | one-period luck and feed artifacts | candle-patterns-h4-closed |
| tradeable only if the excess AND the raw bp beat the cost (Goat 0.9bp) | real but sub-cost | intraday-breakeven-table |

## Reading a result
- **NON-DIRECTIONAL (VOL):** "a large candle is followed by a large hour" is volatility clustering. It is real, but use it for stop width, sizing and time filters, never for direction.
- **ORDER-OF-EVENTS (FIRST):** the next step is `/intraday-backtest` on M5 with stop orders.
- **DIRECTIONAL-TRADEABLE:** next `/quant-validate`, then `/sleeve-test`. Price it at the spread **at that hour** (pull M1 `spread` by NY minute from the bridges), not the daily median.
- **Looking up one cell in `cells.csv`** is covered by the family null only if it was one of the 672. A new code or hour grouping is a new hypothesis: run `/idea-intake`, then pre-register it, then add it to the alphabet and re-scan. Never tweak thresholds after seeing results.

## Verdict so far (§3ft, 2026-12-16)
- **Volatility clustering:** HELD everywhere (54 of 57 cells). It is the one robust candle behaviour by hour.
- **The NY 15:00 candle reverses in the 16:00 hour:**
  - From 2006 to 2023: t +11.9; positive in 18 of 18 years; confirmed on the Switch feed; no other hour above t 3.2.
  - In the 2024+ holdout it **halved** (0.068 → 0.031 ATR, t +1.9 OANDA / +1.7 Switch). That is +0.6 to 0.8bp gross, **below Goat's 0.9bp**.
  - The live spread at 16:00 NY is 0.72bp on classic Switch, 0.62bp on FundingPips and 0.36bp on raw Switch.
  - Status: a LEAD, viable on raw spread only, not deployed.
- **Order of events:** 0 survivors after the distance control.
- **R3/R6:** nothing repeats.
