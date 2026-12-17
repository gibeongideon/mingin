# The NY-15:00 gold reversal: research programme

*Living document. Started 2026-12-16. Owner: the XAUUSD research line. Findings: V5_FINDINGS §3ft (discovery) and §3fu (round 1).*

## 1. The behaviour in one paragraph
Gold's NY 15:00–16:00 hourly candle tends to be **partly given back in the next 30 minutes**. If the 15:00 bar closes up, gold drifts down from 16:00; if it closes down, gold drifts up.
- **Discovery:** found by `/candle-clock` (a no-ML scan of 672 candle-code × hour cells with a max-stat null). It was the only directional behaviour of any hour that passed every control.
- **2006–2023:** +1.8bp per trade, t +10, positive in every year.
- **2024–2026:** weaker, but still alive, and stronger with a 16:30 exit.
- **Clock:** it is anchored to the **New York clock**. The same UTC hour in winter shows nothing.
- **Scope:** it belongs to the **metals complex** (gold, silver, gold-in-euros), not to FX or equity indices.

## 2. Why it might exist (hypotheses, not facts)
| # | Hypothesis | Evidence so far |
|---|---|---|
| H1 | US-session end-of-day flows (equity close 16:00 NY, ETF/NAV hedging, desks squaring before the 17:00 roll) push gold in the last hour; the push is temporary liquidity demand, so it mean-reverts | NY-anchored (DST test); reversal scales with the size of the 15:00 move (Q5 +3.8bp vs Q1 +1.0bp) |
| H2 | It is a **gold-specific** flow, not macro: moves the dollar does not explain revert more | USD-unconfirmed: +2.3bp vs +1.25bp (pre-2024); 2024+ +2.0bp vs −0.1bp. Residual-fade beats raw-fade (t +1.68) |
| H3 | It is a liquidity-provision premium that shrinks as more liquidity arrives | Decay 2006-18 +2.15bp → 2019-23 +0.99 → 2024+ +0.70 (16:50 exit) |
| H4 | It is microstructure noise (bid-ask bounce) | Unlikely: it builds over 15–30 minutes (+1.2bp at 16:15, +1.7bp at 16:30), entry is at the next bar's open, and it is confirmed on a second feed (Switch) |

## 3. Data and the honesty protocol
- **Data:** OANDA M5 2006–2026 for 25 instruments (`data/oanda_hf/5/`), on the NY clock. The second feed is Switch H1 (2016–2026).
- **Costs:** the live Switch raw-account M1 spread at NY 16:00–16:50 (2026-10..12), plus an assumed commission. Gold raw 0.55bp, Goat 0.90bp.
- **Sets:**
  - 2006–2023: fully seen.
  - 2024+: opened once for the base rule on 2026-12-16 (`data/v5_runs/candle_clock/holdout_opened.log`), so it is *burned but informative*.
  - **The live forward test is the only clean holdout.**
- **Round 1 rules:** pre-registered in [`data/v5_runs/reversal15/PREREG.md`](../data/v5_runs/reversal15/PREREG.md) before any variant was run. Selection is made on 2006–2023 only, and every cell's 2024+ result is printed.
- **Decision rule:** a variant replaces the base only if all three hold:
  - pre-2024 matched-vol paired t vs base ≥ 1.65;
  - the 2024+ improvement has the same sign;
  - 2024+ net is > 0 at the forward account's cost.

## 4. Tools
| Command | What it does |
|---|---|
| `python scripts/candle_clock.py atlas / scan / now` | the hour-by-hour candle study (skill `/candle-clock`) |
| `python scripts/rev15_lab.py [--only E2 E9]` | this programme's lab, families E1–E9 → `data/v5_runs/reversal15/lab_report_all.txt` |
| `scripts/v5_reversal15_executor.py` | the live forward test (dry-run by default; `--as-of-ny` replays a past day) |
| `deploy/reversal15-switch4.{sh,service,timer}` | VPS timer, every minute Mon–Fri |

## 5. Round 1 results (2026-12-16)

