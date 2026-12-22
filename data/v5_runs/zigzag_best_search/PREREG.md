# PREREG: ZigZag joint best-version search + win-rate frontier (2026-12-22, before any run)
User: "search for the best version of the ZigZag, also a version with high win rate not caring the cost".

## Incumbent
Live arm S (360636): P ≥ 0.60, 3 ATR stop + trail, TP 4.3R, hold 120, same-day breaker k=1.0, downside-vol taper (0.5×
when downside vol(500) ≥ its rolling median(2000)) and LIN probability sizing. §3fp: near-miss vs random timing.

## Part A: joint grid (720 cells)
thr {0.55, 0.60, 0.65, 0.70, 0.75} × stop/trail ATR {2, 3, 4, 5} × TP {2R, 4.3R, none} × hold {60, 120, 240} ×
breaker {off, on} × overlay {none, taper+LIN}. Cached walk-forward probabilities; one position at a time; entry at the
next open + spread (CME $0.25, Switch $0.34 Goat); Switch longs pay −6%/yr swap. Overlay weights are normalised to mean 1.
- **Selection (fixed):** the cell with the highest Sharpe on CME 2012-01 → 2020-12 (DISCOVERY).
- **Out of sample:** CME 2021-01 → 2026-11 and Switch 2021-01 → 2026-12 (Switch 2018+ also reported).
- **Null:** 200 circular shifts of the probability series within the CME window (breaker and vol state unshifted);
  the null statistic is the MAX discovery Sharpe over all 720 cells.
- **Pass (all):** (1) the pick's discovery Sharpe > the 95th percentile of the max-of-grid null; (2) the pick beats the
  incumbent out of sample in BOTH sources with matched-vol paired t ≥ 1.65; (3) Sharpe at 2× spread > 0 OOS.
- Also reported: how well cell rankings agree between CME discovery and Switch (Spearman), and the incumbent's
  rank in the grid.

## Part B: win-rate frontier, cost ignored (spread 0)
Fixed bracket, no trail: thr {0.60, 0.70, 0.80} × TP {0.1, 0.25, 0.5, 1.0} ATR × SL {2, 3, 5, 10} ATR, hold 120, breaker
on. Win = R > 0. Every cell is printed beside the SAME bracket on random entries (50 draws, same count, same window)
plus the EV gross and at the Goat spread. Not a pass/fail test; it is the menu the user asked for.

## Expectation
Part A: 0 pass. §3dt found exit picks do not transfer between sources; the pick will look good in discovery and regress
to the incumbent out of sample. Part B: win rates of 90%+ are reachable, almost all of it from the bracket (random
entries ~85-95%), and EV turns negative once the spread is counted.

## Amendment 1 (2026-12-22, before any run): Part C, sell the tops
User mid-run: "I was also expecting the ZigZag to detect the top and sell".
- Top probabilities: the existing mirror-model walk-forward cache (`zigzag_long_history/<src>/probs_top.csv`, §3dy).
- **C1 short-only grid (180 cells):** thr {0.55..0.75} × stop/trail {2,3,4,5} ATR × TP {2R, 4.3R, none} × hold {60,120,240};
  short at the next open − spread, trailing stop above; short swap 0 (Goat gold short swap is small; flattering, noted).
  Same protocol: pick on CME 2012-2020, OOS CME/Switch 2021-26, max-of-grid null with 200 circular shifts of P(top).
  Benchmark: random-timing shorts lose gold's drift, so the bar is the null, not zero.
- **C2 long + short:** the incumbent (bottoms, long) plus the C1 pick (tops, short), one position at a time (long wins a
  tie), vs the incumbent alone: OOS matched-vol paired t in both sources.
- Pass = the same three bars as Part A, for C1 and for C2.
- Law faced: excess(LONG) + excess(SHORT) = −2 × drift; gold rose ~4x 2015-26, so any short must beat a strongly
  negative random-short baseline AND not just give back drift. Expectation: 0 pass.
