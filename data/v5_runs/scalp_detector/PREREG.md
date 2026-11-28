# Momentary direction detector → scalp: pre-registration (2026-11-28, before any run)

**User, 2026-11-28:** *"a momentary direction detector of high accuracy at any given point in time, whatever the trigger … used to create a scalp bot to bank profit as soon as it gets positive to a certain amount … slightly bigger lot size … just experiment."*
- **Choices:** live runs on a DEMO, priced at Goat costs; markets gold AND BTC; target/stop found by the test.

**The prior, recorded so it cannot be forgotten.** §3eo: 96% wins at a small TP / wide SL, while random entries won 94%. Win rate from "bank it small" is geometry, not skill. Intraday breakeven needs about 58.7% direction at M15 (§3ay). Gold anti-persists bar to bar at H1 (§3bz). So **accuracy is always reported NEXT TO the random-entry accuracy at the same target/stop, and only net EV decides.**

## Data and costs
- **Gold.** OANDA M1 mid 2007-2026 (PRIMARY). Second source: Binance PAXG/USDT 1m (tokenised gold, 2020-08+).
- **BTC.** Binance BTCUSDT 1m 2017-08 → 2026-10 (PRIMARY). Second source: OANDA M5 BTCUSD (2016+).
- **Costs (Goat, applied in bp of price).** Gold 0.93bp round trip ($0.34 at $3,650); BTC 10.6bp round trip ($65 at $61k).
- **Unit A.** ATR(14) of completed 15-minute bars (causal).

## Trade mechanics (identical for every detector and for random entries)
- **Entry.** At the next minute's open after a fire, long or short.
- **Exit.** First touch of TP = a·A or SL = b·A; if neither within 240 minutes, at the close of minute 240.
- **Same-minute rule.** If a minute contains both TP and SL, the SL is assumed hit (pessimistic).
- **One position at a time per detector.** Fires during an open trade are skipped.
- **Grid.** a ∈ {0.25, 0.5, 1, 2}, b ∈ {0.5, 1, 2, 4} → 16 geometries.

## Detectors (causal at the close of minute t; each fires long or short)
- **M1** 5-min return beyond ±2σ (σ = rolling 1-day std of 5-min returns): FOLLOW. **M2** the same: FADE.
- **B1** close beyond the previous 60-min high/low: FOLLOW. **B2**: FADE.
- **S1** NY 09:30-09:45 ET direction, entered at 09:45: FOLLOW. **S2** London 03:00-03:15 ET.
- **L1** first cross of the prior 17:00-ET-day high (long) or low (short): FOLLOW. This is the KNOWN-ANSWER cell: gold's L1 long must show positive gross EV (cf. §3ex PDH).
- **R1** RSI(14, 1-min) < 20 long, > 80 short: mean reversion.
- **ML.** HistGB, walk-forward yearly expanding refits, target = TP-before-SL at a = b = 1. Features: returns over 1/5/15/60 min ÷ σ, 60-min range position, distance to prior-day high/low ÷ A, NY clock sin/cos, vol ratio. Fires when p > 0.60 (long) or < 0.40 (short).

## Selection and test
- **Discovery.** Gold 2007-2018, BTC 2017-08..2021. The family max-stat over detector × geometry cells has z = (EV_det − EV_random) / se. The null is random entries with the same count and side mix (200 draws).
- **Pick.** The single best cell per market by discovery NET EV, then evaluated ONCE on the holdout: gold 2019-2026, BTC 2022-2026. Plus its second source.
- **PASS (per market):**
  - holdout net EV per trade > 0 with non-overlapping t ≥ 2
  - holdout hit rate above the random hit rate at the same geometry
  - discovery family max-stat p < 0.05
  - second source same sign
- **Only on a PASS:** a demo scalp bot (bigger lot, logged fills). Otherwise the report says by how much it missed.

## RESULT (2026-11-28) — run.log, report.txt, robustness_report.txt
- **GOLD: PASS.** Pick = ML HistGB p>0.6/<0.4, TP 2A / SL 4A (best discovery net EV +1.97bp, t +4.90; family max-stat p 0.000 over 144 cells).
  - **HOLDOUT 2019-26:** n 2161, hit 45.8% vs random 42.5%, EV +2.88bp net of Goat 0.93bp, t +3.91.
  - **Second source** (Binance PAXG 1m): EV +2.39bp, t +8.79, hit 47.7% vs 37.7%.
  - **Robustness:**
    - one bar late +2.79bp (t 3.78); 2× cost +1.95bp (t 2.65)
    - LONG only +3.83bp (t 4.46); SHORT only −0.70bp
    - per year 2019-25 all positive, **2026 YTD −1.6bp (n 229)**
    - transfer of an OANDA-2009-25 model to the SWITCH broker feed (2026-07..10, never trained on): n 67, EV +5.17bp vs random −2.82bp, t 1.21 (right sign, underpowered)
  - **"High accuracy" measured:** the top-hit-rate cells (91-93%) are the tiny-TP ones where random entries also hit 90.7%, and they lose net.
