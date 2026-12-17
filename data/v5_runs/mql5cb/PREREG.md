# MQL5 CodeBase round (written 2026-12-16 ~19:30 UTC, BEFORE any result)
The user supplied 14 CodeBase pages (79348, 79346, 79187, 79162, 78058, 79125, 79071, 79118, 79109, 79102, 78968, 79079, 79080, 79074).

**Triage:** 11 are display/monitoring tools or already-closed families:
- FVG 79079 → ICT/SMC sweep, 2026-08-20;
- ADX regime 79109 → regime-gate-champion-disproven;
- session boxes 79346 → round 5 S family;
- ORB stats 79125 → session-ORB §3be/§3bx.

Three carry testable rules. All are re-implemented from the page text; none of their code is executed.

**Data:** OANDA M5 mid on the NY clock (zoneinfo); broker "server time" = NY+7, the IC Markets / Switch convention. Holdout: none is left unseen for these recipes. The fair tests are the out-of-sample years outside the author's window plus the controls. Costs: gold raw 0.55bp, Goat 0.9bp; FX 0.6bp raw (EURUSD/GBPUSD London hours).

## T1: EMA trend cross, XAUUSD M30 (78968), exact recipe
- **Bars:** M30 built from M5 (bar-start stamps; complete at start + 30 min).
- **Signal:** on each closed bar, EMA20 crossed EMA50 between shifts 2 and 1, and close[1] is above (long) or below (short) both EMA20 and EMA200.
- **Entry:** market at the next bar's open, only if the entry time in server hours is 07:00–19:00 and no position is open.
- **Exits:** SL = 1% of the entry price, checked on the M5 path (a gap through the stop fills at the open). No TP. Close at 20:00 server.
- **Units:** R = 1%. Cost in R = cost_bp / 100.
- **Report:**
  1. **Replication:** 2020-01-01..2026-10-01 vs the author (500 trades, 52.8% wins, PF 1.46, average win/loss 1.30).
  2. **Out of sample:** 2007–2019 (the author never showed it).
  3. **Controls:**
     - (a) RANDOM-DIRECTION: same entry bars and exits, direction a coin flip, 2,000 draws → percentile of the observed mean R. This is the timing+direction skill.
     - (b) DRIFT: same entry bars, LONG-only, vs the strategy. Is it just long gold in a bull market?
     - (c) longs and shorts separately per period.
  4. **Neighbourhood (report only):** fast/slow {10/30, 20/50, 50/100} × trend {100, 200} × session on/off, for fragility.
- **Pass, all required:**
  - 2007–2019 mean R net of Goat cost > 0 with t ≥ 1.65;
  - random-direction percentile ≥ 95% in BOTH 2007–19 and 2020–26;
  - shorts not negative net in 2007–19 (otherwise it is drift).
- **Then:** sleeve test vs BOOK+NAS+REV_B.

## T2: London breakout of the Asian range (78058), exact recipe
- **Range:** M15 bars 00:00–07:00 UTC.
- **Signal:** within 07:00–11:00 UTC, the first CLOSED M15 bar that closes above high + 0.10 × range (long) or below low − 0.10 × range (short). One signal per day.
- **Entry:** next bar's open.
- **Exits:** SL = range midpoint (the default; the "opposite boundary" variant is reported too). TP = entry ± 1.5 × range. Path on M5; if stop and target are hit in the same M5 bar, count the STOP. Flat at 20:00 UTC if neither hits.
- **Symbols:** GBPUSD, EURUSD, XAUUSD (the page's recommendation).
- **Units:** R = entry − SL distance. Cost in R = cost_bp / risk_bp.
- **Report:** per symbol and period (2007–15, 2016–23, 2024+).
- **Controls:**
  - (a) random direction at the same entry, same bracket geometry;
  - (b) FADE (opposite side, same geometry).
- **Family null:** 3 symbols × 2 stop variants = 6 cells, stationary-bootstrap max-t, gross, full sample.
- **Pass:**
  - family p < 0.05;
  - net (raw cost) > 0 in all three periods;
  - random-direction percentile ≥ 95%.

## T3: Prior-week high/low breakout (79348's PWH/PWL, the weekly analogue of the live PDH)
- **Levels:** PWH/PWL = last completed NY week's high/low (Mon 00:00 – Fri 17:00 NY).
- **Orders:** buy stop at PWH (long), sell stop at PWL (short), each at most once a week, active Mon–Fri.
- **Exits:**
  - Stop = the prior week's midpoint.
  - Exit at Friday 16:00 NY.
- **Symbols:** XAUUSD, EURUSD, GBPUSD, USDJPY, SPX500USD, NAS100USD, BTCUSD, WTICOUSD (8).
- **Units:** R = entry − stop.
- **Control (the one that deflated PDH, longonly-prior-high-break-lead):** a PLACEBO level at the same ATR distance from the week's open on a random side, 500 draws. The strategy must beat the placebo's 95th percentile.
- **Pass:**
  - placebo percentile ≥ 95%;
  - net > 0 in both halves (2007–16, 2017–26);
  - long and short reported separately.

**Anything that passes** goes to the sleeve test vs BOOK+NAS+REV_B. The goal is the single funded-account portfolio.

## OUTCOME (2026-12-16 ~20:30 UTC) — see V5_FINDINGS §3fv
- **T1:** FAIL. Replicates the author exactly; 2007–19 net Goat t +1.27 (< 1.65); random-direction 0.895 (< 0.95). Not drift.
- **T2:** DEAD. Family p 0.474.
- **T3:** DEAD. Placebo explains the long @PWH edge. NAS100 long 0.96 is 1 of 16 = chance-level.
