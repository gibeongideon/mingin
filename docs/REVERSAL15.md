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

## 6. Live forward test
| Arm | Account | Magic | Rule | Since |
|---|---|---|---|---|
| A: base | Switch raw 40082929 (bridge 18823, XAUUSD) | 360642 | fade the 15:00 bar at 16:00, exit 16:50; 2-ATR safety stop = 0.5% risk; skip if spread > 1bp | 2026-12-16 |

- **Trade log:** `data/v5_runs/reversal15/trades_switch4.csv` (entry/exit price, net bp, spread at entry and exit).
- **Run log:** `data/v5_runs/reversal15-switch4.log`.
- **Telegram:** trade events for 40082929. **Leaderboard:** "NY-15h reversal (fwd test)".
- **Kill/keep:** after 60 trades (about 3 months), compare mean net bp with the 2024+ expectation (+0.15bp at 16:50, raw cost). The per-trade sd is about 11bp, so 60 trades only separate +1.4bp from 0 at t ≈ 1. Expect to need 150+ trades for a verdict on the base arm.
- **Disarm:** `systemctl --user disable --now reversal15-switch4.timer`.

## 7. Roadmap (updated after round 2)
**Recommended forward-test change (needs the user's yes):**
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
