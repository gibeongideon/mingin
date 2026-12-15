#!/usr/bin/env python3
"""§3fr-b breakeven stop when approaching TP (TP kept). Fixed event set = the base rule's entries."""
from __future__ import annotations
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd
from numba import njit
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_tp_runner import sim, OUT  # noqa: E402
from scripts.v5_scalp_detector import _et, atr15, load  # noqa: E402
from src.evaluation.controls import family_p  # noqa: E402
FS = (0.50, 0.75, 0.90)


@njit(cache=True)
def one(o, h, l, c, t, A, ta, tb, H, f):
    n = len(o); e = o[t + 1]; tp = e + ta * A; sl = e - tb * A; trig = e + f * ta * A
    be = False; cap = min(n - 1, t + H)
    for j in range(t + 1, cap + 1):
        if o[j] <= sl and j > t + 1:
            return (o[j] / e - 1) * 1e4, 2 if be else 0
        if l[j] <= sl:
            return (sl / e - 1) * 1e4, 2 if be else 0
        if o[j] >= tp and j > t + 1:
            return (o[j] / e - 1) * 1e4, 1
        if h[j] >= tp:
            return (tp / e - 1) * 1e4, 1
        if f > 0 and not be and h[j] >= trig:
            be = True; sl = max(sl, e)          # active from the next bar
    return (c[cap] / e - 1) * 1e4, 3


def tt(x):
    return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def report(name, rows, split, L):
    R = pd.DataFrame(rows)            # columns: t, base, be_0.50.., cost
    R = R.set_index("t").sort_index()
    D = pd.DataFrame({f"BE@{f:.2f}": R[f"be{f}"] - R.base for f in FS})
    Dd = D.groupby(D.index.normalize()).sum()
    fam = family_p(Dd)
    L.append(f"\n{name}: {len(R):,} trades, base net {(R.base - R.cost).mean():+.2f}bp/trade | family p {fam['p']:.3f}")
    for f in FS:
        d = D[f"BE@{f:.2f}"]; k = f"be{f}"
        L.append(f"  BE at {int(f*100)}% of TP: net {(R[k] - R.cost).mean():+.2f}bp/trade, diff {d.mean():+.3f}bp (t {tt(d):+.2f}) "
                 f"H1 {d[d.index < split].mean():+.3f} H2 {d[d.index >= split].mean():+.3f} | trades stopped at breakeven {(R[k+'_fl'] == 2).mean():.1%}, TP hits {(R[k+'_fl'] == 1).mean():.1%} vs base {(R.base_fl == 1).mean():.1%}")
    print("\n".join(L[-4:]), flush=True)


def scalp_rows(frames, H):
    rows = []
    for d, a, fire, cost in frames:
        o, h, l, c = (d[x].to_numpy() for x in ("open", "high", "low", "close"))
        ts, te, g, fl, _ = sim(o, h, l, c, a, fire, 2.0, 4.0, H, False, 1.0, 1.0, H)
        for t, gb, fb in zip(ts, g, fl):
            r = dict(t=d.index[t], base=gb, base_fl=fb, cost=cost)
            for f in FS:
                r[f"be{f}"], r[f"be{f}_fl"] = one(o, h, l, c, t, a[t], 2.0, 4.0, H, f)
            rows.append(r)
    return rows


def main():
    L = ["§3fr-b BREAKEVEN STOP WHEN APPROACHING TP (TP kept; fixed event set; bp per trade)"]
    d, _ = load("oanda_xau_m1"); a = atr15(d)
    p = np.load(ROOT / "data/v5_runs/scalp_v2/p.npy"); prev = np.roll(p, 1)
    fire = ((p > 0.60) & (prev <= 0.60) & np.isfinite(p) & np.isfinite(prev) & np.isfinite(a)).astype(np.int8)
    fire[d.index < "2012-01-01"] = 0
    report("S1 gold scalper M1", scalp_rows([(d, a, fire, 0.34 / 2500 * 1e4)], 240), pd.Timestamp("2023-01-01"), L)
    del d, a, p, prev, fire; gc.collect()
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
    report("S2 six-instrument basket M5", scalp_rows(fr, 48), pd.Timestamp("2019-01-01"), L)
    del fr; gc.collect()
    # S3 ZigZag: base trades, then BE variant per trade (TP 4.3R, 3-ATR trail kept)
    import scripts.v5_zigzag_long_history as Z
    from scripts.v5_zigzag_fall_gate import circuit, daily as zd
    for src, spread in (("cme", 0.25), ("switch", 0.34)):
        cfg = Z.SRC[src]; start = pd.Timestamp(cfg["start"]); g = Z.load(src, cfg["gold"])
        p = pd.read_csv(Z.OUT / src / "probs.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(g.index).to_numpy()
        fire = np.isfinite(p) & (p >= Z.THR) & ~circuit(g, zd(g), 1.0, "day") & (g.index >= start)
        o, h, l = (g[x].to_numpy() for x in ("open", "high", "low")); at = Z.atr(g).to_numpy(); T = g.index; n = len(g)

        def tr(i, f):
            s = i + 1; e = o[s] + spread; risk = Z.TRAIL * at[i]; sl, best, tp = e - risk, e, e + Z.TP_R * risk
            trig = e + f * Z.TP_R * risk; be = False
            for j in range(s, n):
                if l[j] <= sl:
                    return (min(sl, o[j]) - e) / risk, j, 2 if be and sl <= e + 1e-9 else 0
                if h[j] >= tp:
                    return (max(tp, o[j]) - e) / risk, j, 1
                if j - s >= Z.MAX_HOLD:
                    return (o[j] - e) / risk, j, 3
                best = max(best, h[j]); sl = max(sl, best - Z.TRAIL * at[j])
                if f > 0 and not be and h[j] >= trig:
                    be = True; sl = max(sl, e)
            return (o[-1] - e) / risk, n - 1, 3
        rows, i = [], 0
        while i < n - 1:
            if not fire[i] or not np.isfinite(at[i]):
                i += 1; continue
            rb, j, fb = tr(i, 0.0)
            r = dict(t=T[i], base=rb * 1e4 * Z.RISK, base_fl=fb, cost=0.0)
            for f in FS:
                v, _, fl = tr(i, f); r[f"be{f}"] = v * 1e4 * Z.RISK; r[f"be{f}_fl"] = fl
            rows.append(r); i = j
        report(f"S3 ZigZag B+CB {src.upper()} (bp of equity per trade, 0.25% risk)", rows, start + (T[-1] - start) / 2, L)
    (OUT / "report_breakeven.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
