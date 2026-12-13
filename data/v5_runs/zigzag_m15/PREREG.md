# §3fo ZigZag scored every 15 min vs hourly — PRE-REGISTRATION (2026-12-13, before results)
Question (user): does scoring P(bottom) more often than once an hour catch bottoms earlier / avoid misses?
Data: OANDA XAUUSD M1 (one feed) -> M15 execution path; H1 bars at four phases (:00, :15, :30, :45).
Model: same features/labels/HistGB as live (`v5_zigzag_signal._frame`), gold-only, monthly walk-forward,
trained on the :00-phase H1 series only (= live model). Test 2015-01..2026-11.
Arm A (live): score only :00-phase closed H1 bars. Arm B: score all four phases (a rolling H1 bar every 15 min).
Same exits for both on the M15 path: entry next M15 open + Goat spread $0.34, SL/trail 3x H1 ATR, TP 4.3R,
max hold 120h, one position at a time, 0.25% risk, swap -6%/yr.
Report: trades/week, expectancy R, Sharpe, halves, paired t (B-A, matched vol), random-timing null for B,
and on episodes both arms enter (within 4h) how much earlier/cheaper B gets in.
Adopt B only if paired t >= 1.65 AND both halves favour B AND B beats its random-timing null at 95%.
