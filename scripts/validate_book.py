#!/usr/bin/env python3
"""Robustness validation of the live BOOK+NAS Sharpe (~1.9), one section per guideline:

  1. unseen data      pre-2016 (gold rebuilt from OANDA H1 2006+, never used to design the recipe),
                      the NAS holdout (2025-11-14+), causal (trailing) vol weights instead of full-sample
  2. trade counts     entries / rebalances / ORB trades behind the number
  3. max drawdown     at 10% annual vol, plus worst calendar year
  4. cost stress      1x / 2x / 3x spread+slippage (and gross)
  5. by year          Sharpe and return per calendar year
  6. Monte Carlo      stationary block bootstrap: Sharpe and maxDD distribution, P(SR < 1.5); 10% missed-trade MC
  7. parameters       XAU speed, BTC speed, concentration power, NAS OR length x stop: one sleeve at a time
  8. walk-forward     each year pick the best params on PRIOR data only, trade the next year
  9. conditions       gold up/down years, equity-vol terciles, named crisis windows

    .venv/bin/python scripts/validate_book.py          # writes data/v5_runs/validate_book/report.txt
"""
from __future__ import annotations

import sys
from glob import glob
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import v5_basket_challenge as B  # noqa: E402
from scripts import dts_engine as E  # noqa: E402
from scripts.dts_family_a import cell_rule, index_book  # noqa: E402
from scripts.dts_family_e import BP, NAS_CELL, sessions  # noqa: E402
from src.evaluation.controls import sharpe  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "validate_book"
NAS_HOLD = pd.Timestamp("2025-11-14")
GOAT_XAU_SPREAD = 0.35


# ------------------------------------------------------------------ legs (parameterised copy of B._load_asset)
def recipe(close, speed=1.0, p=1.5, D=1):
    sp = tuple((int(round(f * D * speed)), int(round(s * D * speed))) for f, s in ((16, 64), (32, 128), (64, 256)))
    bl = [int(round(d * D * speed)) for d in (10, 20, 40)]
    ew, bk = B.ewmac_fc(close, sp), B.breakout_fc(close, bl)
    return (0.5 * (B._conc(np.maximum(ew.clip(lower=0), bk.clip(lower=0)), p) * 0.8 + 0.15)
            + 0.5 * (B._conc(bk, p) * 0.8 + 0.15)).clip(0, 2)


def leg(df, ann, D, speed=1.0, p=1.5, k=1.0, slip=0.0, stats=False):
    fc = recipe(df["close"], speed, p, D)
    close = df["close"]
    ret = close.pct_change()
    vol = ret.ewm(halflife=42, min_periods=20).std() * np.sqrt(ann)
    pos = B._buffered_pos(fc, vol, df["spread_px"], close, ann).shift(1).fillna(0.0)
    cost = pos.diff().abs().fillna(0.0) * ((df["spread_px"] / 2 + slip) * k / close) if slip else \
        pos.diff().abs().fillna(0.0) * (df["spread_px"] * k / close)
    net = (pos * ret - cost).fillna(0.0).resample("D").sum()
    net = net[net.index.dayofweek < 5]
    if stats:
        held = pos > 1e-9
        return net, dict(entries=int((held & ~held.shift(1, fill_value=False)).sum()),
                         rebalances=int((pos.diff().abs() > 1e-9).sum()), pct_in=float(held.mean()))
    return net


def xau_broker():
    df = B.load_h4().copy()
    return df


def xau_oanda():
    fs = sorted(glob(str(ROOT / "data/oanda_hf/60/OANDA_XAUUSD_Gold_60_*.parquet")))
    h = pd.concat([pd.read_parquet(f) for f in fs])
    h.index = pd.to_datetime(h["time"], unit="s")
    h = h[~h.index.duplicated(keep="last")].sort_index()
    df = h.resample("4h", label="left", closed="left").agg({"close": "last"}).dropna()
    df["spread_px"] = GOAT_XAU_SPREAD
    return df


