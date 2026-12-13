# Forward test: §3fq scalp basket (deployed 2026-12-13, user: "build the basket executor and deploy it on a raw Switch demo account")
- Account Switch RAW 40082929 (demo), bridge 18823, magic 360637, tags basket_<SYM>.
- Symbols: XAUEUR BRENT EURUSD USDCAD EURJPY GBPJPY. Models trained on OANDA M5 2005..2025-11-13 (pre-holdout), on the VPS.
- Rule = the backtest: M5 closed bars, p crosses 0.60, LONG, TP 2A / SL 4A, 240 min, 0.5% equity at SL, tick-value sizing.
- Per-symbol kill (executor default): entry slippage > 3bp mean over 40 fills, or −30R cumulative.
- Basket judgement: about 900 trades/yr expected; review at 300 closed trades. KEEP if net bp/trade > 0 and
  measured raw cost (spread + $7/lot commission) ≤ the census spread used in the backtest; KILL if the basket is < −15R at review.
