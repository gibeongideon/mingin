#!/usr/bin/env python3
"""Random entries with a 1:4 R bracket on gold M1 (user 2026-12-22). Prereg data/v5_runs/random_1to4_m1/PREREG.md.

    .venv/bin/python scripts/random_1to4_m1.py
"""
from __future__ import annotations

from pathlib import Path

import numba
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "v5_runs" / "random_1to4_m1"
KS, RR, N, MAXB, COST_BP, SEED = (1, 2, 3, 5, 10), 4.0, 20000, 7200, 0.85, 7


@numba.njit(cache=True)
def resolve(o, h, l, c, ent, dirn, stop, rr, maxb):
    n = len(ent)
    R = np.empty(n)
    amb = np.zeros(n, np.bool_)
    bars = np.empty(n, np.int64)
    for k in range(n):
        s = ent[k]
        e = o[s]
        d = dirn[k]
        sl = e - d * stop[k]
        tp = e + d * rr * stop[k]
        R[k] = np.nan
        end = min(s + maxb, len(o) - 1)
        for j in range(s, end + 1):
            hit_sl = (l[j] <= sl) if d > 0 else (h[j] >= sl)
            hit_tp = (h[j] >= tp) if d > 0 else (l[j] <= tp)
            if hit_sl:
                px = min(sl, o[j]) if d > 0 else max(sl, o[j])   # gap through the stop -> filled at the open
                R[k] = d * (px - e) / stop[k]
                amb[k] = hit_tp
                bars[k] = j - s
                break
            if hit_tp:
                R[k] = rr
                bars[k] = j - s
                break
        if np.isnan(R[k]):
            R[k] = d * (c[end] - e) / stop[k]
            bars[k] = end - s
    return R, amb, bars


def main() -> int:
    d = pd.read_parquet(ROOT / "data" / "oanda_hf" / "XAUUSD_M1.parquet")
    d = d[d.time >= int(pd.Timestamp("2015-01-01").timestamp())].reset_index(drop=True)
    t = pd.to_datetime(d.time, unit="s", utc=True).dt.tz_convert("America/New_York")
    o, h, l, c = (d[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    tr = np.maximum(h - l, np.maximum(abs(h - np.roll(c, 1)), abs(l - np.roll(c, 1))))
    atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().to_numpy()
    mins = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    ok = (t.dt.dayofweek < 5).to_numpy() & ~((mins >= 990) & (mins < 1110)) & (np.arange(len(d)) > 100) \
        & (np.arange(len(d)) < len(d) - MAXB - 2) & (atr > 0)
    gap_ok = np.r_[np.diff(d.time.to_numpy()) <= 120, False]       # next bar exists within 2 min (no weekend/gap entry)
    cand = np.flatnonzero(ok & gap_ok)
    rng = np.random.default_rng(SEED)
    year = t.dt.year.to_numpy()
    L = [f"RANDOM ENTRIES, 1:{RR:.0f} R bracket, OANDA gold M1 {t.iloc[0]:%Y-%m-%d} -> {t.iloc[-1]:%Y-%m-%d}, "
         f"{N:,} entries per cell, cost {COST_BP}bp (Goat $0.34), both-touched-in-one-bar = loss", "",
         f"{'stop':>9} {'$stop med':>9} {'hit':>6} {'net BE hit':>10} {'gross R':>8} {'t':>6} {'cost R':>7} {'net R':>7} "
         f"{'t':>6} {'long net':>8} {'short net':>9} {'2015-20':>8} {'2021-26':>8} {'ambig':>6} {'med min':>7}"]
    rows = []
    for k in KS:
        i = np.sort(rng.choice(cand, N, replace=False))
        dirn = np.where(rng.random(N) < 0.5, 1.0, -1.0)
        stop = k * atr[i]
        R, amb, bars = resolve(o, h, l, c, i + 1, dirn, stop, RR, MAXB)
        cost = COST_BP * 1e-4 * o[i + 1] / stop
        net = R - cost
        tt = lambda x: x.mean() / x.std() * np.sqrt(len(x))  # noqa: E731
        early = year[i] <= 2020
        hit = (R >= RR - 1e-9).mean()
        rows.append(dict(k=k, hit=hit, gross=R.mean(), net=net.mean(), t_net=tt(net), cost=cost.mean()))
        L.append(f"{k:>4} ATR  {np.median(stop):>9.2f} {hit:>6.1%} {(1 + cost.mean()) / (1 + RR):>10.1%} "
                 f"{R.mean():>+8.3f} {tt(R):>+6.2f} {cost.mean():>7.3f} {net.mean():>+7.3f} {tt(net):>+6.2f} "
                 f"{net[dirn > 0].mean():>+8.3f} {net[dirn < 0].mean():>+9.3f} {net[early].mean():>+8.3f} "
                 f"{net[~early].mean():>+8.3f} {amb.mean():>6.1%} {np.median(bars):>7.0f}")
    passed = [r["k"] for r in rows if r["net"] > 0 and r["t_net"] > 2]
    L += ["", "hit = share reaching +4R; net BE hit = the hit rate needed to break even after cost.",
          f"VERDICT: {len(passed)}/{len(KS)} cells pass" + (f" ({passed})" if passed else
          " - random entry earns ~0 gross and loses the spread")]
    txt = "\n".join(L)
    print(txt)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
