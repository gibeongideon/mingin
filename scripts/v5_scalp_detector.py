#!/usr/bin/env python3
"""Momentary direction detector tournament -> scalp (pre-registered in data/v5_runs/scalp_detector/PREREG.md).

Every detector and every random entry is scored by the SAME engine: enter at the next bar's open, exit at the
first touch of TP = a*A or SL = b*A (A = ATR14 of completed 15-minute bars), pessimistic same-bar rule, else at
the close of minute 240; one position at a time per detector; Goat costs in bp (gold 0.93, BTC 10.6).
Accuracy is always printed next to the random-entry accuracy at the same geometry; only net EV decides.

    python scripts/v5_scalp_detector.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "v5_runs" / "scalp_detector"
NY = "America/New_York"
A_GRID, B_GRID, HOLD_MIN = (0.25, 0.5, 1.0, 2.0), (0.5, 1.0, 2.0, 4.0), 240
MARKETS = {
    "gold": dict(primary="oanda_xau_m1", second="binance_paxg_m1", cost_bp=0.93, split="2019-01-01"),
    "btc": dict(primary="binance_btc_m1", second="oanda_btc_m5", cost_bp=10.6, split="2022-01-01"),
}
RNG = np.random.default_rng(20261128)
N_NULL = 200


# ----------------------------------------------------------------------------------------------- data
def _et(idx) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(idx).tz_localize("UTC").tz_convert(NY).tz_localize(None)


def load(name: str) -> tuple[pd.DataFrame, int]:
    if name == "oanda_xau_m1":
        d = pd.read_parquet(ROOT / "data/oanda_hf/XAUUSD_M1.parquet")
        d.index = _et(pd.to_datetime(d.time, unit="s"))
        d, bm = d[["open", "high", "low", "close"]], 1
        d = d[d.index >= "2007-01-01"]
    elif name in ("binance_btc_m1", "binance_paxg_m1"):
        z = np.load(ROOT / f"data/binance_1m/{'BTCUSDT' if 'btc' in name else 'PAXGUSDT'}.npz")
        t = pd.to_datetime(z["t"], unit="ms" if z["t"].max() > 1e12 else "s")
        d, bm = pd.DataFrame(dict(open=z["o"], high=z["h"], low=z["l"], close=z["c"]), index=_et(t)), 1
    elif name == "oanda_btc_m5":
        d = pd.read_parquet(ROOT / "data/oanda_hf/5/BTCUSD.parquet")
        d.index = _et(pd.to_datetime(d.time, unit="s"))
        d, bm = d[["open", "high", "low", "close"]], 5
    else:
        raise ValueError(name)
    d = d.astype(float)
    return d[~d.index.duplicated(keep="last")].sort_index(), bm


def atr15(d: pd.DataFrame) -> np.ndarray:
    g = d.resample("15min", label="left", closed="left")
    b = pd.DataFrame(dict(h=g.high.max(), l=g.low.min(), c=g.close.last())).dropna()
    tr = pd.concat([b.h - b.l, (b.h - b.c.shift()).abs(), (b.l - b.c.shift()).abs()], axis=1).max(axis=1)
    a = tr.rolling(14).mean().shift(1)                       # completed buckets only
    return a.reindex(d.index, method="ffill").to_numpy()


# ------------------------------------------------------------------------------------------ detectors
def detectors(d: pd.DataFrame, bm: int, a: np.ndarray) -> dict[str, np.ndarray]:
    o, h, l, c = (d[k] for k in ("open", "high", "low", "close"))
    n5, n60, nday = max(1, 5 // bm), max(1, 60 // bm), max(10, 1440 // bm)
    out = {}
    r5 = c / c.shift(n5) - 1
    sd = r5.rolling(nday, min_periods=nday // 2).std().shift(1)
    burst = np.where(r5 > 2 * sd, 1, np.where(r5 < -2 * sd, -1, 0))
    burst = np.where((burst != 0) & (np.roll(burst, 1) != burst), burst, 0)          # on the crossing bar
    out["M1 burst follow"], out["M2 burst fade"] = burst, -burst
    hi, lo = h.rolling(n60).max().shift(1), l.rolling(n60).min().shift(1)
    up = (c > hi) & (c.shift(1) <= hi.shift(1))
    dn = (c < lo) & (c.shift(1) >= lo.shift(1))
    brk = np.where(up, 1, np.where(dn, -1, 0))
    out["B1 60m breakout follow"], out["B2 60m breakout fade"] = brk, -brk
    mins = d.index.hour * 60 + d.index.minute
    day = d.index.normalize()
    for tag, t0 in (("S1 NY open 09:30-45 follow", 9 * 60 + 30), ("S2 London open 03:00-15 follow", 3 * 60)):
        first = pd.Series(o.where(mins == t0).to_numpy(), index=day).groupby(level=0).transform("first").to_numpy()
        at = (mins == t0 + 15 - bm)
        s = np.where(at & np.isfinite(first), np.sign(c.to_numpy() - first), 0)
        out[tag] = s.astype(int)
    key = (d.index + pd.Timedelta(hours=7)).normalize()
    dh = h.groupby(key).max(); dl = l.groupby(key).min()
    pdh = pd.Series(dh.shift(1).reindex(key).to_numpy(), index=d.index)
    pdl = pd.Series(dl.shift(1).reindex(key).to_numpy(), index=d.index)
    above = (c > pdh).astype(int); below = (c < pdl).astype(int)
    first_up = above.groupby(key).cumsum().eq(1) & above.astype(bool)
    first_dn = below.groupby(key).cumsum().eq(1) & below.astype(bool)
    out["L1 prior-day high/low first cross (KNOWN)"] = np.where(first_up, 1, np.where(first_dn, -1, 0))
    dc = c.diff()
    up_ = dc.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn_ = (-dc.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + up_ / dn_.replace(0, np.nan))
    rs = np.where((rsi < 20) & (rsi.shift(1) >= 20), 1, np.where((rsi > 80) & (rsi.shift(1) <= 80), -1, 0))
    out["R1 RSI(14) extreme reversion"] = rs
    for k in out:
        v = np.asarray(out[k]).astype(np.int8)
        v[~np.isfinite(a)] = 0
        out[k] = v
    return out


def ml_features(d: pd.DataFrame, bm: int, a: np.ndarray) -> np.ndarray:
    """The ML detector's causal feature matrix (shared by the tournament and the transfer check)."""
    c, h, l = d.close, d.high, d.low
    sd1 = c.pct_change().rolling(max(10, 1440 // bm)).std().shift(1)
    F = pd.DataFrame(index=d.index)
    for m in (1, 5, 15, 60):
        k = max(1, m // bm)
        F[f"r{m}"] = (c / c.shift(k) - 1) / (sd1 * np.sqrt(k))
    n60 = max(1, 60 // bm)
    hi, lo = h.rolling(n60).max(), l.rolling(n60).min()
    F["pos60"] = (c - lo) / (hi - lo).replace(0, np.nan)
    key = (d.index + pd.Timedelta(hours=7)).normalize()
    pdh = pd.Series(h.groupby(key).max().shift(1).reindex(key).to_numpy(), index=d.index)
    pdl = pd.Series(l.groupby(key).min().shift(1).reindex(key).to_numpy(), index=d.index)
    F["d_pdh"], F["d_pdl"] = (c - pdh) / a, (c - pdl) / a
    mins = d.index.hour * 60 + d.index.minute
    F["tsin"], F["tcos"] = np.sin(2 * np.pi * mins / 1440), np.cos(2 * np.pi * mins / 1440)
    F["vratio"] = c.pct_change().rolling(max(2, 60 // bm)).std() / sd1
    return F.replace([np.inf, -np.inf], np.nan).to_numpy()


def ml_detector(d: pd.DataFrame, bm: int, a: np.ndarray, first_year: int) -> np.ndarray:
    """HistGB, yearly expanding refits; target = long TP(1A) before long SL(1A) within the hold."""
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: PLC0415
    X = ml_features(d, bm, a)
    y = first_touch_long(d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy(), a, 1.0, 1.0, HOLD_MIN // bm)
    ok = np.isfinite(X).all(axis=1) & (y >= 0)
    years = d.index.year.to_numpy()
    p = np.full(len(d), np.nan)
    for yr in range(first_year, years.max() + 1):
        tr = ok & (years < yr)
        tr[np.searchsorted(d.index, pd.Timestamp(f"{yr}-01-01")) - HOLD_MIN // bm - 1:] = False   # purge the hold
        te = np.isfinite(X).all(axis=1) & (years == yr)
        if tr.sum() < 20000 or te.sum() == 0:
            continue
        idx = np.flatnonzero(tr)[::5]
        clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_depth=4, random_state=0)
        clf.fit(X[idx], y[idx])
        p[te] = clf.predict_proba(X[te])[:, 1]
        print(f"      ML refit {yr}: train {len(idx):,} rows", flush=True)
    s = np.where(p > 0.60, 1, np.where(p < 0.40, -1, 0)).astype(np.int8)
    s = np.where((s != 0) & (np.roll(s, 1) != s), s, 0).astype(np.int8)
    s[~np.isfinite(a)] = 0
    return s


# --------------------------------------------------------------------------------------------- engine
@njit(cache=True)
def first_touch_long(o, h, l, c, a, ta, tb, H):
    n = len(o)
    y = np.full(n, -1, np.int8)
    for t in range(n - 1):
        A = a[t]
        if not np.isfinite(A) or A <= 0:
            continue
        e = o[t + 1]
        tp, sl = e + ta * A, e - tb * A
        for j in range(t + 1, min(n, t + 1 + H)):
            if l[j] <= sl:
                y[t] = 0
                break
            if h[j] >= tp:
                y[t] = 1
                break
    return y


@njit(cache=True)
def trade(o, h, l, c, t, side, A, ta, tb, H, cost_bp):
    """Enter at o[t+1]. Returns (pnl_bp net, hit, exit index)."""
    n = len(o)
    e = o[t + 1]
    tp = e + side * ta * A
    sl = e - side * tb * A
    last = min(n - 1, t + H)
    for j in range(t + 1, last + 1):
        if side > 0:
            if o[j] <= sl and j > t + 1:
                return (o[j] / e - 1) * 1e4 - cost_bp, 0, j
            if l[j] <= sl:
                return (sl / e - 1) * 1e4 - cost_bp, 0, j
            if o[j] >= tp and j > t + 1:
                return (o[j] / e - 1) * 1e4 - cost_bp, 1, j
            if h[j] >= tp:
                return (tp / e - 1) * 1e4 - cost_bp, 1, j
        else:
            if o[j] >= sl and j > t + 1:
                return (1 - o[j] / e) * 1e4 - cost_bp, 0, j
            if h[j] >= sl:
                return (1 - sl / e) * 1e4 - cost_bp, 0, j
            if o[j] <= tp and j > t + 1:
                return (1 - o[j] / e) * 1e4 - cost_bp, 1, j
            if l[j] <= tp:
                return (1 - tp / e) * 1e4 - cost_bp, 1, j
    return side * (c[last] / e - 1) * 1e4 - cost_bp, 0, last


@njit(cache=True)
def run_detector(o, h, l, c, a, fire, ta, tb, H, cost_bp):
    n = len(o)
    m = 0
    for t in range(n):
        if fire[t] != 0:
            m += 1
    ts = np.empty(m, np.int64); sides = np.empty(m, np.int8); pnl = np.empty(m); hit = np.empty(m, np.int8)
    k_ = 0
    free = 0
    for t in range(n - 1):
        if t < free or fire[t] == 0:
            continue
        A = a[t]
        if not np.isfinite(A) or A <= 0:
            continue
        p, k, j = trade(o, h, l, c, t, fire[t], A, ta, tb, H, cost_bp)
        ts[k_] = t; sides[k_] = fire[t]; pnl[k_] = p; hit[k_] = k
        k_ += 1
        free = j + 1
    return ts[:k_], sides[:k_], pnl[:k_], hit[:k_]


@njit(cache=True)
def run_pool(o, h, l, c, a, starts, side, ta, tb, H, cost_bp):
    m = len(starts)
    pnl, hit = np.empty(m), np.empty(m, np.int8)
    for i in range(m):
        t = starts[i]
        p, k, j = trade(o, h, l, c, t, side, a[t], ta, tb, H, cost_bp)
        pnl[i], hit[i] = p, k
    return pnl, hit


# ----------------------------------------------------------------------------------------------- study
def score_source(name: str, cost_bp: float, split: str, dets_only: list[str] | None = None, ml_year: int | None = None):
    d, bm = load(name)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    a = atr15(d)
    H = HOLD_MIN // bm
    print(f"  {name}: {len(d):,} bars {d.index[0]:%Y-%m-%d} -> {d.index[-1]:%Y-%m-%d}, bar {bm}m", flush=True)
    D = detectors(d, bm, a)
    if ml_year is not None and (dets_only is None or "ML HistGB p>0.6/<0.4" in dets_only):
        cache = OUT / f"ml_{name}.npy"
        if cache.exists() and len(np.load(cache)) == len(d):
            D["ML HistGB p>0.6/<0.4"] = np.load(cache)
        else:
            D["ML HistGB p>0.6/<0.4"] = ml_detector(d, bm, a, ml_year)
            np.save(cache, D["ML HistGB p>0.6/<0.4"])
    if dets_only is not None:
        D = {k: v for k, v in D.items() if k in dets_only}
    valid = np.flatnonzero(np.isfinite(a[:-H - 1]) & (a[:-H - 1] > 0))
    starts = valid[::15]
    t_split = np.searchsorted(d.index, pd.Timestamp(split))
    rows, pools = [], {}
    for ta in A_GRID:
        for tb in B_GRID:
            pl, hl = run_pool(o, h, l, c, a, starts, 1, ta, tb, H, cost_bp)
            ps, hs = run_pool(o, h, l, c, a, starts, -1, ta, tb, H, cost_bp)
            pools[(ta, tb)] = (pl, hl, ps, hs)
            for k, fire in D.items():
                ts, sides, pnl, hit = run_detector(o, h, l, c, a, fire, ta, tb, H, cost_bp)
                for per, msk in (("disc", ts < t_split), ("hold", ts >= t_split)):
                    if msk.sum() < 30:
                        continue
                    pm, hm, sm = pnl[msk], hit[msk], sides[msk]
                    pdisc = (starts < t_split) if per == "disc" else (starts >= t_split)
                    fl = float((sm > 0).mean())
                    r_ev = fl * pl[pdisc].mean() + (1 - fl) * ps[pdisc].mean()
                    r_hit = fl * hl[pdisc].mean() + (1 - fl) * hs[pdisc].mean()
                    rows.append(dict(source=name, det=k, a=ta, b=tb, period=per, n=int(msk.sum()), long_frac=fl,
                                     hit=float(hm.mean()), rand_hit=float(r_hit), ev_bp=float(pm.mean()),
                                     rand_ev_bp=float(r_ev), t=float(pm.mean() / pm.std() * np.sqrt(len(pm)))
                                     if pm.std() > 0 else 0.0,
                                     z=float((pm.mean() - r_ev) / (pm.std() / np.sqrt(len(pm)))) if pm.std() > 0 else 0.0))
    return pd.DataFrame(rows), pools, starts, t_split


def family_p(R: pd.DataFrame, pools, starts, t_split) -> tuple[float, float]:
    disc = R[R.period == "disc"]
    obs = disc.z.max()
    pd_ = starts < t_split
    mx = np.full(N_NULL, -np.inf)
    for r in disc.itertuples():
        pl, hl, ps, hs = pools[(r.a, r.b)]
        L, S = pl[pd_], ps[pd_]
        rev = r.long_frac * L.mean() + (1 - r.long_frac) * S.mean()
        nl = int(round(r.n * r.long_frac))
        for i in range(N_NULL):
            x = np.concatenate([RNG.choice(L, nl), RNG.choice(S, r.n - nl)])
            z = (x.mean() - rev) / (x.std() / np.sqrt(len(x))) if x.std() > 0 else 0.0
            if z > mx[i]:
                mx[i] = z
    return float(obs), float((mx >= obs).mean())


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = []

    def say(s=""):
        print(s, flush=True); lines.append(s)

    for mkt, cfg in MARKETS.items():
        say("=" * 120)
        say(f"{mkt.upper()}  primary {cfg['primary']}  cost {cfg['cost_bp']}bp round trip (Goat)  discovery < {cfg['split']} <= holdout")
        say("=" * 120)
        ml_year = 2009 if mkt == "gold" else 2019
        R, pools, starts, t_split = score_source(cfg["primary"], cfg["cost_bp"], cfg["split"], ml_year=ml_year)
        R.to_csv(OUT / f"{mkt}_cells.csv", index=False)
        disc = R[R.period == "disc"].copy()
        say("  RANDOM-ENTRY baseline (discovery, long/short avg): hit rate and net EV by geometry")
        for (ta, tb), (pl, hl, ps, hs) in pools.items():
            m = starts < t_split
            say(f"    TP {ta:>4}A / SL {tb:>3}A: random hit {100 * (hl[m].mean() + hs[m].mean()) / 2:5.1f}%  "
                f"net EV {(pl[m].mean() + ps[m].mean()) / 2:+7.2f}bp")
        say("\n  TOP 12 discovery cells by net EV (hit vs random hit at the same geometry):")
        top = disc.sort_values("ev_bp", ascending=False).head(12)
        for r in top.itertuples():
            say(f"    {r.det:<44} TP {r.a}A SL {r.b}A  n {r.n:>6}  hit {100 * r.hit:5.1f}% vs rand {100 * r.rand_hit:5.1f}%  "
                f"EV {r.ev_bp:+7.2f}bp (rand {r.rand_ev_bp:+7.2f})  t {r.t:+.2f}  z {r.z:+.2f}")
        hiacc = disc.sort_values("hit", ascending=False).head(5)
        say("\n  HIGHEST-ACCURACY discovery cells (to show what 'high accuracy' buys):")
        for r in hiacc.itertuples():
            say(f"    {r.det:<44} TP {r.a}A SL {r.b}A  hit {100 * r.hit:5.1f}% vs rand {100 * r.rand_hit:5.1f}%  EV {r.ev_bp:+7.2f}bp")
        known = disc[disc.det.str.startswith("L1")].sort_values("ev_bp", ascending=False).head(1)
        if len(known):
            k = known.iloc[0]
            say(f"\n  KNOWN-ANSWER (L1 prior-day level follow): best EV {k.ev_bp:+.2f}bp vs random {k.rand_ev_bp:+.2f}bp, z {k.z:+.2f}")
        obs, fp = family_p(R, pools, starts, t_split)
        say(f"\n  FAMILY max-stat (discovery, {len(disc)} cells): best z {obs:+.2f}, p {fp:.3f}")
        pick = disc.sort_values("ev_bp", ascending=False).iloc[0]
        hold = R[(R.period == "hold") & (R.det == pick.det) & (R.a == pick.a) & (R.b == pick.b)]
        say(f"\n  PICK (best discovery net EV): {pick.det}  TP {pick.a}A / SL {pick.b}A  disc EV {pick.ev_bp:+.2f}bp t {pick.t:+.2f}")
        if len(hold):
            hh = hold.iloc[0]
            say(f"  HOLDOUT: n {hh.n}  hit {100 * hh.hit:.1f}% vs rand {100 * hh.rand_hit:.1f}%  EV {hh.ev_bp:+.2f}bp  t {hh.t:+.2f}")
        else:
            hh = None
            say("  HOLDOUT: too few trades")
        R2, _, _, _ = score_source(cfg["second"], cfg["cost_bp"], "2100-01-01", dets_only=[pick.det],
                                   ml_year=(2022 if mkt == "gold" else 2018))
        s2 = R2[(R2.det == pick.det) & (R2.a == pick.a) & (R2.b == pick.b)]
        s2r = s2.iloc[0] if len(s2) else None
        if s2r is not None:
            say(f"  SECOND SOURCE {cfg['second']}: n {s2r.n}  hit {100 * s2r.hit:.1f}% vs rand {100 * s2r.rand_hit:.1f}%  "
                f"EV {s2r.ev_bp:+.2f}bp  t {s2r.t:+.2f}")
        ok = (hh is not None and hh.ev_bp > 0 and hh.t >= 2 and hh.hit > hh.rand_hit and fp < 0.05
              and s2r is not None and s2r.ev_bp > 0)
        say(f"\n  VERDICT {mkt.upper()}: {'PASS -> demo scalp bot' if ok else 'FAIL -> no scalp bot'}\n")
    (OUT / "report.txt").write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
