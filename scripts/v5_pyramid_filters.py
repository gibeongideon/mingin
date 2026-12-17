#!/usr/bin/env python3
"""§3fs-b: do entry filters improve the live PYRAMID contest bot? Each filter vs a RANDOM veto of
the same number of ZigZag fires (10 resamples). All filters causal at the signal bar's close.
  TREND  champion-style: EWMA(16d) > EWMA(64d) on H1 closes (24 bars/day)
  R120   120-bar return > 0 (§3es survivor)
  DVOL   downside vol (std of negative H1 returns, 120 bars) <= its trailing 1-year median (§3es)
  TREND+DVOL
(The XAU advisor's DIRECTION output has no skill, AUC 0.50-0.52, §3az; not re-tested.)"""
import sys; from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import scripts.v5_competition_gamble as G
Z = G.Z; V = G.VARIANTS["PYR r5% same step1.5 N4"]

def score(o, h, l, c, at, fire, idx, spr):
    R = np.array([G.contest(V, o, h, l, c, at, fire, a, b, spr)[0] for a, b in idx]) / 1e4 - 1
    return dict(ge50=(R >= .5).mean(), ge100=(R >= 1).mean(), lt50=(R <= -.5).mean(), med=np.median(R), mean=R.mean())

L = ["§3fs-b PYRAMID entry filters vs random veto (same count, 10 resamples); 30-day contests from $10k", ""]
for src, spr in (("switch", 0.34), ("cme", 0.25)):
    cfg = Z.SRC[src]; g = Z.load(src, cfg["gold"])
    p = pd.read_csv(Z.OUT / src / "probs.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(g.index).to_numpy()
    fire = np.isfinite(p) & (p >= Z.THR) & ~G.circuit(g, G.zdaily(g), 1.0, "day") & (g.index >= pd.Timestamp(cfg["start"]))
    o, h, l, c = (g[x].to_numpy() for x in ("open", "high", "low", "close")); at = Z.atr(g).to_numpy(); T = g.index
    cl = g.close; r = cl.pct_change()
    trend = (cl.ewm(span=16 * 24).mean() > cl.ewm(span=64 * 24).mean()).to_numpy()
    r120 = (cl / cl.shift(120) > 1).to_numpy()
    dv = r.clip(upper=0).rolling(120).std()
    dvol = (dv <= dv.rolling(24 * 252, min_periods=24 * 60).median()).to_numpy()
    F = {"TREND": trend, "R120": r120, "DVOL": dvol, "TREND+DVOL": trend & dvol}
    starts = pd.date_range(cfg["start"], T[-1] - pd.Timedelta(days=30), freq="7D")
    idx = [(T.searchsorted(t), T.searchsorted(t + pd.Timedelta(days=30))) for t in starts]
    b = score(o, h, l, c, at, fire, idx, spr)
    L.append(f"== {src.upper()} {len(idx)} contests | ZigZag fires {fire.sum()}")
    L.append(f"{'filter':12s} {'kept':>5s} {'>=+50%':>7s} {'rand':>6s} {'pctl':>5s} {'>=+100%':>8s} {'<=-50%':>7s} {'median':>7s} {'rand':>7s} {'mean':>7s} {'rand':>7s}")
    L.append(f"{'NONE (live)':12s} {1:5.0%} {b['ge50']:7.1%} {'':>6s} {'':>5s} {b['ge100']:8.1%} {b['lt50']:7.1%} {b['med']:+7.1%} {'':>7s} {b['mean']:+7.1%}")
    print(L[-1], flush=True)
    fi = np.flatnonzero(fire)
    for nm, f in F.items():
        ff = fire & f; k = ff.sum()
        s = score(o, h, l, c, at, ff, idx, spr)
        rnd = []
        for seed in range(10):
            rf = np.zeros_like(fire); rf[np.random.default_rng(seed).choice(fi, k, replace=False)] = True
            rnd.append(score(o, h, l, c, at, rf, idx, spr))
        rg = np.array([x["ge50"] for x in rnd]); rm = np.array([x["mean"] for x in rnd]); rmed = np.array([x["med"] for x in rnd])
        pct = (rg < s["ge50"]).mean() + 0.5 * (rg == s["ge50"]).mean()
        L.append(f"{nm:12s} {k / fire.sum():5.0%} {s['ge50']:7.1%} {rg.mean():6.1%} {pct:5.0%} {s['ge100']:8.1%} {s['lt50']:7.1%} {s['med']:+7.1%} {rmed.mean():+7.1%} {s['mean']:+7.1%} {rm.mean():+7.1%}")
        print(L[-1], flush=True)
    L.append("")
(ROOT / "data/v5_runs/competition_gamble/filters.txt").write_text("\n".join(L) + "\n"); print("\n".join(L))
