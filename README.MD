# MT5 V5 — systematic gold & crypto trend books, and the research ledger behind them

Long-only, vol-targeted **trend-following on assets that drift up** (gold first, then bitcoin), traded
through MetaTrader 5 on a headless Linux/Wine VPS — plus a research ledger of **several thousand
logged trials**, most of them honest failures. The project is optimised for **net Sharpe after real
broker costs and financing** (research regime U since 2026-09-04; prop-firm-specific results are
partitioned in `RESEARCH-REGIMES.md`).

**Read first:**

- `V5_FINDINGS.md` — the settled ledger (§1 … §3gl). Read its **MANDATORY CONTROLS** before trusting any number.
- `RESEARCH-REGIMES.md` — which conclusions hold under a drawdown wall (P) vs pure Sharpe (U).
- `researchpepers/*-FINDINGS.md` — external papers we replicated, one file per paper.
- `BlogPOST.md` — the plain-English story.

*Last updated 2026-12-22.*

---

> **New here, start with these two:**
> - [`RANK.MD`](RANK.MD) — what survived ~150 pre-registered structures, ranked, in one table.
> - [`RULES.MD`](RULES.MD) — how research is run here: the anti-repetition protocol, the
>   controls, the trap checklist and what every study must document.
>
> `V5_FINDINGS.md` is the full record including the failures; `BEST_FINDINGS.MD` predates §3cj.

## 1. Best findings at a glance

| # | Finding | Number | Where |
|---|---|---|---|
| 1 | **The book = XAU+BTC champion + NAS100 ORB60.** Two near-uncorrelated engines (corr 0.037) | Sharpe **1.89** (2016–26, maxDD −9.8%), 2× cost 1.67; **honest forward estimate ~1.2–1.5** (unseen pre-2016 0.93, walk-forward 1.46; the NAS cell is best-of-16) | §3fd, §3fg |
| 2 | **About half the book is beta.** Timing skill adds +0.37 Sharpe (t 2.07), and it lives in crypto (weakly gold H4), not in a broad set of markets | 0/32 D1 and 0/36 CME markets show skill | §3fh, §3fi |
| 3 | **Kill the shorts.** On drift assets the short side loses in every family tested | long-only roughly doubles long/short Sharpe | §3, `xau-longonly-champion` |
| 4 | **The champion** — long-only EWMAC ∪ breakout, `conc^1.5`, fast vol-target, XAU H4 | ≈1.02–1.10 on 2015+ broker data; **0.69 on clean CME gold 2011–26** incl. financing, DD −19% vs gold −45% | `src/v5/xau_dual_signals.py::champion_signal`, §3dp |
| 5 | **Gold M1 ML scalper** clears Goat/raw cost on held-out years | +4.50bp/trade 2023–26 (t 3.31) but only +0.45bp 2012–22 — a recent-regime edge | §3fc, §3fj |
| 6 | **ZigZag overlay stack** (circuit breaker + downside-vol taper + prob sizing) beats random timing | CME p 0.007, Switch p 0.067 — near miss on the pre-registered bar; forward-testing as arm S | §3dz, §3eu, §3eh, §3fp |
| 7 | **Financing is the largest live lever.** Swap costs −3.79%/yr; BTC carry −40%/yr | −0.29 Sharpe; swap-free gold lifts the XAU sleeve 0.886 → 1.090 | §3q, §3ag, §3cr |
| 8 | **`risk_frac` is a pure dial.** Sharpe invariant ≈1.02 from 0.25% to 4% risk; tail risk is not | 1%→2% doubles CAGR, P(−10% DD) ×24 | `xau-riskfrac-sizing-table` |
| 9 | **Live = backtest.** Trade-by-trade replay on the broker's own bars: NAS ORB 11/11 sessions, REV_B within 1.5bp, book MTM −$827 live vs −$888 replay, ZigZag same exit hour 12/13 | no implementation drift | §3gj |
| 10 | **The current portfolio** = book + NAS ORB + gold 16:00 reversal (REV_B), equal risk, with Switch carry | Sharpe **2.18** (2016–26), 2024+ ≈1.4; BTC weekend P&L omitted by the backtest, so slightly conservative (2.40 → 2.47 without carry) | §3fx, §3gk, §3gl |
| 11 | **Accuracy screen: how good must a forecast be?** IC needed for +0.10 portfolio Sharpe | ZigZag trade R 0.05, REV_B 0.058, XAU next day 0.07, BTC 0.20 (dead: spread on every dial change) | §3gk |

