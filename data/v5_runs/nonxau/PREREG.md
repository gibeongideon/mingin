# §3fl PREREG — non-XAU sleeve hunt: mean reversion / relative value on Switch-tradable markets
Written 2026-12-10T11:10Z, before any result. Script: scripts/nonxau_hunt.py

## Why this family (idea-intake --new-angle)
Trend timing is 0/36 on CME vs hold (§3fi) and AGAINST-trend beat WITH-trend over 51 assets (§3bi).
Untested here: (a) mean reversion run as its own SIGNAL on clean synchronous CME data, (b) market-neutral
relative value inside groups that share a close (no non-synchronous artifact, memory fast-strategies-explored),
(c) economically linked pair spreads other than gold-silver (dead). The HFM reversal test (2026-07) used
broker D1 CFDs across mixed closes; this uses one 20:00 UTC snapshot of CME H1 close_adj for every market.

## Data
data/databento/ohlcv_1h/*.csv.gz, close_adj, sampled at the last H1 bar <= 20:00 UTC each weekday.
Discovery 2010-06-07..2024-12-31. HOLDOUT 2025-01-01+ opened once, only for cells passing discovery, logged.

## Cells (fixed, no tuning; 9)
Position decided at close t, earns ret t->t+1. Vol: 60d EWM std, target 10%/yr per leg, lagged.
- C1 IDX_RSI2: long-only ES,NQ,YM,RTY: RSI(2)<10 and close>SMA200 -> long; exit RSI(2)>70 or 5 days. Pooled equal-risk.
- C2 IDX_TSREV: ES,NQ,YM,RTY, position = -sign(5d return), pooled.
- C3 IDX_XSREV: market-neutral within ES,NQ,YM,RTY: weight = -(r5 - mean r5)/vol, gross 1.
- C4 FX_XSREV: same on 6A,6B,6C,6E,6J,6S.
- C5 FX_TSREV: -sign(5d) on the 6 FX, pooled.
- C6 MET_XSREV: same XS on SI,HG,PL,PA (gold excluded: it is in the book).
- C7 CLBZ_Z: spread log(CL)-b*log(BZ), b = rolling 120d OLS lagged; z on 20d; enter |z|>2 fade, exit |z|<0.5.
- C8 ESNQ_Z: same construction on ES vs NQ.
- C9 ALL_TSREV: -sign(5d) on every CME market except GC (generalisation check; partly non-executable, reported).

## Costs (per side, Switch census bp, floored): indices 1.5, FX 1.5, CL/BZ 4.5, SI 5, HG 6.5, PL 17, PA 28,
others 5. Swap/financing 3%/yr on gross notional charged (CFD).

## Controls / bars
- family_p: GROSS bootstrap max-stat, net statistic, over the 9 cells (discovery).
- Mirror per cell (sign flip) printed. Long-only C1 vs matched-vol HOLD (skill-vs-beta).
- Book bar: sleeve_lift vs BOOK+NAS 2016..2024, matched-vol paired t >= 1.65 AND both halves > 0.
- A cell PASSES discovery only if family p <= 0.10 for it as best OR its net t >= null95, AND book bar met.
- Holdout: report net SR and book lift t for passers; must be > 0 to forward-test.
