#!/usr/bin/env python3
"""Is the book TRADING SKILL or just being long gold and BTC? + why is the recent year weak?

A. Data coverage: the broker gold H4 file ends 2026-07-16 and BTC D1 ends 2026-10-21, so the published
   series had NO book leg after mid-July. Extend gold with OANDA H4 ($0.35 spread; corr 0.98 with the broker
   leg) and BTC with the Switch H1 feed, then recompute 2026 and the NAS-holdout year.
B. Benchmarks per leg and for the book, same window, same day filter:
     HOLD     buy-and-hold, 1x, no costs
     VT-HOLD  the SAME vol-targeted, buffered position engine with a CONSTANT forecast equal to the
              strategy's average forecast (same average exposure, same costs): isolates timing skill
     STRAT    the live recipe
   Matched-vol paired t (STRAT vs each), and HAC residual alpha of STRAT on HOLD.
   Book: XAU+BTC vs gold+BTC holds; BOOK+NAS vs holds+NAS; the book without NAS.
C. Recent-year attribution (2025-11-14+): each leg's Sharpe and its asset's move, NAS trade stats vs history.

    .venv/bin/python scripts/validate_book_benchmarks.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import v5_basket_challenge as B  # noqa: E402
import validate_book as V  # noqa: E402
from src.evaluation.controls import paired_t, residual_alpha_hac, sharpe  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "validate_book"
HOLD = pd.Timestamp("2025-11-14")


def run(df, ann, D, fc=None, slip=0.0, speed=1.0):
    """validate_book.leg with an optional forecast override. Returns (net daily, mean forecast)."""
    f = V.recipe(df["close"], speed, 1.5, D) if fc is None else fc
    close = df["close"]
    ret = close.pct_change()
    vol = ret.ewm(halflife=42, min_periods=20).std() * np.sqrt(ann)
    pos = B._buffered_pos(f, vol, df["spread_px"], close, ann).shift(1).fillna(0.0)
    cpx = (df["spread_px"] / 2 + slip) if slip else df["spread_px"]
    net = (pos * ret - pos.diff().abs().fillna(0.0) * (cpx / close)).fillna(0.0).resample("D").sum()
    return net[net.index.dayofweek < 5], f


def hold(df):
    r = df["close"].pct_change().fillna(0.0).resample("D").sum()
    return r[r.index.dayofweek < 5]


def gold_ext():
    b = V.xau_broker()[["close", "spread_px"]]
    o = V.xau_oanda()
    tail = o[o.index > b.index[-1]]
    return pd.concat([b, tail]), tail.index[0] if len(tail) else None


def btc_ext():
    d = V.btc_df()[["close", "spread_px"]]
    h = pd.read_csv(ROOT / "data/BTCUSDs_H1_switch.csv", parse_dates=["time"], index_col="time").sort_index()
    dd = h["close"].resample("D").last().dropna().to_frame()
    dd["spread_px"] = d["spread_px"].iloc[-250:].median()
    tail = dd[dd.index > d.index[-1]]
    return pd.concat([d, tail]), tail.index[0] if len(tail) else None


def leg_triplet(df, ann, D, slip):
    s, f = run(df, ann, D, slip=slip)
    const = pd.Series(float(f.loc["2016":].mean()), index=f.index)
    vt, _ = run(df, ann, D, fc=const, slip=slip)
    return s, vt, hold(df)


def eqr(*cols):
    df = pd.concat(cols, axis=1).dropna()
    return (df / df.std()).mean(axis=1)


def cmp(L, name, s, bench, lab):
    i = s.index.intersection(bench.index)
    t, n = paired_t(s.reindex(i), bench.reindex(i))
    L.append(f"    {name:<22} SR {sharpe(s.reindex(i)):+.2f}   {lab:<26} SR {sharpe(bench.reindex(i)):+.2f}   "
             f"matched-vol t {t:+.2f}")


def main() -> int:
    L = []
    P = L.append
    g, g_from = gold_ext()
    bt, b_from = btc_ext()
    P("A. DATA COVERAGE")
    P(f"  broker gold H4 ends {V.xau_broker().index[-1]:%Y-%m-%d}; extended with OANDA H4 from {g_from:%Y-%m-%d} "
      f"to {g.index[-1]:%Y-%m-%d}")
    P(f"  BTC D1 ends {V.btc_df().index[-1]:%Y-%m-%d}; extended with Switch H1 from {b_from:%Y-%m-%d} to {bt.index[-1]:%Y-%m-%d}")
    n = V.nas_leg()
    x_old, b_old = V.xau_leg(V.xau_broker()), V.btc_leg(V.btc_df())
    r_old, _ = V.combo(x_old, b_old, n)
    xs, xv, xh = leg_triplet(g, B.ANN_H4, 6, B.SLIP_USD)
    bs, bv, bh = leg_triplet(bt, 252, 1, 0.0)
    end = min(xs.index[-1], bs.index[-1], n.index[-1])
    xs, xv, xh, bs, bv, bh, n = (s.loc[:end] for s in (xs, xv, xh, bs, bv, bh, n))
    r_new, df_new = V.combo(xs, bs, n)
    for lab, r in (("published (book legs missing after mid-2026)", r_old), ("extended data", r_new)):
        P(f"  {lab:<46} 2016+ SR {sharpe(r):+.2f}   2026 SR {sharpe(r.loc['2026']):+.2f}   "
          f"holdout {HOLD:%Y-%m-%d}+ SR {sharpe(r.loc[HOLD:]):+.2f}")

    P("\nB. SKILL OR BETA?  (2016-01 .. %s, weekdays, costs in STRAT and VT-HOLD)" % f"{end:%Y-%m-%d}")
    P("  gold leg:")
    cmp(L, "STRAT", xs, xh, "buy-and-hold gold (1x)")
    cmp(L, "STRAT", xs, xv, "vol-targeted hold (same exp)")
    a = residual_alpha_hac(xs, xh.to_frame("gold"))
    P(f"    HAC regression on gold: alpha {100 * a['alpha_ann']:+.2f}%/yr  t {a['t_alpha']:+.2f}  beta {a['betas']['gold']:.2f}  R2 {a['r2']:.2f}")
    P("  BTC leg:")
    cmp(L, "STRAT", bs, bh, "buy-and-hold BTC (1x)")
    cmp(L, "STRAT", bs, bv, "vol-targeted hold (same exp)")
    a = residual_alpha_hac(bs, bh.to_frame("btc"))
    P(f"    HAC regression on BTC: alpha {100 * a['alpha_ann']:+.2f}%/yr  t {a['t_alpha']:+.2f}  beta {a['betas']['btc']:.2f}  R2 {a['r2']:.2f}")
    P("  book (gold+BTC, equal risk):")
    book, hold2, vt2 = eqr(xs, bs), eqr(xh, bh), eqr(xv, bv)
    cmp(L, "BOOK (no NAS)", book, hold2, "gold+BTC hold, equal risk")
    cmp(L, "BOOK (no NAS)", book, vt2, "gold+BTC vol-targeted hold")
    a = residual_alpha_hac(book, pd.concat([xh.rename("gold"), bh.rename("btc")], axis=1))
    P(f"    HAC regression on both holds: alpha t {a['t_alpha']:+.2f}  "
      f"betas {a['betas']}  R2 {a['r2']:.2f}")
    P("  with the NAS ORB sleeve:")
    full = V.combo(xs, bs, n)[0]
    hn = V.combo(xh, bh, n)[0]
    vn = V.combo(xv, bv, n)[0]
    cmp(L, "BOOK+NAS", full, hn, "holds+NAS")
    cmp(L, "BOOK+NAS", full, vn, "vol-targeted holds+NAS")
    P(f"    for reference: NAS alone SR {sharpe(n.loc['2016':]):+.2f}; BOOK without NAS SR {sharpe(book):+.2f}")
    P("  by period (gold leg vs gold hold, OANDA gold pre-2016):")
    o = V.xau_oanda()
    os_, ov_, oh_ = leg_triplet(o, B.ANN_H4, 6, B.SLIP_USD)
    for a0, a1 in (("2006-06", "2010-12"), ("2011-01", "2015-12"), ("2016-01", "2020-12"), ("2021-01", "2026-11")):
        s_, v_, h_ = os_.loc[a0:a1], ov_.loc[a0:a1], oh_.loc[a0:a1]
        t1, _ = paired_t(s_, h_)
        t2, _ = paired_t(s_, v_)
        P(f"    {a0}..{a1}: STRAT {sharpe(s_):+.2f}  hold {sharpe(h_):+.2f}  VT-hold {sharpe(v_):+.2f}   "
          f"t vs hold {t1:+.2f}  t vs VT {t2:+.2f}")

    P(f"\nC. RECENT-YEAR ATTRIBUTION ({HOLD:%Y-%m-%d} .. {end:%Y-%m-%d}, extended data)")
    w = slice(HOLD, end)
    for nm, s, h in (("gold leg", xs, xh), ("BTC leg", bs, bh)):
        P(f"  {nm:<9} SR {sharpe(s.loc[w]):+.2f}  (history 2016-2025: {sharpe(s.loc['2016':HOLD]):+.2f});  "
          f"asset move {100 * ((1 + h.loc[w]).prod() - 1):+.1f}%, hold SR {sharpe(h.loc[w]):+.2f}")
    nt = n.loc[w]
    nh = n.loc["2016":HOLD - pd.Timedelta(days=1)]
    P(f"  NAS ORB   SR {sharpe(nt):+.2f}  (history {sharpe(nh):+.2f}); trades {int((nt != 0).sum())} "
      f"(history {252 * (nh != 0).mean():.0f}/yr); mean/trade {1e4 * nt[nt != 0].mean():+.1f}bp vs "
      f"{1e4 * nh[nh != 0].mean():+.1f}bp; hit {100 * (nt[nt != 0] > 0).mean():.0f}% vs {100 * (nh[nh != 0] > 0).mean():.0f}%")
    se = 1 / np.sqrt(len(nt) / 252)
    P(f"  1-year Sharpe standard error ~{se:.2f}: a true 1.2 sleeve lands below 0.35 about "
      f"{100 * (0.5 * (1 + math.erf((0.35 - 1.24) / se / np.sqrt(2)))):.0f}% of years")
    P(f"  combined: BOOK+NAS {sharpe(r_new.loc[w]):+.2f}; correlation BOOK-NAS this year {df_new.loc[w].corr().iloc[0, 1]:+.2f} "
      f"(history {df_new.loc[:HOLD].corr().iloc[0, 1]:+.2f})")
    for y in (2023, 2024, 2025, 2026):
        yy = str(y)
        P(f"    {y}: gold leg {sharpe(xs.loc[yy]):+.2f}  BTC leg {sharpe(bs.loc[yy]):+.2f}  NAS {sharpe(n.loc[yy]):+.2f}  "
          f"BOOK+NAS {sharpe(r_new.loc[yy]):+.2f}")
    txt = "\n".join(L)
    print(txt)
    (OUT / "benchmarks.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
