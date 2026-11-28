# Gold scalp bot: forward test on the Switch demo (pre-registered 2026-11-28, before the first live pass)

**Rule (frozen).** The §3fc ML detector, LONG ONLY (declared deviation, see `data/v5_runs/scalp_detector/PREREG.md`).
- **Model.** HistGB trained on OANDA XAUUSD M1 2009-2025 (every 5th row), label = long TP 1A before SL 1A.
- **Signal.** Fire when p crosses above 0.60 on a closed Switch M1 bar.
- **Orders.** Market buy; server-side TP = fill + 2A, SL = fill − 4A (A = ATR14 of completed 15-min bars); close at 240 minutes; one trade at a time.
- **Account.** User: "run the scalper in Switch account". Switch demo 40080430, XAUUSDs, magic 360626, every minute at :20 s.
- **Size.** 1.0% of equity at the SL (a "slightly bigger lot"), capped at 2 lots and 5× equity notional.

**Benchmark (Goat costs).** Backtest long-only holdout 2019-26: +3.83bp/trade net of $0.34, hit about 43% vs random about 42.5%. Switch's spread (about $0.21) is cheaper than Goat's, so the live figure is ALSO reported re-priced at Goat's $0.34.

**Kill (in the code).** Mean entry slippage vs the signal bar's close > 3bp over 40 fills, or −30R cumulative → no new entries.

**Reviews:**
- **At 50 closed trades:** fidelity check. Fill slippage, hit rate within 10 points of the backtest's 43%, mean holding time.
- **At 150 closed trades:** keep running if the net bp/trade (at Goat cost) is > 0. Abandon if its t ≤ −1.5 at either review. (About 1 trade/day, so 150 trades ≈ 6-7 months.)

**Account hazards.** Switch also runs the XAU+BTC book (360595, guard: daily 10% / halt 20% on ACCOUNT equity), PDH 360614, ZigZag 360601/360613, and hand trades (magic 0). Scalp losses count toward the book's halt. At 1% per stop that needs a long losing streak, but it is shared risk.