### E1: base rule, gold (16:00 → 16:50)
| Period | n | Gross bp | t | Hit | Net SR raw | Net SR Goat |
|---|---|---|---|---|---|---|
| 2006–18 | 2783 | +2.15 | +10.1 | 0.595 | +2.13 | +1.66 |
| 2019–23 | 1087 | +0.99 | +3.2 | 0.579 | +0.63 | +0.12 |
| 2024+ | 640 | +0.70 | +1.1 | 0.539 | +0.15 | −0.19 |

### E2: timing grid (5 signal windows × 4 exits; family p 0.000)
- **The reversal is front-loaded.** 15:00 bar → 16:15: 2024+ t +3.14. → 16:30: t +2.66. → 16:50: t +1.14.
- **Entering at 16:05 loses most of it** (+0.74bp pre-2024): the first five minutes matter, so execution speed matters.
- **Signal window:** the 15:00–16:00 bar and the last 15 minutes (15:45–16:00) carry it. The 15:00–15:30 half alone is weaker.
- **Selection check:** the best pre-2024 cell (14:00–16 → 16:30) was *not* the best in 2024+. Choosing from a grid overfits, so the exit choice goes through the paired-t rule (E9).

### E3: mechanism
| Split | Pre-2024 | 2024+ |
|---|---|---|
| Summer (EDT) / winter (EST) | +1.69 / +2.08bp | +0.51 / +1.13 |
| UTC-anchored placebo (winter NY 14:00 bar) | +0.35bp, t 0.7 | — |
| Day of week | Mon strongest (+2.30), Fri weakest (+1.19) | — |
| Size of 15:00 move, quintiles Q1→Q5 | +0.98 → +3.77bp, monotone | — |
| 15:00 bar with / against the day's move | +2.08 / +1.57bp | +0.36 / +1.08 |

### E4: filters vs a same-count random drop
- **Pass in pre-2024 (100th percentile):** big bar (|z15| > 1), high vol, close at an extreme, no rejection wick.
- **Fails (8th percentile):** "against the day".
- **In 2024+ only the big-bar filter keeps its size:** +3.84bp on 14% of days, vs +0.70bp for all days.

### E5: cross-asset (same rule, 25 instruments)
- **Strong pre-2024:** XAUEUR (t +10.7), XAUUSD (+10.3), XAGUSD (+7.8). FX majors show it weakly (GBPUSD +5.0, EURGBP +5.6) but at 0.4bp gross.
- **Not present in equity indices:** SPX, NAS and RUT are slightly *continuation*.
- **2024+:** only the metals stay positive (XAGUSD +3.25bp gross, but its spread is 6.8bp).
- **An 11-leg basket** has gross SR +2.68 pre-2024 / +1.11 in 2024+, but net SR is **−2.9 / −4.4**: FX and oil spreads eat it. **Breadth does not help; the edge is metals-only.**

### E6: sizing by the size of the move
Linear sizing −clip(z15) is worse than the sign before 2024 (paired t −3.82). Keep sign sizing, or use a filter.

### E7: ML (expanding yearly walk-forward from 2010; position = sign of the prediction)
| Model | 2010–23 paired t vs base | 2024+ paired t | 2024+ SR (ML / base) |
|---|---|---|---|
| **Ridge, gold-only** | **+2.69** | **+1.23** | 1.45 / 0.68 |
| Logistic, gold-only | +2.46 | +0.82 | 1.16 / 0.68 |
| HistGB depth 3, gold-only | +2.61 | +0.03 | 0.69 / 0.68 |
| Pooled 24-instrument (all three models) | +0.8..1.4 | −0.5..−1.2 | worse |

- **Linear beats trees in 2024+**, and pooling other instruments hurts (unlike §3dt ZigZag).
- **Ridge's coefficients** (it fades all of these): the 15:00 move (−0.112), the last 15 minutes (−0.064), the 13:00 and 14:00 hours (−0.043 / −0.025), and the close location (−0.046). It goes slightly long when volatility is high (+0.086).

