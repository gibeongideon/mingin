---
name: intraday-backtest
description: >-
  Backtest an intraday (5-minute bar) session rule in this repo: opening-range breakouts, session-open
  momentum, prior-day-high stops, any "enter after the open, flat by the close" idea, on US stocks (Switch
  CFD M5), the OANDA M5 panel (indices, FX, metals, oil, BTC; 2003-2026) or gold M1. Uses the verified
  day-trader-skill engine (scripts/dts_engine.py, bit-exact with the pack's own code) and venue cost tables.
  Use when the user says "backtest an ORB", "opening range", "intraday rule", "day trade backtest", "test
  this on the 5 minute", "session breakout", or wants a /trader-* skill idea checked on history.
---

# intraday-backtest

## Engine
`scripts/dts_engine.py`:
- `Rule(or_minutes, stop_rule, stop_param, target_r, long, min_volume_x, mode, cents)` defines the rule.
  - `stop_rule` is or_mid, or_low, pct or atr; atr = K × ATR(14 session bars).
  - `target_r = inf` means hold to the flat time.
- `one_session(D, rule)` is the reference loop. `run_fast(S, rule)` is its numba twin for grids.
- Both are proven equal to the pack's `history_replay` and `exit.compute`, and to each other, in `tests/test_dts_engine.py`. Run it after any engine edit.
- Loaders:
  - `load_switch_us(sym, point)`: Switch is NY+7, BID bars, `sp` in points.
  - `load_oanda_m5(sym, tz, open_min)`: open_min 570 = NY 09:30, 480 = London 08:00.
- `to_sessions(...)` keeps full 78-bar sessions only.
- Sessions are cached as npz in `data/v5_runs/dts/cache/` (git-ignored).

## Conventions (copied from the pack, do not change silently)
- Trigger on a strict close beyond the level. Entry is the trigger bar's close. The entry window in live mode is bar end in [open+15, open+6h].
- Stop first, then target, inside a bar (the pessimistic bound). Flat at open+6h25 (15:55 NY).
- Stocks: cent-floored stop, half-up target. ≥ $5. At most 3 entries/day in trigger order, ties by prior-day dollar volume. 1% risk each.

## Costs (round trip, price units)
| venue | rule |
|---|---|
| Switch US-share CFD | the bar's own `sp × point` (point = 10^-digits from the census) |
| Switch index/FX/metal CFD | census `spread_bp × entry / 1e4`: US500 1.94, USTEC 0.64, US30 0.49, US2000 4.68, XAU 0.65, BTC 4.08 |
| real shares (IBKR-style) | $0.02/share |
| Goat | XAUUSD.x $0.34, BTCUSD.x ~10.6bp |

Always add the drift baseline: a random day, a random slot, long to the flat time, in the same R units.

## Runners (copy the pattern for a new rule)
- `scripts/dts_run_pure.py [P1 P2 P3]`: one rule, three cost views, baselines.
- `scripts/dts_family_a.py [--indices-only]`: a 192-cell grid with family max-stat (gross bootstrap, net statistic), discovery only.
- `scripts/dts_family_e.py`: transfer a frozen cell across the panel and both session opens.
- `scripts/dts_combine.py`: combine survivors with the live book (equal risk, matched-vol t).

## Known answers (re-check these when anything changes)
- Pack TSLA fixture: 59 sessions, 33 triggers, 13/15/5, avg R −0.062.
- NAS100 `OR60_atr1_EOD_v0` discovery: net SR +0.85, 2× +0.61, family p 0.005. Holdout (2025-11-14 .. 2026-11-13): +0.35.
- The stock ORB at Switch CFD cost is negative in every cell, as in §3dh.

Validate every result with /quant-validate before it is written up.
