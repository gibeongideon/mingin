# PREREG: two-detector round — top exit, the detector map + ML, and ideas 3-6 (2026-12-22, before any run)
User: "run the top exit and the two-detector map, then try the rest the best we can".

## Base (incumbent = live arm S, §3ge #2 of 720)
P(bottom) ≥ 0.60, 3 ATR stop + trail, TP 4.3R, hold 120, same-day breaker, downside-vol taper + LIN sizing.
Engine `v5_zigzag_best_search.engine` (regression CME 0.558). CME GC 2012-26 ($0.25), Switch XAUUSDs 2018-26 ($0.34 Goat,
long swap −6%/yr). P(top) = the mirror-model cache (§3dy). Discovery = start → 2020-12; OOS = 2021-01 → end.

## Common pass bar (every cell, both sources unless stated)
(1) OOS matched-vol paired t vs the incumbent ≥ 1.65; (2) the discovery difference has the same sign; (3) the cell
beats its own random control (below) at ≥ 95th percentile over the full period. Family: 13 trading cells; a pass in one
source only = LEAD.

## Idea 1: P(top) as an EXIT for the long (6 cells)
EXIT_x: while long, if P(top) at a bar close ≥ x → exit at the next open. TIGHT_x: from that bar the trail tightens to
1.5 ATR. x ∈ {0.60, 0.70, 0.80}. Control: the same rule with P(top) circularly shifted (200 shifts).

## Idea 2: the two-detector map, then ML
- MAP (diagnostic): bins {0, .2, .4, .5, .6, .7, 1} on P(bottom) × P(top) = 36 cells; forward 24-bar log return minus
  the window's mean (excess over drift), bp. Replication = Spearman of cell excess CME disc vs CME OOS and vs Switch OOS
  (cells with n ≥ 200). Gate for ML: replication > 0.3 in both.
- ML (run regardless, so the gate is checked): logistic regression and a small HistGB on [P_bot, P_top, ΔP_bot(3),
  ΔP_top(3), P_bot × P_top] → sign of the 24-bar excess. Trained on CME discovery only (last 24 bars purged); applied
  unchanged to CME OOS and Switch OOS (transfer). Reported: OOS AUC (noise floor for K=2 ≈ +0.0014).
- ML cell (1 trading cell, the better model by CME-disc AUC): the entry fire becomes "ML score ≥ the CME-disc quantile
  that matches the base fire rate", breaker on, same exits and overlay. Control: circular shift of the score.

## Idea 3: half size when P(top) is also high at the entry (2 cells): P(top) ≥ 0.50 / 0.60 at the signal bar.
## Idea 4: half size unless CONFIRMED: P(bottom) rose and P(top) fell over the last 3 bars (1 cell).
## Idea 5: half size unless SILVER agrees: CME panel P(bottom) on SI, max over the last 6 bars ≥ 0.60 (1 cell, CME
   2018-26 only; discovery 2018-2020). Switch not run (different clock base).
Controls for 3-5: the same NUMBER of trades halved at random (200 draws). Sizing keeps the event set.
## Idea 6: bear-regime top shorts added to the long (1 cell): short when P(top) ≥ 0.60 AND close < 200-day SMA AND the
   50-day EMA is falling; mirrored incumbent exits; short swap 0. Long wins a tie. Control: P(top) shifted (200).

## Expectation
Idea 1: small or none (§3fr near-TP runners and the giveback family: early exits cut winners). Idea 2: replication
low; the ML AUC within noise of the detectors themselves. Ideas 3-5: sizing dials may show a small lift (taper
precedent) but rarely in both sources. Idea 6: fails (§3dy S200, §3ge Part C). Most likely 0 pass.