### E8: cross-pair and group relationships
- **Lead-lag matrix:** 594 pairs; null 95% max|z| is 3.92.
  - The survivors with large 2024+ z are all **metals → metals**: XAUEUR 15h → XAUUSD 16h, z −15.6 pre-2024 and **−5.0 in 2024+**. Likewise XAGUSD → XAUUSD (−4.3) and XAUUSD → XAGUSD.
  - GBPUSD → EURGBP (+2.3 in 2024+) and NAS100 → JP225 (+2.5) also survive.
- **Equity "continuation into the Russell" is dead:** z +8 pre-2024, negative in 2024+.
- **Group factors:** METALS 15h → gold 16h, z −11.5 pre-2024 and **−4.9 in 2024+**. The EQ factor flipped sign in 2024+.
- **USD confirmation:**
  - When the dollar does *not* confirm gold's 15:00 move, the reversal is +2.74bp (pre) and **+2.04bp (2024+)**.
  - When it does confirm, the reversal is +1.25 and −0.11.
  - **The tradeable reversal is the gold-specific part.**

### E9: candidate variants (gold, paired t vs base on the same days)
| Variant | 2010–23: SR / vs-base t | 2024+: SR / vs-base t | 2024+ net SR raw / Goat | Decision rule |
|---|---|---|---|---|
| Base (exit 16:50) | 2.33 / — | 0.67 / — | 0.15 / −0.19 | — |
| **Exit 16:30** | 2.93 / **+3.06** | 1.58 / **+2.50** | 0.94 / 0.54 | **QUALIFIES** |
| **Ridge WF, exit 16:30** | 3.57 / **+4.39** | 2.08 / **+2.09** | **1.39 / 0.94** | **QUALIFIES (best)** |
| Ridge WF, exit 16:50 | 2.97 / +2.68 | 1.45 / +1.23 | 0.87 / 0.50 | qualifies |
| USD-unconfirmed, exit 16:30 | 2.28 / −0.17 | 1.78 / +1.75 | 1.35 / 1.06 | fails pre-2024 (watch) |
| Big bar only, exit 16:30 | 1.84 / −1.72 | 1.52 / +1.43 | 1.38 / 1.29 | fails pre-2024 (fewer trades); best per trade, +5.7bp |
| METALS signal, exit 16:30 | 2.35 / +0.11 | 1.56 / +2.16 | 0.86 / 0.42 | fails pre-2024 |
| XAUEUR signal, exit 16:50 | 2.38 / +0.28 | 0.62 / −0.29 | 0.09 / −0.24 | no |

**Caveat:** the 16:30 exit and the ridge model were picked after seeing E2/E7. Each passed on pre-2024 *paired* evidence and was then confirmed on 2024+, but 2024+ had already been looked at for the base rule. The forward test decides.

## 5b. Round 2 results (2026-12-16; PREREG round-2 section; report `lab_report_E10_E11_E12_E13.txt`)
Comparators: simple variants vs **exit-16:30 base**; ML variants vs **ridge FULL** (now trained on the 16:00–16:30 target).

| Id | Test | 2010–23 vs comparator (t) | 2024+ vs comparator (t) | 2024+ net SR raw / Goat | Verdict |
|---|---|---|---|---|---|
| E10 | Fade only the gold-specific move (z15 − β·USD, β ≈ −0.5) | +0.65 | −1.36 | 0.48 / 0.04 | **FAIL**. The USD-unconfirmed hint does not survive as a continuous residual |
| E11 | Ridge FULL (16:30 target) vs exit-16:30 base | **+2.39** | +0.61 | 1.23 / 0.79 | small gain. Most of round 1's "ridge + 16:30" edge was **the exit, not the model** |
| E11 | Ridge CORE5 {z15, z1545, z13, z14, clz} vs FULL | +0.22 | +0.22 | **1.29 / 0.85** | **equal: five features suffice**, so prefer CORE5 |
| E11 | Ridge FULL+X (adds USD, XAUEUR, silver) vs FULL | +0.85 | −0.36 | 1.13 / 0.69 | FAIL: cross-pair inputs add nothing once gold's own bars are in |
| E12 | Ridge magnitude sizing vs sign | −2.32 / −3.33 | −0.09 / +0.39 | ~1.3 | **FAIL**: keep sign sizing (as in E6) |
| E13 | Fade the hour before other anchors (7 anchors, family p 0.000 on pre-2024) | best: **13:30 NY (COMEX settle)**, +0.98bp, t +4.19 | 13:30: +0.56bp, t +0.78; the others negative | 13:30: 0.00 | **16:00 is unique.** 13:30 is a weak cousin that does not cover cost in 2024+ |