**The single-asset ceiling is real:** XAU alone tops out at ~1.05–1.10. Every attempt to push one
asset further — 40+ overlay configs, regime gates, ML detectors, intraday timing, new data types —
failed (§4). Sharpe comes from *more independent drift*, cheaper *financing*, and *honest sizing*.

---

## 2. The champion recipe

```text
forecast = 0.5·conc( max(EWMAC_mid⁺, Breakout_fast⁺) ) + 0.5·conc( Breakout_fast⁺ ) + 0.15
  ⁺          = clip at 0 (LONG-ONLY)
  conc(s)    = past-only-normalised s^1.5
  EWMAC_mid  = (16,64)/(32,128)/(64,256) days      Breakout_fast = 10/20/40 days
position = forecast × 10% vol-target / EWM vol (half-life 42 H4 bars), buffer 0.1, next-bar fill
```

- Survives 3× cost and a 2-bar delay.
- About half its Sharpe is gold's secular drift. It sells *drawdown control* relative to holding the metal: it does not beat buy-and-hold on gold, it beats it on BTC.
- The discrete live port (3×ATR trail, confidence-scaled risk) gives Sharpe ≈0.97, DD −10%.

---

## 3. What is live (all DEMO, VPS `68.183.91.240`, as of 2026-12-22)

Since 2026-12-03 only **Switch Markets** and **Darwinex** demo accounts run; FTMO, FundingPips and
Goat terminals are stopped. No Switch demo has an account-level drawdown limit (ZigZag keeps its
validated ATR circuit breaker). Hand trades (magic 0) belong to the user and are never touched.

| Account (bridge) | Role | Magic → strategy |
|---|---|---|
| Switch **40080430** (18815, `s` symbols) | strategy-monitoring account: all best strategies side by side | 360595 XAU+BTC book · 360614 PDH gold buy stop · 360626 ML scalper · 360635 scalper TRAIL arm · 360638 scalp basket · 360601 ZigZag A · 360633 NAS100 ORB60 |
| Switch **40082926** (18821, raw, no suffix) | CURATED book + best (from 2026-12-23): strategies are promoted or dropped on evidence through the year | 360650 book XAU+BTC · 360651 NAS100 ORB · 360652 gold 16h reversal B (0.86 lot) · 360636 ZigZag S (0.30%) · 360634 ML scalper (0.5% risk). ZigZag B/V retired 12-23 |
| IC Markets **53208145** (LOCAL desktop bridge 18812, no suffix; restricted on the VPS) | cheapest venue measured: gold ~$0.155/oz all-in, USTEC 0.37bp no commission | 360653 ML scalper (0.5%) · 360654 NAS100 ORB (0.30%) · 360655 ZigZag S (0.30%); `deploy/local/icm-*`, user timers on the desktop |
| Switch **40082928** (18822, `s`) | the production portfolio, no hand trades | 360629 XAU+BTC book · 360632 NAS100 ORB60 (0.3% risk) · 360645 gold 16:00 reversal B (0.86 lot, exit 16:30) · **360649 ZigZag S at quarter weight (0.30% risk, live 2026-12-22)** |
| Switch **40082929** (18823, raw) | scalpers, ZigZag, forward tests | 360631 scalper · 360637 scalp basket · 360630 ZigZag B · 360642/360643 NY-15h reversal A/B · 360644 oil 09:00 open fade · 360646 NAS100 ORB |
| Darwinex 3000112593 (18817) | ZigZag | 360606 ZigZag · 360610 ZigZag C |

**Support jobs:** `bridge-watchdog` (restarts a wedged terminal), the 2-slot ZigZag queue `deploy/zz_slot.sh` (caps peak RAM on the 4 GB VPS), `zigzag-trail-watch` (every minute), weekly statement PNG for 40082928, `leaderboard` (weekly), `trade-events-*` Telegram alerts + weekly P/L
per account, `desk-brief` (daily), `scalp-drift-weekly` (PSI feature drift, Saturdays), `xau-advisor`
and digests (information only), FF-calendar / FRED / futures-roll fetchers.

