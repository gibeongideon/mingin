#!/usr/bin/env python3
"""Scalper re-backtest + improvement family (§3fj). PREREG: data/v5_runs/scalp_v2/PREREG.md.

Live model and exit unchanged (HistGB p, LONG ONLY, TP 2A / SL 4A, 240 min, one trade at a time). Cells:
entry threshold {0.55, 0.60=LIVE, 0.65, 0.70} x size {FLAT=LIVE, LIN}. Judged at Goat $0.34, also reported at
Switch-s $0.24 and Switch raw $0.19 (spread + commission). Walk-forward p is cached in data/v5_runs/scalp_v2/p.npy.

    .venv/bin/python scripts/v5_scalp_v2.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_scalp_detector import HOLD_MIN, atr15, first_touch_long, load, ml_features, run_detector, run_pool  # noqa: E402
from src.evaluation.controls import family_p  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "scalp_v2"
TA, TB = 2.0, 4.0
COSTS = {"Goat $0.34": 0.34, "Switch-s $0.24": 0.24, "raw $0.19": 0.19}
SEL, CONF = ("2012-01-01", "2022-12-31"), ("2023-01-01", "2026-12-31")


def walk_forward_p(d, a):
    f = OUT / "p.npy"
    if f.exists() and len(np.load(f)) == len(d):
        return np.load(f)
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: PLC0415
    X = ml_features(d, 1, a)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    y = first_touch_long(o, h, l, c, a, 1.0, 1.0, HOLD_MIN)
    ok = np.isfinite(X).all(axis=1) & (y >= 0)
    yrs = d.index.year.to_numpy()
    p = np.full(len(d), np.nan)
    for yr in range(2012, yrs.max() + 1):
        tr = ok & (yrs < yr)
        tr[np.searchsorted(d.index, pd.Timestamp(f"{yr}-01-01")) - HOLD_MIN - 1:] = False
        te = np.isfinite(X).all(axis=1) & (yrs == yr)
        idx = np.flatnonzero(tr)[::5]
        clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_depth=4, random_state=0).fit(X[idx], y[idx])
        p[te] = clf.predict_proba(X[te])[:, 1]
        print(f"  refit {yr}: {len(idx):,} rows", flush=True)
    np.save(f, p)
    return p


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    L = []
    say = lambda s="": (print(s, flush=True), L.append(s))  # noqa: E731
    d, _ = load("oanda_xau_m1")
    a = atr15(d)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    p = walk_forward_p(d, a)
    idx = d.index
    say(f"SCALPER v2  OANDA M1 {idx[0]:%Y-%m-%d}..{idx[-1]:%Y-%m-%d}; walk-forward p from 2012; LONG ONLY TP2A/SL4A/240m")

    # random long entries (drift baseline), per calendar year, gross
    rng = np.random.default_rng(7)
    valid = np.flatnonzero(np.isfinite(a[:-HOLD_MIN - 2]) & (a[:-HOLD_MIN - 2] > 0) & np.isfinite(p[:-HOLD_MIN - 2]))
    st = np.sort(rng.choice(valid, 60000, replace=False))
    rp, _ = run_pool(o, h, l, c, a, st, 1, TA, TB, HOLD_MIN, 0.0)
    ry = pd.Series(rp, index=idx[st].year).groupby(level=0).mean()

    cells, trades = {}, {}
    for thr in (0.55, 0.60, 0.65, 0.70):
        prev = np.roll(p, 1)
        fire = ((p > thr) & (prev <= thr) & np.isfinite(p) & np.isfinite(prev)).astype(np.int8)
        fire[~np.isfinite(a)] = 0
        ts, _, g, hit = run_detector(o, h, l, c, a, fire, TA, TB, HOLD_MIN, 0.0)     # gross bp
        e = o[ts + 1]
        w_lin = np.clip((p[ts] - 0.5) / 0.1, 0.5, 2.0)
        for sz, w in (("FLAT", np.ones(len(ts))), ("LIN", w_lin / w_lin.mean())):
            k = f"thr{thr:.2f}_{sz}"
            trades[k] = pd.DataFrame(dict(t=idx[ts], gross=g, w=w, entry=e, hit=hit, rnd=ry.reindex(idx[ts].year).to_numpy()))

    def ev(df, cost_usd, a0, a1):
        x = df[(df.t >= a0) & (df.t <= a1 + " 23:59")]
        net = (x.gross - cost_usd / x.entry * 1e4) * x.w
        exc = (x.gross - x.rnd) * x.w
        return x, net, exc

    for cname, cu in COSTS.items():
        say(f"\n  cost {cname}   (bp/trade net; excess = gross minus random longs same year)")
        say(f"  {'cell':<15} {'sel n':>6} {'sel bp':>7} {'sel t':>6} | {'conf n':>6} {'conf bp':>8} {'conf t':>6} "
            f"{'exc bp':>7} {'exc t':>6} {'hit%':>5} | {'2026 bp':>8} {'n':>4}")
        for k, df in trades.items():
            xs, ns, _ = ev(df, cu, *SEL)
            xc, nc, ec = ev(df, cu, *CONF)
            x6, n6, _ = ev(df, cu, "2026-01-01", "2026-12-31")
            tt = lambda s: s.mean() / s.std() * np.sqrt(len(s)) if len(s) > 1 and s.std() > 0 else np.nan  # noqa: E731
            say(f"  {k:<15} {len(ns):>6} {ns.mean():>+7.2f} {tt(ns):>+6.2f} | {len(nc):>6} {nc.mean():>+8.2f} {tt(nc):>+6.2f} "
                f"{ec.mean():>+7.2f} {tt(ec):>+6.2f} {100 * xc.hit.mean():>5.1f} | {n6.mean():>+8.2f} {len(n6):>4}")
            if cname.startswith("Goat"):
                cells[k] = (ns.mean(), nc.mean(), tt(ec))

    # family: daily excess over random longs, confirmation window, Goat cost
    dd = {}
    for k, df in trades.items():
        x = df[(df.t >= CONF[0])]
        dd[k] = ((x.gross - x.rnd) * x.w).groupby(x.t.dt.normalize()).sum()
    D = pd.DataFrame(dd).fillna(0.0)
    fam = family_p(D)
    say(f"\n  FAMILY (confirmation, daily excess over random longs): best {fam['best']} t {fam['t_net']:+.2f} p {fam['p']:.3f}")
    live = cells["thr0.60_FLAT"]
    say(f"  LIVE cell thr0.60_FLAT at Goat: selection {live[0]:+.2f}bp, confirmation {live[1]:+.2f}bp, excess t {live[2]:+.2f}")
    win = [k for k, v in cells.items() if k != "thr0.60_FLAT" and v[0] > live[0] and v[1] > live[1] and v[2] >= 2]
    say(f"  cells beating LIVE in BOTH windows with excess t>=2: {win or 'none -> keep the live bot unchanged'}")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
