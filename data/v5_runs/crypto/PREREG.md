# §3fn Crypto-specific structure — PRE-REGISTRATION (2026-12-13, before results)
Data: Binance spot H1 BTCUSDT/ETHUSDT 2017-08..2026-10 (UTC). Discovery 2018-01-01..2023-12-31; holdout 2024-01-01.. opened ONCE.
Goat costs: BTC 5.3bp/side (spread $65 ≈10.6bp round trip), ETH 10bp/side (assumed 2x BTC), financing 15%/yr on held notional
(Goat BTC swap), charged per day held. Positions vol-targeted 10% (60d EWM daily vol), daily P&L.
Cells:
- C1 CME_GAP_FADE  BTC: if |BTC(Sun 23:00) / BTC(Fri 21:00) − 1| > 1%, trade TOWARD the Friday price from Sun 23:00 until filled or Mon 21:00.
- C2 US_SESSION    BTC long 14:00-21:00 UTC weekdays only (flat otherwise).
- C3 ETHBTC_TREND  long ETH / short BTC (equal notional) when ETH/BTC 20d MA > 100d MA, else the reverse; daily decision.
- C4 BTC_SHOCK_REV next day long after a daily return < −2σ(60d), short after > +2σ.
- C5 BTC_TOM       BTC long last day of month + first 3 days.
- C6 ETHBTC_REV    weekly: long ETH/short BTC if ETH/BTC fell over the past 7 days, else reverse.
Controls: family_p (gross null, net stat), mirror, halves, sleeve_lift vs BOOK+NAS 2018-2023 (BOOK already holds a BTC trend leg).
Pass = net t >= family null95 AND both halves net > 0 AND lift t > 0.