**Stopped (do not re-enable unasked):** Trail-runner, Advisor executors, FundingPips/FTMO/Goat bots,
Pepperstone, the pyramid contest bots, the trail scalper (stopped 2026-12-21 for RAM), ZigZag C on Switch
(360613, killed by the forward audit 2026-12-09).

**Judging live arms:** `/forward-audit` turns each arm into KEEP / KILL / UNDECIDED with trades still
needed. Live record so far is small: the scalpers are −3.7R over 18 trades (backtest expectation is
positive but noisy); ZigZag S vs V isolates the prob-sizing dial and needs ~100 trades.

---

## 4. What does NOT work (closed — do not re-run without a new data type)

The negative results are most of the value. Each is in `V5_FINDINGS.md` with its controls. Most
failures come down to five recurring reasons:

- **(a) drift in disguise:** looked good only because gold/BTC go up;
- **(b) cost wall:** a real effect smaller than the spread;
- **(c) exposure/leverage in disguise:** less risk, not more skill;
- **(d) timing ≈ random:** fails a random-timing null;
- **(e) measurement artifact:** leak, bar-order or a null bug.

### Overlays on the champion (§3w–3at)

| Tried | Result | Why it failed |
|---|---|---|
| ADX / regime **gates** | 1.084 → 1.007, DD worse, t −2.88 | (c) cuts exposure in trends' early phase; regimes are known only after the fact |
| **Scale-in / averaging down** (54 variants) | lose at matched CAGR | (c) it is leverage; plain higher `risk_frac` does it better |
| Five lifts, 6-component stack, vol taper | 0/29, 0/29; taper failed replication (1/4 sleeves) | collinear with the champion (+0.85) or a post-2022 artifact |
| **Risk oracles** (perfect foresight of future vol / MAE) | +0.085 Sharpe, t +0.68 | even perfect risk knowledge is worth little to a vol-targeted trend book |
| **Profit locks, breakeven stops, scaling out** | lock 50% of peak: 86% wins but −85% return; BE stop −6.4bp/trade | cut the right tail that pays for trend following |

### Entry timing (§3v, 3bi, 3db, 3dg, 3dk)

| Tried | Result | Why it failed |
|---|---|---|
| **ICT/SMC** (12 concepts + 4 confluences), **liquidity sweeps** | 0 survivors; "mitigation" works backwards | (d)/(a) every zone loses to a flat ATR offset at the same distance |
| **Turning-point / pivot detectors** | top oracle +1.25, best detector +0.09 | (d) a pivot is only knowable after confirmation, when the move is gone |
| **ZigZag** (HistGB, XGB/CatBoost, longer windows, payoff label) | live Sharpe = gold's; random timing p 0.48 | (a)/(d) the model learns gold's drift, not bottoms |
| **Wait for a pullback / limit entries** | filled −22.8bp vs skipped +17.9bp | adverse selection: the dips that fill are the ones that keep falling |

### Intraday / short horizon (§3be, 3bx, 3cc, 3dh, 3di)

| Tried | Result | Why it failed |
|---|---|---|
| **M15–H1 trend, next-bar fade, overnight drift** | gross edges real, net negative | (b) M15 needs a 0.587 hit rate to break even vs 0.510 at D1 |
| **Session ORB, release trigger (08:30 ET)** | p 0.84 after fixing the null | (e) the first "significance" was a cost offset inside a zero-mean null |
| **Candle language** (n-gram over candle tokens) | +0.0095 nats/token, hit 52.3% | (b) real information, too small to pay the spread |
| **BERT-style candle transformer** (pretrained pre-2024, frozen) | OOS masked-token loss *worse than token frequencies*; in ZigZag fails the timing null | no H1 sequence information exists to learn; the training gain was memorisation (§3dl) |
| **Volume footprint** (Binance taker-buy delta, CVD, absorption; PAXG for gold) | 0/48 screen cells; ZigZag with features 0.84 vs 0.93, absorption gate p 0.24; book overlays p 0.28 | aggressor flow mostly restates the bar's price move; gold has no real volume outside CME (§3do) |
| **5-min ORB Stocks in Play** (share CFDs) | direction beats random by ~1 Sharpe gross; net −10 | (b) CFD spread = 0.66R per side vs the paper's 0.01R |