**What round 2 settled**
1. **The upgrade that matters is the exit:** 16:30, not 16:50.
2. **The ML adds a little:** a 5-feature ridge also fades the last 15 minutes and the 13:00–14:00 hours, for pre-2024 t +2.39 over exit-16:30. It is not significant in 2024+ (+0.61).
3. **The cross-pair information is real but redundant.** Silver and XAUEUR predict gold's reversal (E8) because they share the same metals flow. Once gold's own bars are in the model they add nothing (E11 FULL+X), and the USD decomposition does not help (E10).
4. **No other anchor works.** The "liquidity reversal" is specific to the US end of day.

## 5c. Round 3 (2026-12-16): the same behaviour on other assets and hours, combining with the book, the 100K account
Scripts: `scripts/rev15_panel.py`. Outputs: `round3_report.txt`, `round3_account.txt`, `round3_cells.csv`, `round3_daily.csv`.

**E14, the panel scan.** 25 instruments × every NY half hour = 1,093 cells, two-sided, stationary-bootstrap max-t null 4.23.
- 46 cells are significant pre-2024, **all REVERSAL and none continuation**. The behaviour clusters at the US end of day (15:00–18:30 NY) in FX (EURGBP 12 anchors, USDCHF 5, USDCAD 4, GBPUSD 4, EURUSD 4) and in the metals.
- After cost, almost all FX cells are sub-cost (0.3–0.8bp gross vs 0.6–0.85bp cost), and most decayed in 2024+.
- **Two "other hour" cells stand out:**
  - **WTI at 09:00 NY** (fade the 08:00–09:00 oil move): +3.6bp pre-2024, **+5.1bp in 2024+ (t +2.57)**, net +2.7bp.
  - **SPX500 at 09:30** (fade the pre-open hour at the cash open).

**E15, baskets.**
- **E15a**, chosen on pre-2024 only (6 near-uncorrelated legs, corr ≈ 0): net SR +0.94 pre-2024 → **−1.33 in 2024+**. **FAIL**: the FX end-of-day reversals died net of cost.
- **E15b**, confirmed legs WTI@09:00 + SPX@09:30 (biased): 2024+ SR +0.57.
- **"Uncorrelated assets with the same behaviour" exist** (corr ≈ 0 across legs) **but none except gold survives costs after 2023.**

**E16, combination with the live book** (2016–2026; correlation of REV_B to BOOK −0.005 and to NAS +0.009):

| Portfolio | Sharpe 2016–26 | Last 3y | vs BOOK+NAS paired t |
|---|---|---|---|
| BOOK+NAS (live) | 1.89 | 1.29 | — |
| **BOOK+NAS+REV_B** (gold, exit 16:30, raw cost) | **2.39** | **1.61** | **+2.83** |
| + PANEL_A | 1.54 | 0.70 | −1.40 |
| + PANEL_B (biased) | 2.16 | 1.68 | +1.21 |

**E17, a 100K account with a 10K max DD and a 5K daily DD.**
- **How the dial is set:** the vol dial is chosen so that 95% of 12-month bootstrap paths stay under an 8K drawdown and fewer than 0.5% of paths ever lose 5K in a day.
- **Caveat on the history row:** REV_B's 2016–23 history is in-sample, because the rule was found on it.

