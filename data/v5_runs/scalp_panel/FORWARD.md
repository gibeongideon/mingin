# Forward test: §3fq scalp basket (deployed 2026-12-13, user: "build the basket executor and deploy it on a raw Switch demo account")
- Account Switch RAW 40082929 (demo), bridge 18823, magic 360637, tags basket_<SYM>.
- Symbols: XAUEUR BRENT EURUSD USDCAD EURJPY GBPJPY. Models trained on OANDA M5 2005..2025-11-13 (pre-holdout), on the VPS.
- Rule = the backtest: M5 closed bars, p crosses 0.60, LONG, TP 2A / SL 4A, 240 min, 0.5% equity at SL, tick-value sizing.
- Per-symbol kill (executor default): entry slippage > 3bp mean over 40 fills, or −30R cumulative.
- Basket judgement: about 900 trades/yr expected; review at 300 closed trades. KEEP if net bp/trade > 0 and
  measured raw cost (spread + $7/lot commission) ≤ the census spread used in the backtest; KILL if the basket is < −15R at review.
- 2026-12-14: second arm on the monitoring account 40080430 (s symbols = the backtest's cost basis), magic 360638, --no-kill,
  `deploy/scalp-basket-switch.*`. Together with Book 360595 + NAS 360633 on that account, this is the §3fq Book+NAS+basket combination.

## 2026-12-18 change: rollover block + BRENT dropped (forward audit)
- **Live evidence:** the basket fires only between server 22:55 and 01:15. The 7 fills from server 23:55 to 01:00 cost a mean 10.2bp at fill (GBPJPY 15.6, BRENT 12–15, EURJPY 6.5–8.2). The 11 other fills cost 1.1bp.
- **Backtest check** (`v5_scalp_panel.run`, the six survivors, NY 16:50–18:10 = server 23:50–01:10):
  - 24% of trades fall in that window, where gross is +5.32bp (BRENT +14.1, i.e. the reopen) vs +2.42 outside.
  - The backtest charged a flat census spread there. At the live ~10bp the window nets −4.9bp per trade.
- **Basket Sharpe by variant:**

  | Variant | Sharpe all | Sharpe pre-holdout | Sharpe holdout |
  |---|---|---|---|
  | As backtested | 1.09 | 1.10 | 0.97 |
  | Window blocked | 0.71 | | 0.19 |
  | Window blocked, no BRENT | 0.85 | 0.89 | 0.14 |

  - BRENT outside the window: −3.50bp per trade.
  - XAUEUR carries the basket: +1.92bp, t 3.86 pre-holdout; +3.56bp on 135 holdout trades.
- **Applied on both arms (360637 / 360638):**
  - `--block-server 23:50-01:10` on the executor, so no NEW entries in that window (exits still run);
  - BRENT removed from both wrappers;
  - VPS backups `.bak-20261218`.
- **Expect:** about 70% of the old trade count, at 0.6–1.1bp net per trade. The 300-trade review stands, counted from 2026-12-18.