### ML / AI (§3dj and memory)

| Tried | Result | Why it failed |
|---|---|---|
| **Meta-labeling, DQN/RL, LLM H4 trader** | ≤ always-long; DQN = random | (a) every learner rediscovers "be long" |
| **LSTM + MADL loss** (paper) | no loss beats buy & hold | (e) sign() has zero gradient, so it never trains; (a) others collapse to always long |
| **Regime / direction classifiers** | 79/80 negative as P&L; 5.9σ AUC lift gave −0.70 Sharpe | AUC is payoff-blind: accuracy on small moves, losses on big ones |
| **ZigZag meta-models**: two-detector P(top)×P(bottom) map, recency-weighted training, TabPFN v2 / HistGB / logistic on the trade list | 0/13, 0/7; trade-list AUC 0.47–0.50 | the trade list carries no win/loss information any model class reaches (§3gf, §3gh, §3gi) |
| **Vol forecasting for ZigZag** | even PERFECT future-vol foresight: −0.44..+0.15 Sharpe | closed by the oracle before any model (§3gg) |
| **Pooled crypto sizing dial** (HistGB, 5 coins, weekly) | BTC IC +0.044 (t 0.9); sleeve t −1.17; book 2.29 → 2.24 | needs IC ≈0.20 because the BTC spread is paid on every dial change (§3gl) |

### Factors, data, sizing and book construction

| Tried | Result | Why it failed |
|---|---|---|
| **Factors/data:**<br>• value, BAB, skew, seasonality<br>• COT<br>• IV/VRP<br>• real yields, DXY<br>• volume zones<br>• TV ratings<br>• XS-momentum | 0 keepers in ~1,100 trials | (a) contrarian readings have the wrong sign on a drift asset; the identity excess(L)+excess(S) = −2×drift |
| **ZigZag variants**: probe-at-0.55 pyramid, 720-cell best search, tops/shorts, random 1:4R on M1 | 0/6; live arm S is #2/720; shorts lose; 1:4R hit 20% at every size | the 0.55 fizzles lose more than the cheaper entry saves; random brackets net −spread (§3gc–§3ge) |
| **Martingale, lot progressions, grids** (*Dynamic Grid Trading*) | ruin 71–97%; DGT loses to a matched constant-mix | (c) win/loss signs are serially independent (z +0.88), so a progression is leverage |
| **Shorts / long-short on gold** | lose on every signal tested | (a) shorting a drifting asset pays the drift |
| **Wider books** (weak sleeves) | 1.67 → 1.04 | weak sleeves dilute more than they diversify |
| **Optimised weights** (HRP / RMT / CVaR / ERC) | 0/20 vs equal weight | estimation error > the gain |

---

## 5. Live leads (real effect, not yet proven enough to deploy at size)

| Lead | Evidence | What's missing |
|---|---|---|
| **NAS100 ORB60** (live) | discovery net +0.85, family p 0.005; book 1.47 → 1.89 | holdout year only +0.35; forward test with −60R kill |
| **ML gold scalper** (live, 4 arms) | +4.50bp 2023–26, +3.30bp in 2026 | edge absent 2012–22; PSI drift watched weekly |
| **ZigZag S overlay stack** (live, also 1/4 weight on the book account) | random-timing p 0.007 CME / 0.067 Switch; adds book Sharpe 2.15 → 2.25 (corr +0.08) | the Switch p misses 0.05; book-lift paired t +0.93, not significant |
| **PDH gold buy stop** (live) | §3ex net +0.76 at level fill | entry slippage kill rule (> 2bp over 40 fills) |
| **BTC trend sleeve** | §3fa pooled t +2.74, 5/5 coins beat holding | carry cost at retail venues |
| **Swap-free gold** | +0.20 Sharpe on the XAU sleeve | availability per venue |

