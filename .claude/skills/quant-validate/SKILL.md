---
name: quant-validate
description: >-
  Validation checklist and tools for ANY trading-strategy claim in this repo (a backtest, a filter, an
  overlay, a new sleeve, an indicator, a "this setup works" idea). Encodes the controls learned from 150+
  closed studies in V5_FINDINGS.md: oracle first, pre-registration, gross bootstrap max-stat, matched-vol
  paired t, fixed event set, random-filter control, drift/hold benchmark, decision-bar gating, leak screens,
  cost realism, holdouts opened once. Use when the user says "does this work", "backtest this", "test this
  idea", "is this significant", "validate", "add this filter", "improve the Sharpe", or before any result is
  written to V5_FINDINGS.md / RANK.MD or deployed.
---

# quant-validate

A result is not a result until it passes this list. Run the checks in order and stop at the first fatal one.
Report every number beside its control, never alone.

## 0. Before any code
1. **Executability.** Can a retail account trade it? This means the venue, symbol, spread, swap, minimum lot and session. Market making and HFT are out (memory: retail-accessible-only).
2. **Oracle ceiling (control #5).** Hindsight-trade the label at the entry you would really get, which is the CONFIRMATION bar, not the pivot. If a perfect detector can't clear cost, stop here.
3. **Pre-register.** Write `data/v5_runs/<study>/PREREG.md` before running. It holds the cell grid (the trial array), the pass bar, the holdout window and the selection rule. Holdouts are opened ONCE, after the discovery verdict is on disk.

## 1. Data hygiene
- **One source per study.** Never splice brokers: the multi-broker H4 leak.
- **Leak screen.** Check `intrabar_leak() > 0.15`; FX D1 files leak ret[t+1].
- **Cross-timeframe resamples are lookahead.** A bar stamped t is known only at t + duration.
- **Gate on the DECISION bar, not the entry bar.** §3eu had a 1-bar lookahead.
- **Server clock ≠ host clock.** Switch is NY+7. Convert explicitly.
- **Volume on CFD feeds** is tick volume, about 60% zeros on Switch M15. Volume filters can DRIFT out of sample. In the 2026-12 dts study, a v1.5 filter fired 317 times over 22 years but only 1–18 times in the holdout.

## 2. Costs: realistic and in the right units
- **Use the venue's own spread** from `data/v5_runs/symbol_census/*_census.csv`.
- **Apply index/FX/metal spreads in BASIS POINTS of price**, not fixed points. A 2026 point spread overcharges 2003 four-fold; in the dts study this flipped NAS100 net Sharpe from −1.06 to +0.85.
- **Model swap/carry** for anything held overnight. Swap is −3.79%/yr on the book.
- **Report gross, net and 2× cost.** A rule that dies at 2× cost is fragile.
- **Same-bar ambiguity.** Stop-first is the pessimistic bound. Report it, and resolve on M1 where it matters.

## 3. Benchmarks a long-only rule must beat
- **Hold over the same holding minutes:** the drift baseline. Sample it on RANDOM days and random slots, NOT only on trigger days. Breakout days are up-days by construction, which inflates the baseline from +0.03R to +0.28R.
- **Same entries, EOD exit.** Does the bracket add or subtract?
- **Buy-and-hold over the full period**, for anything that is long most of the time.

## 4. Significance
- **Bootstrap GROSS daily returns.** Stationary bootstrap, mean block 5, recentred. Apply costs deterministically afterwards. A cost inside a zero-mean null manufactures significance. Tool: `scripts/v5_intraday_m1.py::reality_check`.
- **Signed max-stat over the whole family.** Never judge the best cell alone.
- **DSR is vacuous** for agreeing grid cells. Record the trial array instead.
- **Both halves positive, and positive in the holdout.**

## 5. Overlays, filters and sizing dials
- **Event set FIXED.** Use `scripts/v5_zigzag_two_axis_sizing.py::assert_fixed_event_set`.
- **Compare against a random same-count filter or dial** (1,000 draws). Pass = at or above the 95th percentile.
- **Matched-vol paired t** against the base: `scripts/v5_btc_two_cell.py::paired_t` + `vol_match`. A raw Sharpe change from de-risking is leverage, not edge.
- **Hit rate is payoff-blind (control #8).** Print EV/fire and the breakeven hit rate beside any accuracy or AUC.
- **Time-Machine-style Monte Carlo verdicts** (an i.i.d. bar bootstrap) measure barrier geometry, not edge. The 2026-12 dts test found correlation with realised R of +0.01.

## 6. Combination (the path to a higher Sharpe)
- **Equal risk across sleeves.** HRP/RMT/CVaR went 0/20 against it.
- **Report** the correlation matrix, combined SR and maxDD, the matched-vol t against the book, and the holdout slice.
- **Diversification ceiling.** N sleeves of Sharpe s at mean correlation ρ give s·√(N/(1+(N−1)ρ)), which tends to s/√ρ. Sharpe 3 needs ρ < (s/3)².

## Tools: ONE canonical library, `src/evaluation/controls.py`
Import from it; never copy a control into a new script (the old per-script copies exist only for history).
Its copies are pinned to their originals and to known answers by `tests/test_controls.py`.

| need | call |
|---|---|
| family significance (gross null, net statistic) | `controls.family_p(G, K)` (wraps `reality_check`) |
| signed max-stat over cells | `controls.maxstat_signed(store, draws, block)` |
| overlay / combination test | `controls.paired_t(a, b)` (matched vol) |
| exit test | `controls.assert_fixed_event_set(control, candidate)` |
| leak / bad-feed screens | `controls.intrabar_leak(d)`, `controls.daily_bar_check(idx)` |
| baselines and placebos | `controls.drift_baseline`, `random_filter_pctile`, `placebo_pctile` |
| the pass bar, printed | `controls.verdict_card(name, gross, cost, family=, baseline_ev=, ev=, holdout=, control_pctile=)` |
| DSR / PBO / lookahead | re-exported: `controls.deflated_sharpe_ratio`, `pbo_cscv`, `probe_lookahead` |
| does it earn a slot in the book? | `scripts/sleeve_test.py file.csv:COL` (see /sleeve-test) |
| has it been tried? | `scripts/idea_intake.py words...` (see /idea-intake) |
| intraday ORB engine | `scripts/dts_engine.py` (see /intraday-backtest) |
| prop pass rate | see /prop-sim |

## Output contract
End with one table: cell → gross / net / 2× cost / H1 / H2 / control percentile or p / holdout → verdict (PASS, LEAD or CLOSED). Then append a `V5_FINDINGS.md` section and a memory entry. Python is `.venv/bin/python` locally. Research runs locally, never on the 4 GB VPS.