- **BTC: FAIL.** The detectors carry direction information (family z +15.3), but Goat's 10.6bp spread makes every cell net-negative (pick: holdout EV −10.69bp).

## DEVIATION for the demo bot (declared before it is built)
The live demo bot trades the **LONG side only**. The short side lost in the holdout (−0.70bp). Long-only also follows the repo's standing law (RANK #3 "kill the shorts", which held on 10/10 signals). This is a post-hoc choice, so the forward test judges the long-only rule against its own holdout figure (+3.83bp/trade), not the two-sided one.

## Addendum 2026-11-28 (before it ran): a TRAILING STOP on the scalp bot
- **User.** "can we test a SL trail on this".
- **Event set FIXED (§3co).** The exact long entries of the live rule (ML p crossing 0.60, one at a time under the CONTROL exit). Every exit variant is replayed on that same list (overlaps allowed), so only the exit differs.
- **CONTROL.** TP 2A / SL 4A, 240-minute cap (the live bot).
- **Trail.** Stop = max(entry − 4A, highest high since entry − k·A), k ∈ {1, 2, 3, 4}. Each k is run **with TP 2A kept** and **with no TP** (exit on the trail or at 240 minutes) → 8 variants.
- **Same-minute rule (pessimistic).** Each minute's low is checked against the stop computed from the PREVIOUS minutes' highs, and only then is the peak updated.
- **Data and cost.** OANDA M1 (discovery 2007-18, holdout 2019-26) and Binance PAXG (second source), Goat cost 0.93bp; 2× cost reported.
- **Pick.** The best variant by DISCOVERY net bp. **Pass:**
  - holdout paired t ≥ 2 vs CONTROL on the same trades
  - holdout net bp > CONTROL
  - PAXG same sign
  - not worse at 2× cost
  - Otherwise the live bot keeps TP 2A / SL 4A.
- **Prior.** §3bn found a 3-ATR trail is the best exit for the slow trend bot; §3dr found a high TP helps there. §3co: a breakeven stop costs money. A tight trail on a 4-hour scalp may just cut winners.

## Trail RESULT (2026-11-28, trail_report.txt)
No trail adopted. Tight trails (1-2A) cut the holdout from +3.83 to +0.65/+2.40bp (paired t −4.2/−2.5). The discovery pick "trail 4A, no TP" was +4.36 vs +3.83 (paired t +0.81) on OANDA, but −0.80 vs +2.17 on PAXG. The live exit stays TP 2A / SL 4A.

## Addendum 2026-11-28 (before it ran): BREAKEVEN then TRAIL
- **User.** "as soon as positive we add small break even then Trail SL".
- **Event set.** Same fixed entries as above.
- **Rule.** Initial stop entry − 4A. Once the highest high since entry ≥ entry + g·A, the stop moves to the breakeven level BE = entry + 0.1A (covers the 0.93bp cost at typical A). From then on the stop = max(BE, peak − k·A).
- **Grid.** g ∈ {0.25, 0.5, 1.0} × k ∈ {1, 2, 3} × TP 2A {kept, removed} = 18 variants.
- **Same-minute rule.** Pessimistic: a minute's low is checked against the stop built from the PREVIOUS minutes' highs; the breakeven trigger and the peak update come after.
- **Pick and pass.** Same as the trail test (discovery pick; holdout paired t ≥ 2 vs CONTROL; holdout bp > CONTROL; PAXG same sign; not worse at 2× cost).
- **Prior.** §3co: a breakeven stop cost the trend bot 6.36bp/trade (t −3.55), because it cuts trades that dip and recover.

## Breakeven-then-trail RESULT (2026-11-28, be_trail_report.txt)
- **Discovery.** None of the 18 variants beats CONTROL (best +2.46 vs +2.73bp).
- **Early breakeven.** Moving to breakeven early (g 0.25-0.5A) RAISES the win rate (up to 70.7%) but cuts the holdout to +0.8..+2.7bp (paired t −1.5..−4.0).
- **Late breakeven.** BE at +1A with a 2-3A trail and no TP ties CONTROL on OANDA (+3.86..+4.02 vs +3.83, paired t +0.04..+0.28).
- **Second source.** On PAXG every variant loses against CONTROL (paired t −7.5..−14.5).
- **Decision.** The live exit stays TP 2A / SL 4A. Same law as §3co / §3cx: a breakeven stop buys win rate and pays for it with money.
