# PREREG: TabPFN on the ZigZag trade list (2026-12-22, before any run)
User: "try TabPFN on the trade list". Priors: per-trade meta-labelling failed twice on the trend bot
(xau-per-trade-prob-sizing-disproven), champ-meta oracle ≈ 0, §3em entry advisor p 0.655, §3gf two-detector ML AUC 0.498.
What is new: a pretrained tabular foundation model built for small samples (~1,400-2,200 trades).

- **Trades:** live arm S (thr .60, 3 ATR trail, TP 4.3R, hold 120, breaker, taper+LIN), CME 2012-26 + Switch 2018-26.
- **Features at the signal bar (~35):** the 24 live detector features, P(bottom), P(top), taper state, same-day move in
  ATR, 120/240-bar stretch and momentum, EMA200 distance, NY hour, weekday.
- **Target:** win (R > 0). **Walk-forward by year:** train on trades whose EXIT is before 1 Jan of year Y (no label
  leakage), predict trades signalled in Y. First test year CME 2015, Switch 2020.
- **Models:** TabPFN v2 (local CPU; v2.5+ weights need an account, not used) vs HistGB vs logistic regression on the same folds.
- **Trading use (fixed):** half size when the prediction is below the 33rd percentile of that fold's TRAINING
  predictions (causal), same trades (event set kept). Control: the same number of trades halved at random (200 draws).
- **Pass (TabPFN, both sources):** (1) OOS AUC > 0.5 with z ≥ 2 (Hanley-McNeil SE); (2) sizing ≥ 95th percentile of the
  random control; (3) matched-vol paired t vs the incumbent ≥ 1.65 over the test years.
- **Expectation:** AUC 0.50-0.53, sizing at the control median. Most likely FAIL; TabPFN ≈ HistGB.