**Path to Sharpe 3:** combined Sharpe → s/√ρ for many sleeves; at ρ ≈ 0.11 the ceiling is ~2.4.
A new sleeve must have correlation to the book < (s/3)² ≈ 0.07 and pass `/sleeve-test`. Recent hunts
found none: sleeve hunt 0/40 (§3fe), 13 external sources 0 (§3ff), non-XAU mean reversion 0/9 (§3fl),
calendar/event 0/9 (§3fm), crypto structure 0/6 (§3fn), ZigZag 15-min cadence no gain (§3fo).

---

## 6. Research papers replicated

| Paper | File | Verdict |
|---|---|---|
| Zarattini, Barbon & Aziz — 5-min ORB on *Stocks in Play* (SSRN 4729284) | `researchpepers/ssrn-4729284-FINDINGS.md` | Direction effect **replicates** (beats random by ~1 Sharpe gross); untradeable on share CFDs (spread 0.66R/side); moved to crypto → the cost-fragile lead above |
| Michańków et al. — MADL loss (J. Comp. Sci. 2024) | `researchpepers/MADL-S1877750324001686-FINDINGS.md` | **Does not replicate.** sign() has zero gradient, so "MADL-trained" = an untrained network; every loss → "always long" |
| *Dynamic Grid Trading* (arXiv 2506.11921) | §3df | Lower drawdown is lower exposure; loses to a matched constant-mix |
| SSRN 7445798 (prop-firm barrier maths) | `researchpepers/ssrn-7445798.pdf` | Read, not yet written up |

---

## 7. Potential research directions

Ranked by how well the evidence supports them. The pattern is consistent: **signal research on
gold price bars is exhausted; gains came from new independent drift, cheaper carry and better
execution.**

| # | Direction | Why it is promising | First concrete step |
|---|---|---|---|
| 1 | **More independent drift sleeves at honest cost** | The only lever that ever lifted Sharpe (gold 1.1 → book 1.26–1.6); class correlations ≈0–0.2 | Re-cost the drift-class portfolio's D1 legs with real Switch/FundingPips CFD spreads and swaps; add the sleeves that survive |
| 2 | **Financing / venue optimisation** | Swap is −0.29 Sharpe, larger than any signal gain; swap-free gold is worth +0.20 on its sleeve | A monthly carry census across venues; route each sleeve to its cheapest-carry venue |
| 3 | **Forward-test the cost-fragile leads** (BTC opening breakout, prior-high break) | Both are real effects whose verdict depends on fill quality, which only live fills can measure | Demo executors with their own magic numbers; compare realised slippage with the backtest's assumption |
| 4 | **Sizing layer: stream-level risk equalisation** | Worth about +0.3 Sharpe in the drift portfolio; implementable live; not a signal | Port the equaliser into the book executor; paper-run beside 360595 |
| 5 | **Genuinely new data types** (not derived from price bars) | 80/80 price-derived regime features failed: the information is not in OHLC | Crypto funding rates and on-chain flows for BTC; gold ETF holdings/flows; central-bank purchases (all retail-observable) |
| 6 | **Prospective intraday data capture** | Switch keeps only 100k M1 bars and ~1 month of ticks; every tight-stop study needs finer bars | A daily M1 + tick archiver on the VPS (like the FF-calendar archiver), feeding tick-imbalance-bar studies later |
| 7 | **Different venues for proven-but-blocked effects** | ORB "Stocks in Play" replicates in direction but needs per-share commissions; the ETH breakout needs ≤0.05% cost | Price a direct-market-access stock broker and a low-fee crypto venue; only proceed if executable retail |
| 8 | **Forward-test the best combination** (done as a backtest in §3dm: 1.391, t 2.37, fails 2× cost) | The only mix to clear t ≥ 2; its fate is one unmeasured number, live stop slippage | Read the fill probe 360599's slippage log; build a BTC-ORB demo executor; re-run `v5_combo_survivors.py` with the measured costs |