| Portfolio | Dial (ann. vol) | Expected 12-mo $ | Median | 5th pct | P(DD > 10K) | Worst hist day | Hist max DD | Win months | FP 2-step pass |
|---|---|---|---|---|---|---|---|---|---|
| BOOK+NAS (live today) | 8.0% | +16,420 | +15,890 | +2,343 | 1.2% | −2,493 | 7,889 | 68% | 99% in 9.7 mo |
| **BOOK+NAS+REV_B** | 7.5% | **+19,744** | +19,381 | **+5,647** | 0.8% | −3,728 | 8,519 | 72% | 89% in 7.9 mo |
| REV_B alone, raw cost | 5.5% | +8,486 | +8,291 | −876 | 1.1% | **−4,626** | 9,171 | 67% | 80% in 17 mo |
| REV_B alone, Goat cost | 5.0% | +4,739 | +4,570 | −3,546 | 1.2% | −4,221 | 8,461 | 55% | 52% in 21 mo |
| BOOK+NAS+REV_B+PANEL_A | 6.0% | +9,814 | +9,588 | −445 | 0.7% | −3,432 | 9,865 | 64% | 85% in 14 mo |

**Since 2024 only** (closer to the live regime):
- BOOK+NAS+REV_B: **+$48.8K**, max DD **$8.5K**.
- BOOK+NAS alone: +$34.6K, max DD $4.5K.
- So the reversal added profit **and** drawdown in its decayed period.

**Sizing:** in the combined book, the REV_B leg is about **3.2× equity notional, about 0.86 lot of gold on 100K**. Alone at 5.5% vol it is 1.1 lots.
- The live arms (0.16 lot, 0.5% at a 2-ATR stop) are therefore ~5× smaller than the account-sim size. That is right for a forward test, not for a funded account.
- **Win rates:** REV_B trades 55%; the combined book has 52% winning days and 72% winning months.
- **Verdict:**
  - **REV_B is not a stand-alone "high win chance" strategy** (55% trades, its worst day is close to the 5K daily limit).
  - **Its value is as an uncorrelated third sleeve.** It lifts the live book's Sharpe from 1.89 to 2.39 (t +2.83) and the expected 100K gain from ~$16.4K to ~$19.7K a year, with a better 5th percentile (+$5.6K vs +$2.3K).
  - Deploying it at that size waits for the forward test.

## 5d. Round 4 (2026-12-16): oil at the 09:00 NYMEX open and the indices at the 09:30 cash open
Script: `scripts/rev15_open_fades.py`. Outputs: `round4_report.txt`, `round4_cells.csv`, `round4_account.txt`. Pre-registered (PREREG round 4).

**Timing checks before any test**
- **OANDA M5 timestamps:** bar-start, NY clock. The 08:30 US release spikes in the 08:30 bar on every instrument; the cash open spikes at 09:30 (SPX 10.7bp, NAS 17.9bp mean |ret|). **WTI's most volatile 5 minutes of the day is 09:00** (25bp, the NYMEX regular open).
- **Broker stamps:** NY+7 within 0.5 s of the NTP host on all 6 bridges.
- **Live prices:** Switch BTC matches Binance at zero lag (correlation 0.82 at lag 0 vs ≤ 0.43 at any other lag).
- **The 135–153 s "lag" seen once (15:16 UTC) was a STALE TERMINAL, not a clock offset.** `scripts/feed_lag_probe.py` now logs tick age per bridge every minute, and the reversal executor refuses entries while the newest tick is > 10 s old.
- **Real Switch raw spreads** (median, Apr–Dec 2026): WTI 2.25bp, Brent 2.8–3.1bp, US500 0.54bp, USTEC 0.25bp, US30 0.37bp. They are flat through the opens.

**Results: 40 cells, family null 95% max-t 2.80, p 0.000**
- **OIL PASSES all four bars** (pre-2024 above the null; 2019–23 same sign; 2024+ t ≥ 1.65 and net > 0; Switch 2026 net ≥ 0):

| Cell | Pre-2024 t | 2024+ gross / t | Net 2024+ (real 2.25bp) | Switch 2026 net |
|---|---|---|---|---|
| **WTI: fade 08:00–09:00, hold 09:00–09:30** | +4.54 | +5.12bp / +2.57 | **+2.87bp** | **+6.78bp** |
| WTI: fade 08:30–09:00, hold 09:00–09:30 | +4.12 | +6.02 / +3.02 | +3.77 | +7.36 |
| WTI: fade 08:30–09:00, hold 09:00–10:25 | +3.04 | +7.10 / +2.03 | +4.85 | +10.17 |
| Brent: fade 08:00–09:00, hold 09:00–09:30 (cross-check) | +3.82 | +4.18 / +2.34 | +1.09 | +6.25 |

