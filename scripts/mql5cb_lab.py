#!/usr/bin/env python3
"""MQL5 CodeBase round (data/v5_runs/mql5cb/PREREG.md): three recipes re-implemented from the page text.

  T1  EMA 20/50 cross + EMA200 filter, XAUUSD M30, server 07-19 entries, 1% SL, flat 20:00 server (code 78968)
  T2  London breakout of the 00-07 UTC Asian range, stop mid/opposite, TP 1.5 x range (code 78058)
  T3  prior-week high/low stop entries, stop at the prior-week midpoint, flat Friday 16:00 NY (code 79348 levels)

OANDA M5 mid, NY clock via zoneinfo, broker server = NY+7.
    python scripts/mql5cb_lab.py [T1 T2 T3]   -> data/v5_runs/mql5cb/report.txt (+ trades_T*.csv)
"""
from __future__ import annotations

import sys
import warnings
warnings.filterwarnings('ignore')
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.evaluation.controls import reality_check  # noqa: E402

PANEL = ROOT / "data" / "oanda_hf" / "5"
OUT = ROOT / "data" / "v5_runs" / "mql5cb"
COST = {"XAUUSD": 0.9, "EURUSD": 0.6, "GBPUSD": 0.6, "USDJPY": 0.6, "SPX500USD": 0.55, "NAS100USD": 0.3,
        "BTCUSD": 2.8, "WTICOUSD": 2.4}
RAW = {"XAUUSD": 0.55, "EURUSD": 0.6, "GBPUSD": 0.6}
L: list[str] = []
RNG = np.random.default_rng(20261216)


def out(s=""):
    print(s, flush=True); L.append(s)


def load(sym: str) -> pd.DataFrame:
    d = pd.read_parquet(PANEL / f"{sym}.parquet", columns=["time", "open", "high", "low", "close"])
    d = d[(d.high > 0) & (d.low > 0)].drop_duplicates("time").sort_values("time")
    utc = pd.to_datetime(d.time, unit="s", utc=True)
    d.index = utc
    d["ny"] = utc.dt.tz_convert("America/New_York").dt.tz_localize(None).values
    d["srv"] = d.ny + pd.Timedelta(hours=7)
    return d.drop(columns="time")


def tstat(x) -> float:
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    return float(x.mean() / x.std() * np.sqrt(len(x))) if len(x) > 5 and x.std() > 0 else np.nan


def pf(x) -> float:
    x = np.asarray(x); g, l_ = x[x > 0].sum(), -x[x < 0].sum()
    return float(g / l_) if l_ > 0 else np.nan


def walk(o, h, l, c, i0, i1, d, sl, tp=np.nan, stop_first=True):
    """direction d (+1/-1) from bar i0 (entry at o[i0]) to bar i1 (exit at o[i1]); returns exit price."""
    for i in range(i0, i1):
        if d > 0:
            if l[i] <= sl:
                return min(o[i], sl) if i > i0 else sl
            if not np.isnan(tp) and h[i] >= tp:
                return max(o[i], tp) if i > i0 else tp
        else:
            if h[i] >= sl:
                return max(o[i], sl) if i > i0 else sl
            if not np.isnan(tp) and l[i] <= tp:
                return min(o[i], tp) if i > i0 else tp
    return o[i1] if i1 < len(o) else c[i1 - 1]