**Open now:**
- **GDELT news: CLOSED at Stage A (§3gm).** 120.8M machine-coded events 2017-26: ridge OOS IC −0.012 (XAU) / +0.018 (REV_B) vs IC* 0.06-0.07, dial t −0.62 / +0.46, family p 0.409. Stage B (LLM tagging of 244K saved headline slugs) is optional, with a weak prior.
- **Before any new forecasting model, run the accuracy screen** (`scripts/accuracy_screen.py`): if the target needs IC > ~0.05, don't build it.

**Not worth more time** (closed on mechanism):
- entry-timing detectors;
- ICT/SMC;
- intraday trend on gold;
- loss-function or model-class swaps;
- overlays on the champion;
- grids and martingales;
- shorts on drift assets.

---

## 8. Methodology — the actual product

Thousands of failures are only informative if the measurement is trustworthy. `V5_FINDINGS.md` holds
the full MANDATORY CONTROLS. The laws that changed answers:

**Costs and benchmarks**
- **Floor costs at live quotes.** CSV spread columns understate venues by up to 10×. Measure by sampling ticks, and run a **2× cost stress before any book test** (§3di).
- **Benchmark against the incumbent and against holding the asset, not zero.** Since excess(LONG) + excess(SHORT) = −2 × drift, a long/short rule on a drift asset must beat *always long* to show skill.
- **Gate overlays at MATCHED VOL** (paired t, years better). Raw paired returns punish de-risking; DSR is vacuous for overlays because they all inherit the base's edge.

**Nulls**
- **Random timing / random direction nulls.** A detector that matches circular-shifted timing has no timing skill (ZigZag p 0.48).
- **Max-stat nulls on GROSS, signed.** A cost offset inside a zero-mean null manufactures significance (the ORB p 0.0000 → 0.84 episode). If flipping a parameter that shouldn't matter flips the verdict, run that flip first.
- **Clearing a max-stat null qualifies the family**, not the arg-max cell; deploy the most robust cell.

**Sampling traps**
- **Measure the SKIPPED sample.** Limit orders fill on losers; the skipped trades are the winners.
- **Window extremes are tautologies.** "At the N-day high" is determined by the window's return sign; split by outcome first.

**Labels and oracles**
- **Oracle ceiling first.** Hindsight-trade a label before building a detector for it; bottoms were worthless.
- **AUC is payoff-blind.** Report EV per fire beside hit rate, and print the base rate next to every hit rate.

**Leaks**
- **Lookahead probes:**
  - truncation invariance (`src/evaluation/lookahead_probe.py`);
  - an intrabar leak screen (`intrabar_leak() > 0.15` refuses a series);
  - cross-timeframe resampling is lookahead (a bar stamped t is only known at t + duration);
  - multi-broker splices are leaks.

**Measurement mechanics**
- **Tight stops need fine bars.** With a stop of ~one bar's range, the bar order decides the trade. Use M1, or calibrate the coarse result against M1, and report the pessimistic bound.
- **Watch the units.** Dollar constants don't transfer across instruments; bar-count lookbacks don't transfer across timeframes.
- **Record the trial array.** An unrecorded grid makes DSR unreproducible.

---

## 9. Layout

| Path | What |
|---|---|
| `src/v5/xau_dual_signals.py` | champion & long/short signals |
| `scripts/v5_basket_challenge.py`, `scripts/v5_basket_challenge_exec.py` | book engine + guard-first executor (`--config`) |
| `scripts/v5_xau_champion_lifts.py` | `engine_v`, `vol_match`, `report()` — the matched-vol overlay gate |
| `scripts/v5_book_overlays.py` | `sleeve_returns()` — per-sleeve champion streams for book tests |
| `scripts/v5_zigzag_ftmo.py`, `scripts/v5_zigzag_live_wf.py` | live ZigZag executor (all arms, `--config`) + its walk-forward replay |
| `src/evaluation/controls.py` | shared controls: `family_p`, `paired_t`, `vol_match`, `verdict_card` |
| `scripts/v5_xau_advisor*.py`, `src/v5/xau_advisor_model.py` | adverse-move advisor, notifier, executor |
| `configs/` | one JSON per deployed book / venue |
| `deploy/` | systemd units, wrappers, VPS provisioning (`vps_provision.sh`) |
| `researchpepers/` | papers + per-paper FINDINGS |
| `data/` | market data (**git-ignored**: data never goes in git) and `data/v5_runs/` reports |

