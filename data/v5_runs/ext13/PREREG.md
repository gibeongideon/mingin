# PREREG: ext13, ideas from 13 external sources (§3ff)
Written 2026-12-08T19:08:53Z, BEFORE any result. Script: scripts/ext13_tests.py

## Family (K=5 cells, one family, all daily)
Every cell's statistic is the DIFFERENCE series vs its incumbent, at matched vol (RANK 24):
d = vol_match(candidate, incumbent) - incumbent.
- **I1a** (tradermonty distribution days): the NAS100 ORB sleeve (live cell, sleeves_daily NAS) SKIPS a day
  when the QQQ distribution-day tier is SEVERE at the PRIOR close. Incumbent = raw NAS.
- **I1b**: the same, but HALF size when the tier is >= HIGH. Incumbent = raw NAS.
  - DD = QQQ close <= -0.2% vs the prior close AND volume > the prior day. It drops off after 25 sessions, or
    once the close is >= +5% above the DD close.
  - HIGH = 5+ in 25 | 3+ in 15 | 2+ in 5.
  - SEVERE = 6+ in 25 | 4+ in 15 | (5+ in 25 AND close < EMA21 or < SMA50).
- **I2** (tradermonty follow-through day): NAS D1 long (QQQ as the price proxy). Setup after a >= 3% decline
  from the 25-day high:
  - Day 1 = the first up close; the rally low is the lowest low since.
  - FTD = a day 4-10 close >= +1.25% on higher volume. Go long at that close.
  - Exit at the close below the rally low, OR (6+ DDs AND close < SMA50), OR a 10% drawdown from the
    post-entry peak.
  - Cost: 1bp per side + 5%/yr long financing on held days.
  - Incumbent = buy-and-hold QQQ with the same financing (matched vol).
- **I5a** (Agensi / everything-claude-trading MVRV): the book's BTC leg at HALF size when CoinMetrics
  CapMVRVCur > 3.5 at t-1. Incumbent = the live book (XAU+BTC equal-risk); candidate = the book rebuilt with
  the overlaid BTC leg.
- **I5b**: BTC leg scalar = clip(2/MVRV[t-1], 0.25, 1). Same incumbent.

## Pass bar (all must hold)
1. Family p < 0.05: gross bootstrap max-stat over the 5 difference columns (controls.family_p; I2 cost as K).
2. The cell's matched-vol t >= 1.65 AND the difference mean > 0 in both halves of discovery.
3. Overlays (I1a, I1b, I5a, I5b): random_filter_pctile >= 95 vs same-count random skip/halve days.
4. Holdout = 2025-12-08 onward, excluded from discovery, opened ONCE after the discovery verdicts: d mean > 0.
5. A survivor then goes to sleeve_test vs BOOK,NAS (equal-risk t >= 1.65).

## Expected (from intake)
- I1 is weakly novel (regime gates died on the champion, never on an intraday sleeve).
- I2 likely loses to hold (memory: daily-certainty-is-holding-period).
- I5 has n~4 BTC cycles, so power is low.
- Intake NO-GO, not tested: I3 funding (§3ea), I4 NR7 burst (§3bi/§3bj), I6 skip-after-winner (§3l/§3bo),
  I7 formulaic triggers (§3ak), I8 crypto regime score (§3u/§3ea).
