"""§3fp ZigZag overlay stack vs random timing. Prereg data/v5_runs/zigzag_edge/PREREG.md"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.v5_zigzag_long_history as Z  # noqa: E402
from scripts.v5_zigzag_fall_gate import circuit, daily  # noqa: E402

OUT = ROOT / "data/v5_runs/zigzag_edge"
SPREADS = dict(cme=0.25, switch=0.34)


def lin(p):
    return 0.5 + np.clip((p - 0.60) / 0.20, 0, 1)


def run(g, p, fires, start, swap, spread, cb, dvhigh, variant):
    f = fires & ~cb if variant >= 1 else fires
    tr, _ = Z.backtest(g, f, start, swap, spread)
    if tr.empty:
        return 0.0
    i = g.index.get_indexer(tr.t_in) - 1                       # signal bar
    w = np.ones(len(tr))
    if variant >= 2:
        w *= np.where(dvhigh[i], 0.5, 1.0)
    if variant >= 3:
        w *= lin(p[i])
    days = pd.date_range(start.normalize(), g.index[-1].normalize(), freq="D")
    v = np.zeros(len(days))
    np.add.at(v, days.get_indexer(tr.t_out.dt.normalize()), Z.RISK * tr.R.values * w / w.mean())
    ret = pd.Series(v, index=days)
    return Z.sharpe(ret[ret.index.dayofweek < 5])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    L = ["§3fp ZigZag overlay stack vs random timing (circular shifts, overlays recomputed)"]
    for src in ("cme", "switch"):
        cfg = Z.SRC[src]; start = pd.Timestamp(cfg["start"])
        g = Z.load(src, cfg["gold"])
        p = pd.read_csv(Z.OUT / src / "probs.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(g.index).to_numpy()
        fires = np.isfinite(p) & (p >= Z.THR)
        cb = circuit(g, daily(g), 1.0, "day")
        r = g.close.pct_change(); dn = r.where(r < 0, 0.0).rolling(500).std()
        dvhigh = (dn >= dn.rolling(2000).median()).to_numpy()
        s0 = int((g.index < start).sum())
        rng = np.random.default_rng(11); shifts = rng.integers(500, len(g) - s0 - 500, 300)
        gd = g[g.index >= start].close.resample("D").last().dropna().pct_change().dropna() + cfg["swap"] / 252
        L.append(f"\n{src.upper()} {start.date()}..{g.index[-1].date()} spread ${SPREADS[src]}  hold gold Sharpe {Z.sharpe(gd[gd.index.dayofweek < 5]):+.2f}")
        for v, name in enumerate(["V0 base", "V1 +circuit breaker", "V2 +downside-vol taper", "V3 +LIN prob sizing"]):
            obs = run(g, p, fires, start, cfg["swap"], SPREADS[src], cb, dvhigh, v)
            nl = []
            for k in shifts:
                fz, pz = fires.copy(), p.copy()
                fz[s0:] = np.roll(fires[s0:], int(k)); pz[s0:] = np.roll(p[s0:], int(k))
                nl.append(run(g, pz, fz, start, cfg["swap"], SPREADS[src], cb, dvhigh, v))
            nl = np.array(nl)
            L.append(f"  {name:<24} Sharpe {obs:+.2f} | random timing median {np.median(nl):+.2f} 95th {np.percentile(nl, 95):+.2f} p {(nl >= obs).mean():.3f}")
            print(L[-1], flush=True)
    txt = "\n".join(L); print(txt); (OUT / "report.txt").write_text(txt + "\n")


if __name__ == "__main__":
    main()
