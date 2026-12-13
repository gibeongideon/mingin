# PREREG: the live gold ML scalper on 24 non-gold instruments (§3fq)
Written 2026-12-13T18:50:06Z, BEFORE any result. Script: scripts/v5_scalp_panel.py

## Why
The user asked to find other assets for our best findings, "not just XAUUSD". Trend, ORB, PDH and ZigZag were
already panel-tested (§3fi, §3fd-E, §3fe, §3dt). The ML scalper was tested only on gold and BTC (§3fc), so it is the gap.

## Data
OANDA M5 (data/oanda_hf/5), 2003..2026-11, 24 instruments: XAGUSD XAUEUR BCOUSD WTICOUSD NAS100USD SPX500USD US30USD
US2000USD DE30EUR UK100GBP JP225USD AU200AUD BTCUSD EURUSD GBPUSD USDJPY AUDUSD NZDUSD USDCAD USDCHF EURGBP EURJPY GBPJPY AUDJPY.
Gold M5 (XAUUSD) runs too, as a REFERENCE only (not in the family).
M5 is coarser than the live M1. This is a fair-but-pessimistic transfer: tight stops on 5-min bars resolve by bar order.

## Model and rule (frozen = live, no tuning)
- ml_features(bm=5) (10 features). HistGB(200, lr 0.05, depth 4). Target: TP 1A before SL 1A within 240 min.
- A = ATR(14) of completed 15-min buckets.
- Yearly expanding walk-forward from 2012, purged by the hold, trained on every 5th row.
- Entry when p crosses UP through 0.60. LONG ONLY. TP 2A / SL 4A, 240-min cap, enter at the next bar open, one trade at a time.

## Cost
Switch-s live spread in bp (switch_census.csv spread_bp, round trip) per instrument.
Mapping: XAG->XAGUSDs, XAUEUR->XAUEURs, BCO->BRENTs, WTICO->WTIs, NAS100->USTECs, SPX500->US500s, US30->US30s,
US2000->US2000s, DE30->DE40s, UK100->UK100s, JP225->JPN225s, AU200->AUS200s, BTC->BTCUSDs, FX->same name+s.
Gold reference at Goat $0.34. Financing is ignored (trades last ≤ 4h and are mostly intraday).

## Windows
- Selection = 2012-01-01..2025-11-13 walk-forward OOS.
- HOLDOUT = 2025-11-14..end, opened ONCE (logged in HOLDOUT_LOG).

## Pass bar (all must hold for an instrument)
1. Family: gross max-stat over the 24 instruments' daily P&L in selection (controls.family_p, K = daily cost).
   Instrument passes only if family p <= 0.05, or if it alone has net t >= the null95.
2. Selection net bp/trade > 0, with excess over random long entries (same instrument, same year) at t >= 2.
3. Both halves of selection (2012-18, 2019-25) net > 0.
4. Holdout net bp/trade > 0.
5. Survivors then go to /sleeve-test against BOOK+NAS (corr < (s/3)^2).
Expectation written down beforehand: most instruments fail; XAG and XAUEUR are the best chances.
