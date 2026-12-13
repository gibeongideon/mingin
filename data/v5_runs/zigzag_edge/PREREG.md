# §3fp Can the ZigZag beat RANDOM TIMING with its validated overlays stacked? — PREREG (2026-12-13, before results)
User: "make zigzag have edge". Edge = beats the same rules fired at random times (circular shift of the fire series,
overlays recomputed at the shifted times), not "beats zero".
Sources: CME GC 2012-26 and Switch XAUUSDs 2018-26 (cached walk-forward probs; Switch extended to 2026-12-11).
Exits = live variant B (3 ATR trail, TP 4.3R, max 120h). Spread: CME $0.25 file default, Switch $0.34 (Goat).
Variants (all previously validated one at a time; never stacked vs a timing null):
  V0 base | V1 +circuit breaker k=1.0 (veto) | V2 V1 + downside-vol taper (x0.5 when dn-vol(500) >= median(2000))
  V3 V2 + LIN prob sizing (0.5 at p .60 -> 1.5 at p >= .80)
Null: 300 circular shifts within the test window; p = share of shifted Sharpes >= observed.
Pass ("edge"): V3 p <= 0.05 in BOTH sources. Report all four in both, plus Sharpe vs hold gold.
