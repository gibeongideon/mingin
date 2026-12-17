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
- 2026-12-16: the user approved arm B (exit 16:30): LIVE as magic 360643 on 40082929. Arm C (ridge) not deployed.

# ROUND 3 PREREG (written 2026-12-16, BEFORE any round-3 result): the "same behaviour, uncorrelated assets" panel + book + 100K account
User: find uncorrelated assets with the same (or any) repeated time-of-day behaviour, combine with our best techniques, and give the approximate gain on a 100K account with 10K max DD and 5K daily DD.

| Id | What | Specification |
|---|---|---|
| E14 | Panel time-of-day scan | 25 OANDA instruments × NY anchors every 30 min (01:00..23:30). Signal = the 60 min before the anchor; trade = anchor → +30 min; position = −sign(signal) (REVERSAL). The cell can also come out as CONTINUATION (two-sided). Doji filter (body < 10%) as in the base. Null: stationary-bootstrap max-t over all cells and both signs, pre-2024 gross, 300 draws. Cost = the live 16:00 raw-account cost per instrument (approximation, flagged) |
| E15a | Basket chosen on pre-2024 ONLY | Cells above the null's 95th percentile with pre-2024 net > 0; best cell per instrument; at most one cell per correlated cluster (pre-2024 daily-pnl corr > 0.3 → keep the higher t). Equal risk. **Its 2024+ net Sharpe is the fair test** |
| E15b | Confirmed set (biased) | E15a cells whose 2024+ sign matches and 2024+ net > 0. Forward-test candidates only; its 2024+ Sharpe is biased by construction and is labelled so |
| E16 | Combine with the live book | `scripts/sleeve_test.py` with REV_B (gold, exit 16:30, raw net and Goat net) and the E15a basket vs BOOK+NAS (`sleeves_daily.csv`, 2016–2026). Report correlation, combined Sharpe and matched-vol paired t |
| E17 | 100K account, 10K max DD, 5K daily DD | For each portfolio (BOOK+NAS; +REV_B; +E15a; REV_B alone), choose the vol dial so the 95th percentile of 12-month max drawdown (block bootstrap, mean block 5, 5,000 paths) is ≤ 8% (2% buffer to the 10K limit). Report: expected yearly $ gain, median, 5th percentile of 12-month $, P(max DD > 10K in 12 months), P(any day < −5K), worst historical day and drawdown in $, win rate by trade/day/month, and the FP 2-step pass rate (fp2step5 = 10% max, 5% daily). Gold REV_B returns include the live 2-ATR safety stop simulated on M5 |

# ROUND 4 PREREG (written 2026-12-16 ~16:45 UTC, BEFORE any round-4 result): oil at the 09:00 NYMEX open, equity indices at the 09:30 cash open
**Timing verified first:**
- OANDA M5 bars are bar-start stamps on the NY clock: the 08:30 release spikes in the 08:30 bar on gold, SPX, NAS and WTI; the cash open spikes in the 09:30 bar; WTI's top M5 slot is 09:00 (NYMEX regular open).
- Broker stamps = NY+7 within 0.5 s of the NTP host (when the terminal is fresh).

| Id | Cells | Specification |
|---|---|---|
| O | WTI and Brent (cross-check) × signal {08:00-09:00, 08:30-09:00} × hold {09:00-09:15, 09:00-09:30, 09:00-10:00, 09:00-10:25} = 16 | fade the signal window from the 09:00 open; doji filter as base |
| S | SPX500, NAS100, US30, US2000 × signal {08:30-09:30, 09:00-09:30} × hold {09:30-09:45, 09:30-10:00, 09:30-10:30} = 24 | fade from the 09:30 open |

- **Family:** stationary-bootstrap max-t over all 40 cells, one-sided reversal, pre-2024 gross, 1,000 draws.
- **Cost:** the REAL Switch raw-account spread, median of the entry and exit M5 slots (Apr–Dec 2026), cost = (s_in + s_out) / 2 on mid prices.
- **Pass, all required:**
  1. pre-2024 t above the family's 95th percentile;
  2. 2019-23 same sign;
  3. 2024+ same sign with t ≥ 1.65 and net > 0 at real cost;
  4. Switch M5 2026 (second feed, real spread) net ≥ 0.
- **Mechanism checks (descriptive, no selection):**
  - NY-anchored vs UTC placebo (in winter, the same UTC hour = NY 08:00 for oil, 08:30 for equities);
  - size quintiles of the signal move;
  - for oil, Wednesdays (EIA day) vs other days;
  - correlation with the live NAS ORB (equities).
- **Survivors** go to the book combination and the 100K account sim (same method as E17).

# ROUND 5 PREREG (written 2026-12-16 ~19:40 UTC, BEFORE any round-5 result): big-move FX reversals (F) and session fades (S)
**Goal (user, 2026-12-16):** the best survivors eventually run together on ONE account as a portfolio for external (prop) funding. So every survivor is also priced at the CLASSIC (prop-like, commission-free, wider spread) account and judged by what it adds to BOOK+NAS+REV_B.

