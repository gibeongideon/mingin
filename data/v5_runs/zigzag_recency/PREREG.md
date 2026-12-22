# PREREG: recent-data learning for the ZigZag detector (2026-12-22, before any run)
User: "can we have models learn based on recent data rather than all data, like the last few days or hours has strong
effect on the next compared to last week, or combinations".

## Already answered (not re-litigated, extended only)
§3cu: training window is monotone, longer is better (2,500 bars prec 0.539 → 20,000 0.650 → expanding 0.671).
§3bw: recency weighting shrinks N_eff and destroys out-of-sample power. The live features already span only 5-50 bars
(+ atr_z over 100), i.e. the last hours to ~2 days. Never tested: weekly-horizon INPUTS, recency-weighting inside the
live window on this detector, a short+long model BLEND, windows shorter than 2,500.

## Harness
Gold-only walk-forward (as §3cu): HistGB, purge TOL+1, refit every 500 bars, the same scored bars for every arm (from
bar 20,000 + purge). Sources: CME GC H1 (2010-26) and Switch XAUUSDs H1 (2016-26). Then each arm's probabilities drive
the incumbent trading rule (P ≥ 0.60, 3 ATR trail, TP 4.3R, hold 120, breaker, taper+LIN; Goat $0.34 on Switch, $0.25 CME).

## Arms (8; W20K = the live window, the reference)
W20K · EXPAND · W1000 (~6 weeks) · W500 (~3 weeks) · RW2000 (20k window, sample weight half-life 2,000 bars ≈ 3 months)
· BLEND (mean of W20K and W1000 probabilities) · F_SHORT (20k, only ≤10-bar features: z10, pctl10, rsi7, mom, accel,
wicks, clpos, runs) · F_WEEK (20k, live features + z120, z240, pctl120, pctl240, 24- and 120-bar momentum in ATR,
distance to EMA 200 in ATR).

## Pass bar (vs W20K, both sources)
(1) AUC higher in both halves of the scored span; (2) incumbent-rule Sharpe matched-vol paired t ≥ 1.65.
Precision at 0.60 and the 48h forward return of fires vs base are reported (control #8: AUC is not the verdict).

## Expectation
W500/W1000/RW2000 lose (monotone window law). BLEND ≈ W20K or slightly worse. F_SHORT loses a little (the 20-50 bar
features carry the stretch signal). F_WEEK ± noise. Most likely 0 pass.

## Amendment 1 (before any run): refit cadence
To give the short windows their best chance (a "recent data" model must be refit often), W500 and W1000 refit every 100
bars (~4 days); the 20k-row arms refit every 500 bars as stated. This favours the user's hypothesis, not the incumbent.
