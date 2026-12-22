# PREREG — NAS-ORB behaviour elsewhere: the frozen live rule at each market's OWN cash open (2026-12-21)

User, 2026-12-21: "NAS (360633) is promising, it has never failed, we need to look for the same behaviour elsewhere
by doing extensive research". Written BEFORE any cell below was run.

## The live record that prompted this (context, not evidence)
- 360632 (40082928): 4 trades, +1.37 / +1.52 / +4.97 / +3.20R.
- 360633 (40080430): 4 trades, +1.37 / −0.99 (stop) / +4.98 / +2.30R (stale weekend close).
- 360646 / 360648: 1 trade each, +3.20 / +3.17R.
- Five distinct sessions in a rising Nasdaq week. The backtest hit rate is ~30%, the mean +0.21R gross and the R sd 2.28.
- Five sessions cannot separate this from luck: P(≥4 of 5 winners | p=0.3) ≈ 3%, but the selection is "we looked because it won".

## What is already closed (do not repeat)
- §3fd Family A: the 192-cell grid. NAS OR60_atr1_EOD_v0 is the best of 16 NAS cells.
- §3fd Family E: the frozen cell on 25 OANDA instruments at the NEW YORK 09:30 open, plus the London 08:00 open for DE30/UK100/XAU.
  - BTC net +1.25 (it is a book leg already, and §3fe gives it no slot).
  - US30 +0.37, DE30@NY +0.45 (but EV < drift), SPX −0.21 (cost).
- §3fe: 40 ORB/PDH sleeves (NY/London/Tokyo opens on gold, BTC, SPX, US30, DAX, UK100) → 0/40 earn a slot.
- §3dh/§3fd P1: US single stocks (CFD spread, real-share cost) → dead.
- **Never tested:** JP225 and AU200 at THEIR OWN open (only at the NY open), and FR40, EU50, HK33 at any open.

## Rule (frozen, no parameter is searched)
`dts_engine` cell `OR60_atr1_EOD_v0`, identical to the live executor:
- Opening range = the first 60 minutes after the local cash open.
- Entry: long on the first M5 close above the OR high, between open+60 and open+6h.
- Stop: entry − 1 × ATR14 of the session's M5 bars.
- No target. Flat at open+6h25 (slot 77). One trade per session.
- Cost: the Switch classic census spread in bp of price, charged as one round trip.

## Cells (family K = 8)
| # | instrument | session open (local) | data | Switch symbol, spread bp |
|---|---|---|---|---|
| 1 | Nikkei 225 | Tokyo 09:00 | OANDA JP225USD M5 | JPN225s 2.47 |
| 2 | ASX 200 | Sydney 10:00 | OANDA AU200AUD M5 | AUS200s 3.41 |
| 3 | Hang Seng | Hong Kong 09:30 | HistData HKXHKD M1→M5 | HKG33s 6.59 |
| 4 | CAC 40 | Paris 09:00 | HistData FRXEUR | F40s 3.04 |
| 5 | Euro Stoxx 50 | Paris 09:00 | HistData ETXEUR | STOXX50s 4.37 |
| 6 | CAC 40 | New York 09:30 | HistData FRXEUR | F40s 3.04 |
| 7 | Euro Stoxx 50 | New York 09:30 | HistData ETXEUR | STOXX50s 4.37 |
| 8 | Hang Seng | New York 09:30 | HistData HKXHKD | HKG33s 6.59 |

Spain 35 (ESP35s, 0.83bp, the cheapest untested index) has no free intraday history. It is out of scope and noted as a gap.

## Controls (run first; if one fails, the HistData cells are void)
- **C1 source check:** HistData NSXUSD at NY 09:30 must reproduce the OANDA NAS100 cell.
  - Net SR within ±0.35 of OANDA over the common span, and correlation of per-session R ≥ 0.7.
- **C2 second source:** HistData JPXJPY / AUXAUD own-open cells must have the same sign of net SR as OANDA cells 1 and 2. Reported, not a gate.
- **Session completeness:** if an instrument has fewer than 60% full 78-bar sessions (for example the Hang Seng lunch break), missing in-session 5-min bars are filled with zero-range bars at the last close. This is reported.

## Pass bar (discovery = sessions before 2025-11-14; holdout = 2025-11-14 onward, opened ONCE after the discovery verdict is written)
1. **Family:** signed max-stat over the 8 cells (gross block bootstrap, net statistic, `family_test`), p < 0.05.
2. **Cell:** net SR > 0, both halves > 0, 2× cost SR > 0, and **EV > drift** (beats a random long at the same slot held to the close, i.e. timing, not beta).
3. **Holdout:** net > 0.
4. **Portfolio** (only for cells passing 1–3): daily correlation to the NAS cell, then `scripts/sleeve_test.py` over BOOK+NAS. A slot needs matched-vol t ≥ 1.65.

