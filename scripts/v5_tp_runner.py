#!/usr/bin/env python3
"""§3fr near-TP runner vs fixed TP on the live TP bots. PREREG data/v5_runs/tp_runner/PREREG.md"""
from __future__ import annotations
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd
from numba import njit
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_scalp_detector import _et, atr15, load  # noqa: E402
from src.evaluation.controls import family_p  # noqa: E402
OUT = ROOT / "data/v5_runs/tp_runner"
CELLS = [(f, k, x) for f in (0.90, 0.95) for k in (0.5, 1.0, 2.0) for x in (1, 3)]
LOCK = 0.25


@njit(cache=True)
def sim(o, h, l, c, a, fire, ta, tb, H, runner, f, k, Hx):
    """Long only, one at a time. Returns per trade: signal idx, exit idx, gross bp, flag (0 sl/time,1 tp,2 runner), max run in A."""
    n = len(o)
    ts = np.empty(n // 2, np.int64); te = np.empty(n // 2, np.int64); g = np.empty(n // 2); fl = np.empty(n // 2, np.int8); mr = np.empty(n // 2)
    m = 0; t = 0
    while t < n - 2:
        if fire[t] == 0 or not np.isfinite(a[t]) or a[t] <= 0:
            t += 1; continue
        A = a[t]; e = o[t + 1]
        tp = e + ta * A; sl = e - tb * A; trig = e + f * ta * A
        on = False; peak = e; px = c[min(n - 1, t + H)]; flag = 0
        cap = min(n - 1, t + H); j = t + 1
        while j <= cap:
            if on:
                if o[j] <= sl and j > t + 1:
                    px = o[j]; flag = 2; break
                if l[j] <= sl:
                    px = sl; flag = 2; break
                peak = max(peak, h[j]); sl = max(sl, peak - k * A)
            else:
                if o[j] <= sl and j > t + 1:
                    px = o[j]; break
                if l[j] <= sl:
                    px = sl; break
                if runner:
                    if h[j] >= trig:
                        on = True; sl = max(sl, trig - 0.25 * A); peak = trig
                        cap = min(n - 1, t + Hx)          # extended cap starts counting from entry
                else:
                    if o[j] >= tp and j > t + 1:
                        px = o[j]; flag = 1; break
                    if h[j] >= tp:
                        px = tp; flag = 1; break
            j += 1
        if j > cap:
            j = cap; px = c[cap]; flag = 2 if on else 0
        ts[m] = t; te[m] = j; g[m] = (px / e - 1) * 1e4; fl[m] = flag; mr[m] = (peak - e) / A
        m += 1; t = j + 1
    return ts[:m], te[:m], g[:m], fl[:m], mr[:m]


def daily(idx, te, net):
    return pd.Series(net, index=idx[te].normalize()).groupby(level=0).sum()


def tstat(x):
    return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def sr(x):
    x = x[x.index.dayofweek < 5]
    return x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan


def judge(name, base, cells, split, extra, L):
    """base/cells: daily net bp Series. Daily P&L in bp of a constant notional (risk-neutral comparison)."""
    ix = base.index
    for v in cells.values():
        ix = ix.union(v.index)
    B = base.reindex(ix, fill_value=0.0)
    D = pd.DataFrame({c: v.reindex(ix, fill_value=0.0) - B for c, v in cells.items()})
    fam = family_p(D)
    L.append(f"\n{name}: base Sharpe {sr(B):+.2f}, total {B.sum():+,.0f}bp  | family (gross max-stat on daily diff) best {fam['best']} t {fam['t_net']:+.2f} p {fam['p']:.3f}")
    L.append(f"  {'cell':<18} {'Sharpe':>7} {'total bp':>9} {'diff t':>7} {'H1 diff':>8} {'H2 diff':>8}  {extra[0]}")
    passed = []
    for c, d in D.items():
        S = B + d
        h1, h2 = d[d.index < split].sum(), d[d.index >= split].sum()
        t = tstat(d)
        L.append(f"  {c:<18} {sr(S):>+7.2f} {S.sum():>+9,.0f} {t:>+7.2f} {h1:>+8,.0f} {h2:>+8,.0f}  {extra[1][c]}")
        if fam["p"] <= 0.05 and t >= 2 and h1 > 0 and h2 > 0 and sr(S) >= sr(B):
            passed.append(c)
    L.append(f"  PASS: {passed or 'none'}")
    print("\n".join(L[-(len(D) + 3):]), flush=True)


def scalp_system(name, d, a, p, cost_bp, split, L):
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    H = 240 // int((d.index[1] - d.index[0]).total_seconds() // 60 or 1) if False else None
    return o, h, l, c


def run_scalp(label, frames, split, L, H):
    """frames: list of (d, a, fire, cost_bp). Pools daily net bp across instruments."""
    base = []; cells = {f"f{f:.2f}_k{k}_H{x}x": [] for f, k, x in CELLS}; info = {c: [] for c in cells}
    for d, a, fire, cost in frames:
        o, h, l, c = (d[x].to_numpy() for x in ("open", "high", "low", "close"))
        ts, te, g, fl, mr = sim(o, h, l, c, a, fire, 2.0, 4.0, H, False, 1.0, 1.0, H)
        base.append(daily(d.index, te, g - cost))
        tp_sig = set(ts[fl == 1])
        for (f, k, x), cn in zip(CELLS, cells):
            ts2, te2, g2, fl2, mr2 = sim(o, h, l, c, a, fire, 2.0, 4.0, H, True, f, k, H * x)
            cells[cn].append(daily(d.index, te2, g2 - cost))
            rn = fl2 == 2
            info[cn].append((rn.sum(), (g2[rn] < (2.0 * a[ts2[rn]] / o[ts2[rn] + 1]) * 1e4).sum(), (mr2[rn] >= 4.0).sum(), len(tp_sig)))
    B = pd.concat(base).groupby(level=0).sum()
    C = {cn: pd.concat(v).groupby(level=0).sum() for cn, v in cells.items()}
    ex = {cn: "runners {:,} | ended below TP {:.0%} | ran ≥2×TP {:.1%} (base TP hits {:,})".format(
        *(lambda s: (s[0], s[1] / max(s[0], 1), s[2] / max(s[0], 1), s[3]))(np.sum(v, axis=0))) for cn, v in info.items()}
    judge(label, B, C, split, ("runner stats", ex), L)


def zigzag(L):
    import scripts.v5_zigzag_long_history as Z
    from scripts.v5_zigzag_fall_gate import circuit, daily as zdaily
    for src, spread in (("cme", 0.25), ("switch", 0.34)):
        cfg = Z.SRC[src]; start = pd.Timestamp(cfg["start"])
        g = Z.load(src, cfg["gold"])
        p = pd.read_csv(Z.OUT / src / "probs.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(g.index).to_numpy()
        fire = np.isfinite(p) & (p >= Z.THR) & ~circuit(g, zdaily(g), 1.0, "day") & (g.index >= start)
        o, h, l = (g[x].to_numpy() for x in ("open", "high", "low")); at = Z.atr(g).to_numpy(); T = g.index; n = len(g)

        def bt(runner, f=1.0, k=1.0, x=1):
            R, tout, nrun, below, big = [], [], 0, 0, 0
            i = 0
            while i < n - 1:
                if not fire[i] or not np.isfinite(at[i]):
                    i += 1; continue
                s = i + 1; e = o[s] + spread; risk = Z.TRAIL * at[i]; A = at[i]
                sl, best, tp = e - risk, e, e + Z.TP_R * risk; trig = e + f * Z.TP_R * risk
                on, cap = False, Z.MAX_HOLD; j, px = n - 1, o[-1]
                for j in range(s, n):
                    if l[j] <= sl:
                        px = min(sl, o[j]); break
                    if not on:
                        if runner and h[j] >= trig:
                            on = True; nrun += 1; cap = Z.MAX_HOLD * x
                            sl = max(sl, trig - LOCK * A)
                        elif not runner and h[j] >= tp:
                            px = max(tp, o[j]); break
                    if j - s >= cap:
                        px = o[j]; break
                    best = max(best, h[j])
                    sl = max(sl, best - (k * A if on else Z.TRAIL * at[j]))
                if on:
                    below += px < tp; big += (best - e) >= 2 * Z.TP_R * risk
                days = (T[j] - T[s]).total_seconds() / 86400
                R.append((px - e + e * cfg["swap"] * days / 365) / risk); tout.append(T[j]); i = j
            ser = pd.Series(Z.RISK * np.array(R) * 1e4, index=pd.DatetimeIndex(tout).normalize()).groupby(level=0).sum()
            return ser, (nrun, below, big)
        B, _ = bt(False)
        C, ex = {}, {}
        for f, k, x in CELLS:
            cn = f"f{f:.2f}_k{k}_H{x}x"
            C[cn], (nr, bl, bg) = bt(True, f, k, x)
            ex[cn] = f"runners {nr} | ended below TP {bl / max(nr, 1):.0%} | ran ≥2×TP {bg / max(nr, 1):.1%}"
        mid = start + (T[-1] - start) / 2
        judge(f"S3 ZigZag B+CB {src.upper()} (daily P&L in bp of equity at 0.25% risk)", B, C, mid, ("runner stats", ex), L)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    L = ["§3fr NEAR-TP RUNNER vs fixed TP (daily net P&L; one trade at a time; pessimistic bar order)"]
    # S1 gold scalper M1
    d, _ = load("oanda_xau_m1"); a = atr15(d)
    p = np.load(ROOT / "data/v5_runs/scalp_v2/p.npy"); prev = np.roll(p, 1)
    fire = ((p > 0.60) & (prev <= 0.60) & np.isfinite(p) & np.isfinite(prev) & np.isfinite(a)).astype(np.int8)
    fire[d.index < "2012-01-01"] = 0
    cost = 0.34 / d.close.to_numpy() * 1e4
    run_scalp("S1 gold ML scalper M1 (bp per unit notional, Goat $0.34)", [(d, a, fire, float(np.median(cost[-500000:])))], pd.Timestamp("2023-01-01"), L, 240)
    del d, a, p, prev, fire; gc.collect()
    # S2 basket M5
    cen = pd.read_csv(ROOT / "data/v5_runs/symbol_census/switch_census.csv").set_index("name").spread_bp
    MAP = dict(XAUEUR="XAUEURs", BCOUSD="BRENTs", EURUSD="EURUSDs", USDCAD="USDCADs", EURJPY="EURJPYs", GBPJPY="GBPJPYs")
    fr = []
    for nm, sw in MAP.items():
        d = pd.read_parquet(ROOT / f"data/oanda_hf/5/{nm}.parquet"); d.index = _et(pd.to_datetime(d.time, unit="s"))
        d = d[["open", "high", "low", "close"]].astype(float); d = d[~d.index.duplicated(keep="last")].sort_index(); d = d[d.index >= "2005-01-01"]
        a = atr15(d); p = np.load(ROOT / f"data/v5_runs/scalp_panel/p_{nm}.npy").astype(float); prev = np.roll(p, 1)
        fire = ((p > 0.60) & (prev <= 0.60) & np.isfinite(p) & np.isfinite(prev) & np.isfinite(a)).astype(np.int8)
        fire[d.index < "2012-01-01"] = 0
        fr.append((d, a, fire, float(cen[sw])))
    run_scalp("S2 six-instrument basket M5 (bp per unit notional per instrument, summed)", fr, pd.Timestamp("2019-01-01"), L, 48)
    del fr; gc.collect()
    zigzag(L)
    (OUT / "report.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