Recent research scripts:

| Script | § |
|---|---|
| `v5_orb_stocks_in_play.py` | §3dh |
| `v5_orb_xau_btc.py`, `v5_orb_book_integration.py` | §3di |
| `v5_madl_lstm.py` | §3dj |
| `v5_zigzag_madl.py` | §3dk |
| `v5_zigzag_bert.py` | §3dl |
| `v5_footprint_build.py`, `v5_footprint_{screen,zigzag,book}.py` | §3do |
| `v5_combo_survivors.py` | §3dm |
| `v5_dgt_grid.py` | §3df |
| `v5_advisor_pnl.py` | §3de |
| `dts_engine.py`, `v5_nas_orb_executor.py` | §3fd (NAS ORB) |
| `v5_scalp_detector.py`, `v5_scalp_executor.py`, `v5_scalp_v2.py`, `v5_scalp_combo.py` | §3fc, §3fj, §3fk |
| `dts_sleeve_hunt.py`, `sleeve_test.py`, `ext13_tests.py` | §3fe, §3ff |
| `validate_book.py`, `validate_book_benchmarks.py`, `skill_vs_beta.py` | §3fg–§3fi |
| `nonxau_hunt.py`, `calendar_hunt.py`, `crypto_hunt.py` | §3fl–§3fn |
| `v5_zigzag_m15_cadence.py`, `v5_zigzag_edge_stack.py` | §3fo, §3fp |
| `orb_own_open.py`, `orb_hk_switch.py`, `fetch_histdata.py`, `spread_sampler.py` | §3gb |
| `v5_zigzag_probe_pyramid.py`, `random_1to4_m1.py`, `v5_zigzag_best_search.py` | §3gc–§3ge |
| `v5_zigzag_two_detector.py`, `v5_zigzag_vol_oracle.py`, `v5_zigzag_recency.py`, `v5_zigzag_tabpfn.py` | §3gf–§3gi |
| live parity replay (`data/v5_runs/live_parity/report.md`) | §3gj |
| `accuracy_screen.py`, `crypto_dial.py` | §3gk, §3gl |
| `gdelt_news_pull.py`, `gdelt_news_test.py` | §3gm GDELT news Stage A (FAIL) |

**Claude skills** (`.claude/skills/`): `/idea-intake` (first step for any idea), `/quant-validate`,
`/sleeve-test`, `/skill-vs-beta`, `/prop-sim`, `/intraday-backtest`, `/forward-audit`, `/book-desk`,
`/xau-desk`, `/mt5-deploy`, plus the `/trader-*` day-trader pack.

---

## 10. Ops gotchas

**The shared bridge**
- **One MT5 session per bridge, shared over rpyc.** Never call `mt5.shutdown()` from a job: it drops the session for every other job on that bridge (2026-11-04 incident). High-frequency jobs must yield to peers' `/tmp/*.lock`.
- **`np.float64` must never cross the rpyc bridge.** Cast to `float` at the boundary.

**Time and history**
- **HistData timestamps are New York wall clock WITH DST**, not fixed EST (fixed in `fetch_histdata.parse()`; it once voided a source check).
- **Check the weekday before calling missing bars an outage** (the "12-19 gap" was a Saturday).
- **Clocks:** the Switch server is New York + 7h all year (16:30 server = 9:30 ET). Three gates once died because host time was used instead of server time.
- **Switch caps history:** M1 holds only 100,000 bars (~3 months). Plan intraday studies prospectively, since broker tick retention is ~1 month.

**Account state**
- **Sticky guards:** prop-style `phase_complete` latches flat forever; re-derive guards per venue, never copy them.
- **Manual trading trips the bot guard** on a shared account; never mix hand trades and a bot.
- **Account switching:** a cached `common.ini` beats the startup ini, and `term_running()` makes a restart a no-op.

**Wine and systemd**
- Any systemd unit launching Wine needs `KillMode=none`.
- Never `systemctl stop mt5-terminal`: it kills every instance.

**Repo hygiene**
- This repo can have **concurrent Claude sessions**; check `git reflog` before assuming data loss.