## Expectation (written down so the result can surprise)
- Low prior. Thirty-odd ORB studies are closed. The NAS cell was the best of 16, and its last-year EV fell to +4.5bp/trade.
- Most markets show EV ≈ drift (the "breakout" only selects up days that a random long already earns).
- Asian and European opens are cheaper in correlation (different hours) but dearer in spread: 2.5–6.6bp vs NAS 0.64.
- The most likely outcome is 0/8.

## Amendment 1 (2026-12-21, before any cell ran)
- **First download discarded.** It stored timestamps with the wrong unit (pandas parsed to datetime64[us]; `astype(int64)//1e9` gave 1970 dates), and the de-dup on those broken stamps dropped most bars. The fetcher was fixed to be unit-safe and to cache raw zips, then re-downloaded. No cell had been run on the bad data.
- **HistData has no ETXEUR (Euro Stoxx 50) after 2019.** Cells 5 and 7 therefore run on 2010–2019 discovery only and have NO holdout. They stay in the family (K = 8 unchanged). A cell without a holdout cannot reach a full PASS (bar 3); at most it becomes a LEAD.

## Amendment 2 (2026-12-22 04:15 UTC, before any Switch HK number was computed): Hang Seng re-test on Switch raw HKG33
User: "re-test Hang Seng on the raw HKG33 history". Reason: the 26 h spread sample shows raw HKG33 at 2.52bp median
(classic 7.01bp), under HK33_HK's net-SR-0.5 requirement of 4.09bp. But HK33_HK ran on HistData, which is VOID (C1 failed).
- **This is a post-selected cell.** HK33_HK was chosen because it had the best gross SR of 7 in a family that FAILED
  (p 0.994 net). Nothing below can rescue the family; the best possible outcome is a LEAD.
- **Data:** Switch raw HKG33 M5, read-only server-side pull from 18823. The terminal's maxbars = 100,000 caps it at
  2025-06-24 → 2026-12-22. Server time = NY+7 → converted to Asia/Hong_Kong. Same `sessions()` construction and fill rule.
- **Step S1, source check (discovery span only, 2025-06-24 → 2025-11-13, the HistData overlap before the holdout):**
  per-session R correlation Switch vs HistData HK33_HK on shared trades ≥ 0.7 (the C1 bar), and trigger agreement
  (traded / not traded on the same day) ≥ 80%. Only correlation, agreement and counts are printed; the mean R, the SR and
  the P&L of the span are NOT printed (95 sessions cannot test the edge, and printing them would be a peek).
  - S1 PASS → HistData HK33_HK's discovery result (gross SR +1.45, EV +0.436R vs drift −0.074R) is REINSTATED as
    the discovery evidence for this cell.
  - S1 FAIL → HK33 is closed; HistData cannot be trusted and Switch has too little pre-holdout history.
- **Step S2, holdout (only after S1 passes AND the user says go; opened ONCE, logged):** the frozen cell on Switch HKG33
  2025-11-14 → latest, cost = the measured raw spread per bar (the bar `spread` column) + commission under BOTH cases:
  (a) 0.25bp of notional (the USTEC rate), (b) a flat $0.70/lot (≈2.45bp on HKG33). Pass = net > 0 under (b) AND EV > drift.
  Under (a) only → LEAD pending the real commission (one 0.1-lot test fill, user's decision).

## Amendment 3 (2026-12-22 ~04:40 UTC): HistData clock bug; the HistData cells are re-run, not re-designed
- While running Amendment 2's S1, HistData HKXHKD showed 09:30-10:10 and 13:00-13:55 HKT present on only ~37% of days,
  and lunch an hour late on the rest. Cause: `fetch_histdata.parse()` converted the stamps as FIXED EST (+5h), but
  HistData uses **New York wall-clock time WITH DST**. Check against OANDA NAS100 5-min returns: Jul 2023 corr 0.012 as
  converted vs 0.903 shifted 1h; Jan 2024 0.970 as converted. So in US summer every HistData bar was an hour off.
- **Consequence:** the C1 failure (per-session R corr 0.47) that VOIDED cells 3-8 was this bug, not a bad source.
  The §3gb HistData rows (HK33_HK, FR40_PARIS, EU50_PARIS, FR40_NY, EU50_NY, HK33_NY) are SUPERSEDED.
  The OANDA cells (JP225_TOKYO, AU200_SYDNEY) are unaffected.
- **Fix:** parse() now localizes to America/New_York (fall-back hour dropped) and converts to UTC. The parquets are
  rebuilt from the cached raw zips, the HistData session caches deleted, and `orb_own_open.py` (discovery only) re-run
  UNCHANGED: same 8 cells, same controls, same pass bar, same family K. I have seen the buggy results; the design is not
  changed in response to them. The holdout stays sealed.
- Amendment 2's S1 is re-run on the corrected data; its bars stand. If S1 is still underpowered (< 30 shared trades) it
  is reported as UNDECIDABLE, not PASS or FAIL.