def btc_df():
    df = pd.read_csv(ROOT / "data/BTC_D1_long.csv", parse_dates=["time"], index_col="time").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    df["spread_px"] = df["spread"].clip(lower=df["spread"].median())
    return df


def xau_leg(df, **kw):
    return leg(df, B.ANN_H4, 6, slip=B.SLIP_USD, **kw)


def btc_leg(df, **kw):
    return leg(df, 252, 1, **kw)


_NAS = {}


def nas_leg(cell=NAS_CELL, k=1.0, stats=False):
    if "S" not in _NAS:
        _NAS["S"] = sessions("NAS100USD", "America/New_York", 570)
    dd, S = _NAS["S"]
    key = cell
    if key not in _NAS:
        g, c, tf = index_book(dd, S, E.run_fast(S, cell_rule(cell, cents=False)), BP["NAS100USD"])
        g.index, c.index = pd.DatetimeIndex(g.index).normalize(), pd.DatetimeIndex(c.index).normalize()
        _NAS[key] = (g.groupby(level=0).sum(), c.groupby(level=0).sum(), len(tf))
    g, c, n = _NAS[key]
    r = g - k * c
    return (r, n) if stats else r


# ------------------------------------------------------------------ combine
def eq(df, causal=False):
    if causal:   # trailing 1y vol, known the day before
        sd = df.rolling(252, min_periods=126).std().shift(1)
        z = (df / sd).where(sd > 0)
        return z.mean(axis=1).dropna()
    z = df / df.std()
    return z.mean(axis=1)


def combo(x, b, n, start="2016-01-01", end=None, causal=False, allow_missing=False):
    if allow_missing:   # pre-2014-09: no BTC yet, the book is gold alone on those days
        bx = eq(pd.concat([x, b], axis=1))
    elif causal:
        bx = eq(pd.concat([x, b], axis=1).loc[:end].fillna(0.0), True)
    else:
        bx = eq(pd.concat([x, b], axis=1).dropna())
    df = pd.concat([bx.rename("BOOK"), n.rename("NAS")], axis=1).loc[start:end].fillna(0.0)
    df = df[df.index.dayofweek < 5]
    return eq(df, causal).loc[start:end], df


def mdd(r, vol=0.10):
    r = r * (vol / (r.std() * np.sqrt(252)))
    eqc = (1 + r).cumprod()
    return float((eqc / eqc.cummax() - 1).min())


def boot(r, n=5000, blk=20, seed=7):
    rng = np.random.default_rng(seed)
    x = r.to_numpy()
    T = len(x)
    S, D = np.empty(n), np.empty(n)
    for i in range(n):
        idx = np.empty(T, int)
        j = 0
        while j < T:
            s = rng.integers(T)
            L = min(rng.geometric(1 / blk), T - j)
            idx[j:j + L] = (s + np.arange(L)) % T
            j += L
        y = pd.Series(x[idx])
        S[i], D[i] = sharpe(y), mdd(y)
    return S, D


