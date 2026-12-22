# Crypto sizing dial: pooled gradient boosting on 5 coins, applied to the book's BTC sleeve (PREREG 2026-12-22, before results)

## Why this framing
- Timing skill exists in crypto (§3fa trend revived, pooled t +2.74, 5/5 coins; skill census §3fi).
- Pooled panel training transfers (memory).
- A sizing dial, not a veto (event-set rule).
- The prior from the accuracy screen (T4) is reported next to the result.

## Data
- Yahoo D1: BTC, ETH, LTC, SOL, AVAX (`data/*_D1_long.csv`). BTC uses the VPS copy (fresh to 2026-12-22).
- Calendar days: crypto trades 7 days.

## Target
- Forward 7-day log return / (60d EWM daily vol · √7), clipped ±3.

## Features (causal, per coin at the day-t close)
- Vol-adjusted returns over 1, 3, 7, 14, 30, 60, 120 days.
- EWMAC 8/32, 16/64, 32/128, 64/256 (normalised).
- Position in the 20/55/120-day high-low range.
- Drawdown from the 365-day high.
- Vol ratio 20d/120d.
- Weekday.
- BTC's own 30-day vol-adjusted return (a market feature for every coin).
- Coin's 30-day return minus the cross-coin mean.

## Model
- `HistGradientBoostingRegressor` (max_depth 3, lr 0.05, 300 iters, min_samples_leaf 200, l2 1.0), pooled across coins.
- Ridge on the same features as the control model.
- Walk-forward: expanding window, retrained every 1 January for 2019 .. 2026. Training rows need t+7 ≤ train end (7-day purge).

## Use
- The BTC sleeve's champion position (`v5_basket_challenge` D1 recipe) × dial.
- dial = 1 + 0.5·clip(pred / sd_train(pred), −1, 1).
- Decided at each Sunday close and held Mon..Sun.
- Costs: Switch full spread on |Δposition|, plus carry 15%/yr on the held position, every calendar day, weekends included.

## Pass (all required)
1. OOS BTC IC (Spearman of pred vs realised target, non-overlapping weekly) > 0 with t ≥ 2.0.
2. BTC sleeve, weekends included: matched-vol paired t vs the undialled sleeve ≥ +1.65, net.
3. Random control: the real dial ≥ 95th percentile of 200 dials built from the predictions shuffled across weeks.
4. Book A + NAS + REV_B: Sharpe lift > 0 overall and 2024+ not lower.

## Reported, not gating
- Pooled vs BTC-only training.
- Ridge vs gradient boosting.
- Per-year IC.

No holdout is left fresh for crypto (§3fn opened 2024+), so the walk-forward OOS 2019-2026 is the test.

## Integrity note found while designing
`v5_basket_challenge._load_asset` drops Sat/Sun from the BTC net stream (`net[net.index.dayofweek < 5]`), so the book backtest ignores BTC weekend P&L that the live book does carry. This study measures the BTC sleeve with weekends included and reports the size of that omission.