- **Oil mechanism:**
  - Anchored to the NY clock: summer +3.5bp, winter +3.9bp. A UTC placebo still gives +2.1bp, so part of it is a general morning fade.
  - Scales with the size of the move (Q1 +1.35 → Q5 +6.15bp).
  - Strong Mon–Wed; Thu–Fri weak.
  - Positive in 20 of 24 years.
  - **The entry must be at 09:00:** entering at 09:05 cuts the 2024+ edge from +5.1 to +3.1bp.
- **EQUITY OPEN FADE FAILS:** SPX/NAS/RUT were strong 2003–2018 (t 4–5) and dead since 2019 (2024+ t −0.5 to +0.6). Its correlation with the NAS ORB is +0.005, but it is irrelevant.

**Oil in the book and on a 100K account (10K max DD, 5K daily)**

| Portfolio | Sharpe 2016–26 | Since 2024 | Expected 12-mo $ | 5th pct | Hist max DD | Winning months |
|---|---|---|---|---|---|---|
| BOOK+NAS | 1.89 | 1.29 | +16,420 | +2,343 | 7,889 | 68% |
| BOOK+NAS+REV_B | **2.39** | 1.61 | **+19,744** | **+5,647** | 8,519 | 72% |
| BOOK+NAS+REV_B+OIL | 2.22 | **1.78** | +18,273 | +4,616 | **7,665** | **73%** |
| OIL alone | 0.35 | 0.84 | +1,660 | −5,425 | 12,095 | 51% |

**Verdict on oil:**
- **Real and timing-anchored, but THIN after costs.** Over 2016–2026 it adds volatility without enough net return: the full-period Sharpe falls when it is added. Since 2024 it helps (1.61 → 1.78) and cuts the drawdown (8.5K → 7.2K).
- Its tail is ugly: worst trade −310bp (2020), so it needs a stop.
- **Status: a forward-test candidate at small size, not a book sleeve yet.** It needs the stop and the live 09:00 fill quality measured first.

## 6. Live forward test
| Arm | Account | Magic | Rule | Since |
|---|---|---|---|---|
| A: base | Switch raw 40082929 (bridge 18823, XAUUSD) | 360642 | fade the 15:00 bar at 16:00, exit 16:50; 2-ATR safety stop = 0.5% risk; skip if spread > 1bp | 2026-12-16 |
| **C: OIL open fade** | same account, WTI | 360644 | fade 08:00–09:00 NY at **exactly 09:00:00** (pre-wait to the second), exit 09:30; 2-ATR safety stop = 0.5% risk; skip if spread > 4bp; timer `oil-open-switch4`, log `trades_oil4.csv` | 2026-12-17 (first session) |
| **B: exit 16:30** | same account | 360643 | identical to A except the exit is NY 16:30 (`--exit-hm 16:30`, timer `reversal15-switch4b`, log `trades_switch4b.csv`) | 2026-12-16 |
| **B3: exit 16:30 on the portfolio account** | Switch 40082928 (classic, XAUUSDs, bridge 18822) | 360645 | B rules at the BACKTEST size: fixed 0.86 lot (§3fx 100K sim; stop-out ≈2.8% of equity at ATR 16.5), capped so the 2-ATR stop never risks >4% (`--lots 0.86 --max-risk 4`); third leg of the funded-portfolio account next to the XAU+BTC book (360629) and NAS100 ORB (360632), §3fx. Classic spread 0.76bp vs raw 0.61bp, so expect ~0.15bp/trade less than B. Timer `reversal15-switch3` fires ONLY NY 15:55–17:05 (+18:05–18:15 catch-up), log `trades_switch3b.csv` | 2026-12-17 |