**Data:** OANDA M5 2006–2026 on the NY clock (as rounds 1–4). Second feed and costs: Switch M5 Apr–Dec 2026 from the RAW account (bridge 18823) and the CLASSIC account (bridge 18822), median spread per NY M5 slot.
**Cost per cell** = (spread at the entry slot + spread at the exit slot) / 2 + round-trip commission (raw: measured from the account's own deal history per lot, converted to bp; classic: 0). Instruments without a Switch symbol fall back to the round-3 COST table and are flagged.
**Run:** on the VPS as separate memory-capped jobs (user request), outputs in `data/v5_runs/reversal15/round5_*`.

## F: big-move filter on the round-3 FX reversal cells
- **Cells:** every round-3 E14 cell with `sig=True` on an FX pair (EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD EURJPY GBPJPY EURGBP AUDJPY) × filter {all, |z| top 50%, top 25%, top 10%}. z = signal-window return / the prior 20-day mean signal-window range (as `rev15_lab.table`). Quantile thresholds fixed on pre-2024 data per cell.
- **Hypothesis:** cost is fixed per trade, so trading only big signal moves raises gross bp per trade above cost.
- **Family null:** stationary-bootstrap max-t over all F cells, pre-2024 gross, 1,000 draws.
- **Pass, all required:**
  1. pre-2024 gross t above the family's 95th percentile;
  2. 2019–23 same sign;
  3. **random-filter control:** pre-2024 gross bp per trade above the 95th percentile of same-count random subsets of the unfiltered cell's trades;
  4. 2024+ net > 0 at RAW real cost with t ≥ 1.65;
  5. Switch 2026 own-feed net ≥ 0 (raw).
- **Prop-ready flag** (reported, not part of the pass): 2024+ net > 0 at CLASSIC cost.
- **Basket F:** the best passing filter per cell, one cell per correlated cluster (pre-2024 daily corr > 0.3 → keep the higher pre-2024 t), equal risk.

## S: session fades (fade the session's move at the next session's open)
| Id | Signal (NY clock; −1 = previous calendar day) | Trade |
|---|---|---|
| S1 Asia→London | 19:00(−1)–03:00 | 03:00–03:30, 03:00–04:00 |
| S2 London→NY | 03:00–08:00 | 08:00–08:30, 08:00–09:00 |
| S3 London→cash open | 03:00–09:30 | 09:30–10:00 |
| S4 Day→close | 09:30–15:00 | 15:00–15:30, 15:00–16:00 |
| S5 Full day→after close | 08:00–16:00 | 16:00–16:30 |
| S6 Month-end fix | 10:00–11:00, LAST business day of the month only | 11:00–11:30 |
- **Instruments:** S1–S5 all 25 panel instruments (9 × 25 = 225 cells). S6 on the 11 FX pairs + XAUUSD + XAUEUR (13 cells), with the all-days version printed beside it for comparison (not a cell).
- **Two-sided:** position = −sign(signal), doji filter as the base; a cell can also come out as CONTINUATION (negative t).
- **Null:** stationary-bootstrap max-|t| over S1–S5 (225 cells, both signs), pre-2024 gross, 1,000 draws. S6 gets its own null over its 13 cells.
- **Pass:** same as round 4:
  1. pre-2024 |t| above the null's 95th percentile;
  2. 2019–23 same sign;
  3. 2024+ same sign with t ≥ 1.65 and net > 0 at raw real cost;
  4. Switch 2026 net ≥ 0 where the symbol exists.
  - Prop-ready flag at classic cost.
- **Descriptive only:** Friday vs other days and month-end vs other days for the top-5 pre-2024 S cells; winter UTC placebo (shift 1 h) for every passing cell.

## Portfolio step (F and S survivors)
Daily net series (raw and classic) joined to `round3_daily.csv` (BOOK, NAS, REV_B):
- correlation;
- equal-risk combined Sharpe vs BOOK+NAS+REV_B, with matched-vol paired t (`paired_t`);
- the E17 100K account simulation (10K max DD, 5K daily) for the best combination.

A survivor that does not raise BOOK+NAS+REV_B (paired t ≥ 1.65) is a stand-alone curiosity, not a portfolio candidate.

**Round 5 amendment (2026-12-16 ~21:00 UTC, before any round-5 result):** the raw account charges the whole round-trip commission on the ENTRY deal (XAUUSD: $3.50 per 0.5 lot at entry, $0 at exit). The per-deal median in meta.json mixes the two, so the cost model uses the measured $7/lot round trip (gold ≈ 0.19bp, EURUSD ≈ 0.60bp). Indices and oil are treated as commission-free (flagged).

**Round 5 correction (2026-12-16, after the first S run produced a NaN null, before any S verdict):** S1–S5 is 8 windows × 25 = 200 cells (the "9 × 25 = 225" above was an arithmetic slip). Cells with zero variance pre-2024 are dropped from the bootstrap.

## ROUND 5 OUTCOME (2026-12-16 ~22:30 UTC) — V5_FINDINGS §3fw
- **F:** 0/132 pass (2024+ gross ~0.2bp at every filter; rollover spreads 4–5.6bp).
- **S:** 0/200 pass.
- **S6:** USDCHF month-end passes the cell bar; portfolio paired t +0.86 < 1.65 → not a portfolio candidate.
- Run locally (VPS overloaded); code and data identical.