# ------------------------------------------------------------------ T1
def t1_trades(d5: pd.DataFrame, fast=20, slow=50, trend=200, session=True) -> pd.DataFrame:
    m30 = d5[["open", "high", "low", "close"]].resample("30min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    c = m30.close
    f, s, e = (c.ewm(span=n, adjust=False).mean() for n in (fast, slow, trend))
    up = (f.shift(1) > s.shift(1)) & (f.shift(2) <= s.shift(2)) & (c.shift(1) > f.shift(1)) & (c.shift(1) > e.shift(1))
    dn = (f.shift(1) < s.shift(1)) & (f.shift(2) >= s.shift(2)) & (c.shift(1) < f.shift(1)) & (c.shift(1) < e.shift(1))
    sig = pd.Series(np.where(up, 1, np.where(dn, -1, 0)), index=m30.index)
    sig = sig[sig != 0].iloc[1:]                                   # need EMA warm-up; first is arbitrary
    sig = sig[sig.index >= sig.index[0] + pd.Timedelta(days=30)]
    T = d5.index.values
    o, h, l, cl = (d5[k].values for k in ("open", "high", "low", "close"))
    srv = d5.srv.values
    rows, busy_until = [], np.datetime64("1970-01-01")
    for t, dr in sig.items():
        i0 = np.searchsorted(T, t.to_datetime64(), "left")
        if i0 >= len(T):
            break
        sv = pd.Timestamp(srv[i0])
        if T[i0] < busy_until:
            continue
        if session and not (7 <= sv.hour < 19):
            continue
        ex_t = (sv.normalize() + pd.Timedelta(hours=20)).to_datetime64()
        i1 = np.searchsorted(srv, ex_t, "left")
        i1 = min(i1, np.searchsorted(srv, (sv.normalize() + pd.Timedelta(days=1)).to_datetime64(), "left"))
        if not session:
            i1 = np.searchsorted(srv, ex_t if sv.hour < 20 else ex_t + np.timedelta64(1, "D"), "left")
        if i1 <= i0:
            continue
        e = o[i0]
        res = {}
        for dd in (1, -1):
            x = walk(o, h, l, cl, i0, i1, dd, e * (1 - 0.01 * dd))
            res[dd] = dd * (x - e) / (0.01 * e)
        rows.append(dict(t=t, dir=int(dr), R=res[int(dr)], R_long=res[1], R_short=res[-1]))
        busy_until = T[min(i1, len(T) - 1)]
    return pd.DataFrame(rows).set_index("t")


def summ(tr: pd.DataFrame, cost_R: float, lab: str) -> str:
    r = tr.R - cost_R
    return (f"{lab:<22} n {len(r):>5} win {np.mean(r > 0):.3f} meanR {r.mean():+.4f} t {tstat(r):+.2f} PF {pf(r):.2f} "
            f"| long n {int((tr.dir > 0).sum())} meanR {(tr.R[tr.dir > 0] - cost_R).mean():+.4f} "
            f"| short n {int((tr.dir < 0).sum())} meanR {(tr.R[tr.dir < 0] - cost_R).mean():+.4f}")


def rand_dir_pct(tr: pd.DataFrame, n=2000) -> float:
    obs = tr.R.mean()
    A = np.vstack([tr.R_long.values, tr.R_short.values])
    sims = np.array([A[RNG.integers(0, 2, len(tr)), np.arange(len(tr))].mean() for _ in range(n)])
    return float((sims < obs).mean())


def T1():
    out("=" * 110 + "\nT1 EMA 20/50 cross + EMA200, XAUUSD M30, server 07-19, SL 1%, flat 20:00 server (code 78968)")
    d5 = load("XAUUSD")
    tr = t1_trades(d5)
    tr.to_csv(OUT / "trades_T1.csv")
    for c_lab, cbp in (("gross", 0.0), ("raw 0.55bp", 0.55), ("Goat 0.9bp", 0.9)):
        out(f"  cost {c_lab}")
        for lab, m in (("2007-2019 (OOS)", (tr.index >= "2007-01-01") & (tr.index < "2020-01-01")),
                       ("2020-01..2026-10 (author)", (tr.index >= "2020-01-01") & (tr.index < "2026-10-01")),
                       ("2026-10+", tr.index >= "2026-10-01")):
            out("    " + summ(tr[m], cbp / 100, lab))
    a = tr[(tr.index >= "2020-01-01") & (tr.index < "2026-10-01")]
    wins, loss = a.R[a.R > 0], a.R[a.R < 0]
    out(f"  replication vs author (500 tr, 52.8% win, PF 1.46, avg win/loss 1.30): n {len(a)}, win {np.mean(a.R > 0):.3f}, "
        f"PF {pf(a.R):.2f}, avg win/loss {wins.mean() / -loss.mean():.2f}")
    out("  CONTROLS (gross):")
    for lab, m in (("2007-2019", (tr.index >= "2007-01-01") & (tr.index < "2020-01-01")),
                   ("2020-2026", tr.index >= "2020-01-01")):
        x = tr[m]
        out(f"    {lab}: strategy meanR {x.R.mean():+.4f} | random-direction pctile {rand_dir_pct(x):.3f} | "
            f"LONG-only same bars meanR {x.R_long.mean():+.4f} (t {tstat(x.R_long):+.2f}) | SHORT-only {x.R_short.mean():+.4f}")
    out("  by year (gross meanR, n): " + "  ".join(f"{y}:{g.R.mean():+.3f}/{len(g)}" for y, g in tr.groupby(tr.index.year)))
    out("  NEIGHBOURHOOD (gross meanR / t, 2007-2019 | 2020-2026):")
    for fs in ((10, 30), (20, 50), (50, 100)):
        for tn in (100, 200):
            for ses in (True, False):
                x = t1_trades(d5, fs[0], fs[1], tn, ses)
                p, q = x[x.index < "2020-01-01"], x[x.index >= "2020-01-01"]
                out(f"    {fs[0]}/{fs[1]} trend {tn} session {'on ' if ses else 'off'}: {p.R.mean():+.4f}/{tstat(p.R):+.2f} n {len(p)} | "
                    f"{q.R.mean():+.4f}/{tstat(q.R):+.2f} n {len(q)}")


# ------------------------------------------------------------------ T2
def t2_trades(d5: pd.DataFrame, stop_mode="mid") -> pd.DataFrame:
    m15 = d5[["open", "high", "low", "close"]].resample("15min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    T = d5.index.values
    o, h, l, c = (d5[k].values for k in ("open", "high", "low", "close"))
    rows = []
    for day, g in m15.groupby(m15.index.normalize()):
        if day.dayofweek >= 5:
            continue
        hr = g.index.hour
        rg = g[hr < 7]
        if len(rg) < 20:
            continue
        H, Lo = rg.high.max(), rg.low.min(); R = H - Lo
        if R <= 0:
            continue
        w = g[(hr >= 7) & (hr < 11)]
        up = w.close > H + 0.1 * R; dn = w.close < Lo - 0.1 * R
        hit = w[up | dn]
        if hit.empty:
            continue
        b = hit.index[0]; dr = 1 if up[b] else -1
        i0 = np.searchsorted(T, (b + pd.Timedelta(minutes=15)).to_datetime64(), "left")
        i1 = np.searchsorted(T, (day + pd.Timedelta(hours=20)).to_datetime64(), "left")
        if i0 >= i1:
            continue
        e = o[i0]
        sl_a = (H + Lo) / 2 if stop_mode == "mid" else (Lo if dr > 0 else H)
        risk = abs(e - sl_a)
        if risk <= 0:
            continue
        res = {}
        for dd in (dr, -dr):                                     # actual, and mirrored geometry (the fade)
            sl = e - dd * risk
            x = walk(o, h, l, c, i0, i1, dd, sl, e + dd * 1.5 * R)
            res[dd] = dd * (x - e) / risk
        if len(res) < 2:
            continue
        rows.append(dict(t=day, dir=dr, R=res[dr], R_fade=res[-dr], risk_bp=risk / e * 1e4))
    return pd.DataFrame(rows).set_index("t")


def T2():
    out("=" * 110 + "\nT2 London breakout of the 00-07 UTC Asian range, TP 1.5 x range (code 78058)")
    G = {}
    for sym in ("GBPUSD", "EURUSD", "XAUUSD"):
        d5 = load(sym)
        for sm in ("mid", "opposite"):
            tr = t2_trades(d5, sm)
            tr.to_csv(OUT / f"trades_T2_{sym}_{sm}.csv")
            cR = RAW[sym] / tr.risk_bp
            G[f"{sym}|{sm}"] = tr.R
            out(f"  {sym} stop={sm}: n {len(tr)} median risk {tr.risk_bp.median():.1f}bp, cost {RAW[sym]}bp = {cR.median():.3f}R")
            for lab, m in (("2007-15", (tr.index >= "2007-01-01") & (tr.index < "2016-01-01")),
                           ("2016-23", (tr.index >= "2016-01-01") & (tr.index < "2024-01-01")), ("2024+", tr.index >= "2024-01-01")):
                x, cc = tr[m], cR[m]
                sims = np.array([np.where(RNG.integers(0, 2, len(x)) == 1, x.R, x.R_fade).mean() for _ in range(2000)])
                out(f"    {lab}: n {len(x):>4} win {np.mean(x.R > 0):.3f} gross {x.R.mean():+.4f}R net {(x.R - cc).mean():+.4f}R "
                    f"t {tstat(x.R - cc):+.2f} | FADE net {(x.R_fade - cc).mean():+.4f}R | random-dir pctile {(sims < x.R.mean()).mean():.3f}")
    A = pd.DataFrame(G).fillna(0.0)
    t_obs, mx = reality_check(A.values, n=1000, blk=5, seed=7)
    out(f"  family (6 cells, gross, full sample): best t {t_obs.max():+.2f}, null 95% {np.quantile(mx, 0.95):.2f}, "
        f"p {(mx >= t_obs.max()).mean():.3f}")


# ------------------------------------------------------------------ T3
def week_blocks(d5: pd.DataFrame):
    srv = d5.srv
    wk = (srv.dt.normalize() - pd.to_timedelta(srv.dt.dayofweek, unit="D")).values
    d5 = d5.assign(wk=wk)
    return d5[srv.dt.dayofweek.values < 5]


def first_touch(hi_or_lo: np.ndarray, level: float, above: bool) -> int:
    if len(hi_or_lo) == 0:
        return -1
    m = hi_or_lo >= level if above else hi_or_lo <= level
    k = int(np.argmax(m))
    return k if m[k] else -1


def t3_week(o, h, l, c, srv_hr_ok, lvl, stop, d):
    """stop-entry at lvl in direction d, stop `stop`, exit at the last bar (Friday 16:00 NY). returns R or nan."""
    k = first_touch(h, lvl, True) if d > 0 else first_touch(l, lvl, False)
    if k < 0:
        return np.nan
    e = max(o[k], lvl) if d > 0 else min(o[k], lvl)
    risk = abs(e - stop)
    if risk <= 0:
        return np.nan
    if (d > 0 and l[k] <= stop) or (d < 0 and h[k] >= stop):
        return -1.0                                              # same-bar fill and stop: count the stop
    j = first_touch(l[k + 1:], stop, False) if d > 0 else first_touch(h[k + 1:], stop, True)
    if j < 0:
        x = c[-1]
    else:
        x = min(o[k + 1 + j], stop) if d > 0 else max(o[k + 1 + j], stop)
    return d * (x - e) / risk


def T3():
    out("=" * 110 + "\nT3 prior-week high/low stop entries, stop at prior-week mid, flat Fri 16:00 NY (code 79348 levels)")
    for sym, cbp in COST.items():
        d5 = week_blocks(load(sym))
        d5 = d5[d5.ny.dt.dayofweek.values * 24 * 60 + d5.ny.dt.hour.values * 60 + d5.ny.dt.minute.values
                < 4 * 1440 + 16 * 60]                            # stop at Friday 16:00 NY
        weeks = list(d5.groupby("wk"))
        res = {1: [], -1: []}; plc = {1: [], -1: []}; idx = []
        for (w0, g0), (w1, g1) in zip(weeks[:-1], weeks[1:]):
            if len(g0) < 600 or len(g1) < 300:
                continue
            PH, PL = g0.high.max(), g0.low.min(); M = (PH + PL) / 2
            o, h, l, c = (g1[k].values for k in ("open", "high", "low", "close"))
            wo = o[0]
            idx.append(w1)
            for d, lvl in ((1, PH), (-1, PL)):
                r = t3_week(o, h, l, c, None, lvl, M, d)
                rk = abs(lvl - M) / lvl * 1e4
                res[d].append(r - (cbp / rk if not np.isnan(r) else 0))
                # placebo: same distance from the week open and same risk, distance jittered U(0.5,1.5)
                dist, risk = abs(lvl - wo), abs(lvl - M)
                ps = []
                for u in RNG.uniform(0.5, 1.5, 100):
                    pl = wo + d * dist * u
                    pr = t3_week(o, h, l, c, None, pl, pl - d * risk, d)
                    ps.append(pr - cbp / (risk / pl * 1e4) if not np.isnan(pr) else np.nan)
                plc[d].append(ps)
        idx = pd.DatetimeIndex(idx)
        for d, nm in ((1, "LONG @PWH"), (-1, "SHORT @PWL")):
            r = pd.Series(res[d], index=idx)
            P = np.array(plc[d])                                        # weeks x 100
            pm = np.nanmean(P, axis=0)
            h1, h2 = r[r.index < "2017-01-01"], r[r.index >= "2017-01-01"]
            out(f"  {sym:<10} {nm:<11} fills {r.notna().sum():>4}/{len(r)} net meanR {r.mean():+.4f} t {tstat(r):+.2f} | "
                f"2007-16 {h1.mean():+.4f} 2017-26 {h2.mean():+.4f} | placebo pctile {(pm < r.mean()).mean():.2f} "
                f"(placebo mean {np.nanmean(pm):+.4f})")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["T1", "T2", "T3"]
    for w in which:
        {"T1": T1, "T2": T2, "T3": T3}[w]()
    (OUT / f"report_{'_'.join(which)}.txt").write_text("\n".join(L) + "\n")