- **Trade log:** `data/v5_runs/reversal15/trades_switch4.csv` (entry/exit price, net bp, spread at entry and exit).
- **Run log:** `data/v5_runs/reversal15-switch4.log`.
- **Telegram:** trade events for 40082929. **Leaderboard:** "NY-15h reversal (fwd test)".
- **Kill/keep:** after 60 trades (about 3 months), compare mean net bp with the 2024+ expectation (+0.15bp at 16:50, raw cost). The per-trade sd is about 11bp, so 60 trades only separate +1.4bp from 0 at t ≈ 1. Expect to need 150+ trades for a verdict on the base arm.
- **A vs B:** both arms take the same entry on the same fills, so their paired difference isolates the exit. The 2024+ expectation is B − A ≈ +0.7bp per trade.
- **Latency:** a run takes 20–45 s on the shared bridge, so fills land around 16:00:30–16:01. E2 shows a 16:05 entry loses most of the edge; watch entry slippage.
- **Exact-second entries (2026-12-16):** a run that starts up to 90 s before the entry time fetches its data, sleeps to the exact second, re-reads the tick and enters. A timed dry run decided 0.42 s after the target. Each trade logs `entry_delay_s` and `entry_slip_bp`, so live timing quality is measured, not assumed.
- **Clock and feed (2026-12-16):** broker stamps are NY+7 within 0.5 s of the NTP host. The one 135–153 s lag was a STALE TERMINAL. The executor uses the host clock for its windows, builds the 15:00 signal from M1 bars up to the live bid, and refuses an entry while the newest tick is > 10 s old (`--max-stale-s`). The feed probe (`feed-lag-probe.timer`, `data/v5_runs/feed_lag.csv`) measures how often terminals go stale.
- **EAT timetable (UTC+3, no DST):** the 15:00 NY signal hour is 23:00–00:00 EAT in winter (Nov–Mar) and 22:00–23:00 in summer. Entry 16:00 NY = **00:00 EAT** (winter) / 23:00 (summer). Exit B 16:30 = 00:30 / 23:30. Exit A 16:50 = 00:50 / 23:50.
- **Disarm:** `systemctl --user disable --now reversal15-switch4.timer` (A), `... reversal15-switch4b.timer` (B).

## 7. Roadmap (updated after round 2)
**Forward-test change: arm B (exit 16:30) is LIVE since 2026-12-16 (the user said yes).**
- **Arm B:** exit 16:30 instead of 16:50. Pre-2024 paired t +3.06, 2024+ +2.50, 2024+ net SR raw 0.94.
- **Optional arm C:** ridge CORE5 + exit 16:30. Its gain over B is t +2.39 pre-2024 and only +0.61 in 2024+.

**Closed in round 2:** the gold-specific residual (E10), cross-pair inputs to ML (E11), magnitude sizing (E6/E12), and other intraday anchors (E13).

**Still open:**
1. **Execution:** a limit order at the 16:00 mid vs a market order. A 16:05 entry loses about 60%, so the first minutes matter; measure live slippage from `trades_switch4.csv`.
2. **Silver on a cheaper venue:** XAGUSD gross +3.25bp in 2024+, but Switch charges 6.8bp. Check Darwinex and other raw venues; it is the same metals flow, so it adds trades rather than independent information.
3. **The big-bar subset** (|z15| > 1, +5.7bp per trade in 2024+) as a **Goat-cost version**: it is the only variant whose per-trade edge clears Goat's 0.9bp comfortably. It failed the pre-2024 paired bar only because it trades 14% of days. Judge it on net bp per trade, not Sharpe, if a Goat account is the target.
4. **Sleeve test** after 100+ forward trades: `/sleeve-test` against BOOK+NAS. It trades 30 minutes a day, so expect near-zero correlation.
## 8. Change log
- **2026-12-16:** `/candle-clock` discovers the behaviour (§3ft) and the holdout is opened once. Arm A live (360642). Round 1 lab E1–E9 run (§3fu). E8 added at the user's request (cross-pair / group relationships). Round 2 (E10–E13) run the same day: the exit is the lever; ridge CORE5 is a small add; cross-pair is redundant; 16:00 is the unique anchor.
