# PREREG: NY-15:00 reversal research programme, round 1 (written 2026-12-16 ~14:55 UTC, BEFORE any variant result)

Base rule (§3ft): fade the NY 15:00–16:00 bar from 16:00, exit 16:50. Doji (body < 10%) means no trade.

## Data status
- 2006–2023: fully seen. The base rule was discovered here.
- 2024+: opened ONCE for the base rule (holdout_opened.log, 2026-12-16 14:33 UTC). It is now a **burned-but-informative** set. Every variant's 2024+ result is printed (no hiding), and selection is made on 2006–2023 only.
- **The true holdout is the live forward test** (magic 360642 on 40082929, from 2026-12-16).

## Families (all cells printed)
| Family | What it tests |
|---|---|
| E1 | Base replication: gold OANDA M5; cost at Goat 0.9bp and at raw 0.55bp (0.37 spread + ~0.18 commission) |
| E2 | Timing grid: signal window {14:00-16, 15:00-16, 15:30-16, 15:45-16, 15:00-15:30} × trade window {16:00-16:15, -16:30, -16:50, 16:05-16:50} = 20 cells. Family p = stationary-bootstrap reality check on pre-2024 gross |
| E3 | Mechanism (descriptive, no selection): DST summer vs winter, NY clock vs a fixed-UTC alternative, day of week, magnitude deciles, same vs opposite to the day's move |
| E4 | Filters: big bar, high vol, against the day, close at an extreme, wick rejection. Each one must beat a same-count random drop (≥ 95th percentile) in pre-2024 |
| E5 | Cross-asset: the same rule on 25 OANDA instruments, with costs from the live raw-account 16:00-16:50 spread plus an assumed commission. Basket = instruments with pre-2024 t ≥ 2 (selected pre-2024 only), equal risk; its 2024+ result is the test |
| E6 | Sizing: position ∝ −clip(ret15/ATR, −2, 2) vs sign. Judged by matched-vol paired t |
| E7 | ML: Ridge, logistic and HistGradientBoosting (depth ≤ 3) on 16:00 features; expanding yearly walk-forward from 2010; gold-only and pooled panel. Judged against the base rule on the same days by matched-vol paired t, per period |

## Decision rule
A variant REPLACES the base in the forward test only if all of these hold:
1. Pre-2024 matched-vol paired t vs base ≥ 1.65, with the family p printed.
2. 2024+ improvement has the same sign.
3. Its net bp at the forward account's cost is > 0 in 2024+.

A cross-asset basket becomes a NEW forward test only if its 2024+ Sharpe at its cost is > 0 and above gold-alone.
Nothing is deployed without the user's yes.

## E8: cross-pair and group relationships (added 2026-12-16 at the user's request, before any result)
- **Lead-lag matrix:** instrument A's 15:00-16:00 return (ATR units) vs instrument B's 16:00-16:50 return, for all A ≠ B among the 25.
  - Statistic: corr(A_15, B_16).
  - Null: max-|z| over the whole matrix, with B's series circularly shifted against A's (200 draws, pre-2024).
  - A pair survives if pre-2024 |z| exceeds the null's 95th percentile AND 2024+ has the same sign.
- **Group factors** (equal-weight mean of ATR-normalised 15:00 returns):
  - USD = −EURUSD, −GBPUSD, −AUDUSD, −NZDUSD, +USDJPY, +USDCAD, +USDCHF
  - EQ = SPX500, NAS100, US30, US2000
  - METALS = XAUUSD, XAGUSD
  - OIL = WTI, BCO
  - Each factor's 15:00 return vs every instrument's 16:00 return, and gold's reversal conditioned on the factor (same vs opposite sign to gold's 15:00 bar).
- **Contemporaneous co-move at 15:00** (descriptive): does the gold reversal strengthen when gold's 15:00 move is IDIOSYNCRATIC (gold's z minus its beta to the USD and EQ factors)? Test: mean reversal on the residual vs on the raw move, matched-vol paired t, pre-2024, then 2024+.

## Outcome log
- 2026-12-16 round 1 run. Qualifiers under the decision rule: exit 16:30 (t +3.06 / +2.50) and ridge WF + 16:30 (t +4.39 / +2.09). Not deployed pending the user's yes. Details in docs/REVERSAL15.md §5.

# ROUND 2 PREREG (written 2026-12-16, after round 1, BEFORE any round-2 result)
Comparators: simple variants vs **EXIT-16:30 base** (arm B spec); ML variants vs **RIDGE WF + 16:30** (arm C spec).
The same decision rule as round 1 applies: pre-2024 paired t ≥ 1.65, same sign in 2024+, and 2024+ net > 0 at raw cost.
All trades exit at 16:30 unless stated.

| Id | Hypothesis | One specification (no grid) |
|---|---|---|
| E10 | Fade only the gold-SPECIFIC 15:00 move (H2) | Each year y: regress gold z15 on the USD factor (7 FX, signed) using years < y, no intercept. Fade sign(z15 − β·USD). From 2010 |
| E11 | Which features carry the ridge; does adding metals and USD help | Ridge WF (alpha 10) on three feature sets: CORE5 {z15, z1545, z13, z14, clz}; FULL (round-1's 12); FULL+X (adds USD z15, XAUEUR z15, XAGUSD z15, XAGUSD z1545) |
| E12 | Ridge magnitude as size | position = pred / sd(past preds), clipped ±2, vs sign(pred); matched-vol paired t |
| E13 | Is "fade the hour before an anchor" general on gold? | Fade the 60 minutes before each anchor, hold the anchor → +30 min. Anchors NY: 03:00, 08:30, 09:30, 10:00, 11:00, 13:30, 15:00, plus 16:00 (the known one, reference only). Family p over the 7 new anchors on pre-2024 gross; 2024+ printed for all |
- 2026-12-16 round 2 run. E10 FAIL; E11 CORE5 = FULL, FULL+X no gain, ridge vs exit-16:30 is t +2.39 / +0.61 (fails the 2024+ significance in spirit but has the same sign); E12 FAIL; E13: 16:00 unique (13:30 weak, net 0 in 2024+).
