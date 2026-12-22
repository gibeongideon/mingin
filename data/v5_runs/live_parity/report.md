# E1: live vs backtest, trade by trade (2026-12-22)

Question: does each live bot trade what its backtest says it would, on the broker's own bars?
This is a plumbing check, not an edge test. A few weeks of trades cannot confirm an edge
(see the forward-audit "need" column).

Data: bot logs and state copied from the VPS into `vps/` (git-ignored). Deals and bars were pulled
server-side from 18822 (book account) and 18821 (ZigZag account) into `vps/pull_*.json`. No live bot
was changed.

## 1. NAS100 ORB (360632, book account): `nas_orb_match.csv`
- 11/11 sessions agree on trade vs no-trade, trigger slot and opening-range high.
- 4 trades. R by date, backtest vs live:

  | Date | Backtest R | Live R |
  |---|---|---|
  | 12-11 | 0.514 | 1.368 |
  | 12-16 | 1.638 | 1.523 |
  | 12-17 | 4.182 | 4.967 |
  | 12-18 | 3.373 | 3.200 |
  | **Sum** | **9.71** | **11.06** |

- Where they differ:
  - The backtest exits at the 15:55:00 price (slot-76 close). Live exits at about 15:55:21, and USTEC moves in that bar (12-11: 75 pts ≈ 0.66R).
  - On 12-11 the live entry came one 5-minute run late, at a cheaper price.
  - All other entries were within 45 s.

## 2. Gold 16:00 reversal REV_B (360645, book account)
- 12-17 buy: backtest −15.82bp vs live −14.93bp.
- 12-18 buy: backtest +12.17bp vs live +10.72bp.
- Entry and exit prices are within $0.45.
- 12-16 predates the live start (log begins 12-17).

## 3. XAU+BTC book (360629): `book_lev_match.csv`
- **Targets.** We re-ran `target_leverage` as of each of the 115 logged runs: the gold H4 file cut at the last closed bar, and the BTC daily file cut at that run's date.
  - Gold leverage: corr 0.951, max |diff| 0.0044.
  - BTC leverage: corr 0.70, max |diff| 0.0098. This is expected: the live file held Yahoo's part-day BTC bar, and the replay uses the final daily bar.
- **The book reads the right gold feed.** It loads `data/XAUUSDs_H4_switch3.csv` through `XAU_H4_CSV` (fresh to 2026-12-22 12:00). It does not load the stale `XAUUSD_H4_long.csv`, which stopped on 2026-10-28.
- **Size.** The book holds about 6% of equity in gold and 3.5% in BTC. That small size is the signal, not a bug.
  - Gold's trend position is 0.08 (2024+ median 0.71). BTC's is 0.05.
  - The book is 9.1% below its peak. The vol × drawdown scalar is 1.59.
- **Lot path.** The replay trades at the same runs except for two differences:
  - Gold 0.02→0.01 happens at 12-04 08:53 in the replay but 16:53 live.
  - BTC starts at 0.08 in the replay vs 0.09 live, and live then trims it to 0.07 on 12-06.
- **Money.** Marked to market on broker bars from 12-03 08:53 to 12-22 11:50:

  | | Live lots | Backtest lots |
  |---|---|---|
  | Gold | −$141 | −$264 |
  | BTC | −$686 | −$624 |
  | **Total** | **−$827** | **−$888** |

  The $61 gap is 0.06% of the account.

## 4. ZigZag S (360636) and V (360628), raw account: `zigzag_match.csv`
- Method: each live position goes through the backtest exit engine (3 ATR trail on bar highs, TP 4.3R, hold 120) on broker H1 bars, starting from the same bar.
- **13 closed trades.** The backtest exits in the same hour in 12 of 13. Total R is live +0.646 vs backtest +0.671.
- Live fills land 5–25 min into the bar (the hourly run), so each entry is ±$15 from the bar open. The mean is +$0.34, which equals the modelled spread.
- The one exit-hour miss: V 12-10 19:09 exits live at 02:20 vs backtest at 01:00 (−0.874R vs −0.841R).
- S and V take the same trades from 12-14 on. V's trades from 12-04 to 12-11 predate S's live start.

## 5. "No gold bars on 12-19": not a fault
2026-12-19 was a SATURDAY.
- Gold and the index were closed, and only BTC printed.
- The Mon–Fri timers rightly did not run.
- Monday 12-21 ran in full: NAS 108 runs, REV 82 runs, book 6 runs.

## Verdict
All four live sleeves trade what their backtests say, within the noise of entry timing.
- The NAS ORB and ZigZag gaps come from run cadence: 5-minute and hourly runs vs the backtest's bar-open/close fills. They cut both ways.
- No bias was found in this window. No action needed.