# ------------------------------------------------------------------ main
def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    L = []
    P = L.append
    xb, bd, xo = xau_broker(), btc_df(), xau_oanda()
    x, xs = xau_leg(xb, stats=True)
    b, bs = btc_leg(bd, stats=True)
    n, nn = nas_leg(stats=True)
    for got, sym in ((x, "XAUCHAMP"), (b, "BTC")):      # the parameterised copy must equal the live builder
        ref = B._load_asset(sym)[1]
        dmax = (got - ref.reindex(got.index)).abs().max()
        assert dmax < 1e-12, f"{sym} leg differs from v5_basket_challenge._load_asset by {dmax}"
    r, df = combo(x, b, n)
    base = sharpe(r)
    P(f"BOOK+NAS VALIDATION   window {r.index[0]:%Y-%m-%d} -> {r.index[-1]:%Y-%m-%d} ({len(r)} weekdays)")
    P(f"  baseline Sharpe {base:+.2f}  (BOOK {sharpe(df.BOOK):+.2f}, NAS {sharpe(df.NAS):+.2f}, corr {df.corr().iloc[0, 1]:+.3f})")

    # 1. unseen data
    P("\n1. UNSEEN / OUT-OF-SAMPLE DATA")
    xo_leg = xau_leg(xo)
    ov = pd.concat([x, xo_leg], axis=1).dropna().loc["2016":]
    P(f"  check: OANDA-rebuilt gold leg vs broker gold leg 2016+: corr {ov.corr().iloc[0, 1]:.3f}, "
      f"SR {sharpe(ov.iloc[:, 1]):+.2f} vs {sharpe(ov.iloc[:, 0]):+.2f}")
    xo_pre = xo_leg.loc[:"2015-12-31"]
    P(f"  gold leg ALONE 2006-2015 (never seen by the recipe): SR {sharpe(xo_pre.loc['2006-06':]):+.2f}; "
      f"gold buy-and-hold same years SR {sharpe(xo['close'].resample('D').last().dropna().pct_change().loc['2006-06':'2015']):+.2f}")
    b_pre = b.loc[:"2015-12-31"]
    r_pre, d_pre = combo(xo_leg.loc[:"2015-12-31"], b_pre, n, start="2006-06-01", end="2015-12-31",
                         allow_missing=True)
    P(f"  BOOK+NAS 2006-06..2015 (gold OANDA@$0.35 + NAS; BTC only from 2014-09): SR {sharpe(r_pre):+.2f}, "
      f"maxDD {100 * mdd(r_pre):.1f}%")
    rc, _ = combo(x, b, n, causal=True)
    P(f"  causal weights (trailing-1y vol, no full-sample scaling) 2016+: SR {sharpe(rc.loc['2017':]):+.2f} "
      f"vs full-sample {sharpe(r.loc['2017':]):+.2f} (2017+)")
    h = r.loc[NAS_HOLD:]
    P(f"  NAS holdout window {NAS_HOLD:%Y-%m-%d}+ (NAS cell frozen before it): BOOK+NAS SR {sharpe(h):+.2f} "
      f"(n {len(h)} days; SE of a 1y Sharpe ~1.0)")
    r_full, _ = combo(pd.concat([xo_leg.loc[:"2015-12-31"], x.loc["2016":]]), b, n, start="2006-06-01",
                      allow_missing=True)
    P(f"  FULL 2006-06..now (OANDA gold pre-2016, broker after): SR {sharpe(r_full):+.2f}, maxDD {100 * mdd(r_full):.1f}%")

    # 2. trades
    P("\n2. TRADES BEHIND THE NUMBER (2016+)")
    P(f"  XAU champion: {xs['entries']} entries from flat, {xs['rebalances']} H4 resizes, in market {100 * xs['pct_in']:.0f}% of bars")
    P(f"  BTC trend:    {bs['entries']} entries from flat, {bs['rebalances']} daily resizes, in market {100 * bs['pct_in']:.0f}% of days")
    n16 = int((n.loc['2016':] != 0).sum())
    P(f"  NAS100 ORB:   {n16} trades 2016+ ({nn} since 2003)")
    P(f"  independent return days: {len(r)}; t-stat of the mean {base * np.sqrt(len(r) / 252):+.2f}")

    # 3. drawdown
    P("\n3. MAX DRAWDOWN (scaled to 10% annual vol)")
    yr = r.groupby(r.index.year).apply(lambda s: (1 + s * (0.10 / (r.std() * np.sqrt(252)))).prod() - 1)
    P(f"  BOOK+NAS maxDD {100 * mdd(r):.1f}%   BOOK alone {100 * mdd(df.BOOK):.1f}%   NAS alone {100 * mdd(df.NAS):.1f}%")
    P(f"  worst calendar year {100 * yr.min():+.1f}% ({yr.idxmin()}), best {100 * yr.max():+.1f}% ({yr.idxmax()})")

    # 4. costs
    P("\n4. COST STRESS (spread + slippage multiplier)")
    for k in (0.0, 1.0, 2.0, 3.0):
        rk, _ = combo(xau_leg(xb, k=k), btc_leg(bd, k=k), nas_leg(k=k))
        P(f"  {k:.0f}x cost: SR {sharpe(rk):+.2f}  maxDD {100 * mdd(rk):.1f}%" + ("   <- gross" if k == 0 else ""))

    # 5. years
    P("\n5. BY CALENDAR YEAR (10% vol)")
    for y, s in r.groupby(r.index.year):
        P(f"  {y}: SR {sharpe(s):+.2f}  return {100 * yr[y]:+.1f}%  ({len(s)} days)")
    P(f"  positive years {int((yr > 0).sum())}/{len(yr)};  years with SR > 1.5: {int(sum(sharpe(s) > 1.5 for _, s in r.groupby(r.index.year)))}")

    # 6. Monte Carlo
    P("\n6. MONTE CARLO (stationary block bootstrap, mean block 20d, 5000 paths)")
    S, D = boot(r)
    P(f"  Sharpe 5/50/95%: {np.percentile(S, 5):+.2f} / {np.percentile(S, 50):+.2f} / {np.percentile(S, 95):+.2f};  "
      f"P(SR < 1.5) {100 * (S < 1.5).mean():.1f}%,  P(SR < 1.0) {100 * (S < 1.0).mean():.1f}%")
    P(f"  maxDD median {100 * np.median(D):.1f}%, 95th pct worst {100 * np.percentile(D, 5):.1f}%")
    rng = np.random.default_rng(3)
    miss = []
    for _ in range(500):
        m = pd.Series(rng.random(len(n)) > 0.10, index=n.index)
        rm, _ = combo(x, b, n.where(m, 0.0))
        miss.append(sharpe(rm))
    P(f"  10% of NAS trades randomly missed (500 paths): SR 5/50/95% {np.percentile(miss, 5):+.2f} / "
      f"{np.median(miss):+.2f} / {np.percentile(miss, 95):+.2f}")

    # 7. parameters
    P("\n7. PARAMETER SENSITIVITY (one sleeve varied, others at live settings)")
    row = []
    for sp in (0.5, 0.67, 0.83, 1.0, 1.2, 1.5, 2.0):
        row.append(f"{sp:g}:{sharpe(combo(xau_leg(xb, speed=sp), b, n)[0]):+.2f}")
    P("  XAU speed x  " + "  ".join(row))
    row = []
    for sp in (0.5, 0.67, 0.83, 1.0, 1.2, 1.5, 2.0):
        row.append(f"{sp:g}:{sharpe(combo(x, btc_leg(bd, speed=sp), n)[0]):+.2f}")
    P("  BTC speed x  " + "  ".join(row))
    row = []
    for pw in (1.0, 1.25, 1.5, 2.0, 3.0):
        row.append(f"{pw:g}:{sharpe(combo(xau_leg(xb, p=pw), btc_leg(bd, p=pw), n)[0]):+.2f}")
    P("  conc power   " + "  ".join(row))
    grid = {}
    for orm in (30, 45, 60, 90):
        for st in (0.5, 1.0, 1.5, 2.0):
            cell = (orm, ("atr", st), np.inf, 0.0)
            grid[cell] = sharpe(combo(x, b, nas_leg(cell))[0])
    P("  NAS OR x stop(ATR):   " + "  ".join(f"{s:g}" for s in (0.5, 1.0, 1.5, 2.0)))
    for orm in (30, 45, 60, 90):
        P(f"    OR{orm:<3}             " + "  ".join(f"{grid[(orm, ('atr', s), np.inf, 0.0)]:+.2f}" for s in (0.5, 1.0, 1.5, 2.0)))
    allv = np.array(list(grid.values()))
    P(f"  NAS grid: min {allv.min():+.2f}  median {np.median(allv):+.2f}  max {allv.max():+.2f};  live cell rank "
      f"{int((allv > grid[NAS_CELL]).sum()) + 1}/{len(allv)}")

    # 8. walk-forward
    P("\n8. WALK-FORWARD (each year: choose XAU speed, BTC speed and NAS cell by Sharpe on ALL PRIOR years, trade that year)")
    xs_grid = {sp: xau_leg(xb, speed=sp) for sp in (0.67, 1.0, 1.5)}
    bs_grid = {sp: btc_leg(bd, speed=sp) for sp in (0.67, 1.0, 1.5)}
    ns_grid = {c: nas_leg(c) for c in grid}
    sx, sb, sn, picks = [], [], [], []
    for y in range(2018, r.index[-1].year + 1):
        tr_end, yy = f"{y - 1}-12-31", str(y)
        fx = max(xs_grid, key=lambda s: sharpe(xs_grid[s].loc["2016":tr_end]))
        fb = max(bs_grid, key=lambda s: sharpe(bs_grid[s].loc["2016":tr_end]))
        fn = max(ns_grid, key=lambda c: sharpe(ns_grid[c].loc[:tr_end]))
        sx.append(xs_grid[fx].loc[yy]); sb.append(bs_grid[fb].loc[yy]); sn.append(ns_grid[fn].loc[yy])
        picks.append(f"{y}: xau {fx:g} btc {fb:g} nas OR{fn[0]}/{fn[1][1]:g}")
    wfr, _ = combo(pd.concat(sx), pd.concat(sb), pd.concat(sn), start="2018-01-01")
    fix, _ = combo(x.loc["2018":], b.loc["2018":], n.loc["2018":], start="2018-01-01")
    wfc, _ = combo(pd.concat(sx), pd.concat(sb), pd.concat(sn), start="2018-01-01", causal=True)
    P(f"  walk-forward 2018+ SR {sharpe(wfr):+.2f}  vs fixed live params same years {sharpe(fix):+.2f}  "
      f"(both legs stitched then combined once; causal weights: WF {sharpe(wfc.loc['2019':]):+.2f} 2019+)")
    P("  picks: " + "; ".join(picks))

    # 9. conditions
    P("\n9. MARKET CONDITIONS")
    gd = xb["close"].resample("YE").last().pct_change()
    up = [d.year for d, v in gd.items() if v > 0]
    P(f"  gold UP years: SR {sharpe(r[r.index.year.isin(up)]):+.2f}   gold DOWN years: "
      f"SR {sharpe(r[~r.index.year.isin(up)]):+.2f}  (down years: {[d.year for d, v in gd.items() if v <= 0 and d.year >= 2016]})")
    spy = pd.read_parquet(ROOT / "data/daily_free/SPY.parquet")["close"]
    rv = spy.pct_change().rolling(21).std().shift(1).reindex(r.index).ffill()
    q = pd.qcut(rv, 3, labels=["calm", "normal", "stressed"])
    P("  equity-vol tercile (SPY 21d vol, prior day): " + "  ".join(
        f"{lab} SR {sharpe(r[q == lab]):+.2f}" for lab in ["calm", "normal", "stressed"]))
    for nm, a, z in (("2008 GFC", "2008-01-01", "2009-03-31"), ("2013 gold crash", "2013-01-01", "2013-12-31"),
                     ("2020 COVID", "2020-02-15", "2020-04-30"), ("2022 rate hikes", "2022-01-01", "2022-12-31"),
                     ("2025-26", "2025-01-01", "2026-12-31")):
        s = r_full.loc[a:z]
        cum = (1 + s * (0.10 / (r_full.std() * np.sqrt(252)))).prod() - 1
        P(f"  {nm:<16} SR {sharpe(s):+.2f}  return {100 * cum:+.1f}%")
    txt = "\n".join(L)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
