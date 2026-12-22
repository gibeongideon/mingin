#!/usr/bin/env python3
"""Recent-data learning for the ZigZag detector: short windows, recency weights, a short+long blend, and short- vs
week-horizon INPUTS. Prereg data/v5_runs/zigzag_recency/PREREG.md (user 2026-12-22).

    .venv/bin/python scripts/v5_zigzag_recency.py cme      # or switch
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.v5_zigzag_best_search as B  # noqa: E402
from scripts.v5_xau_turning_ml import atr  # noqa: E402
from scripts.v5_zigzag_signal import TOL, _frame  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "zigzag_recency"
SHORT = ["z10", "pctl10", "rsi7", "mom", "accel", "upwick", "lowick", "clpos", "run_up", "run_dn"]


def week_feats(df: pd.DataFrame) -> pd.DataFrame:
    c, a = df.close, atr(df)
    f = pd.DataFrame(index=df.index)
    for w in (120, 240):
        f[f"z{w}"] = (c - c.rolling(w).mean()) / c.rolling(w).std()
        f[f"pctl{w}"] = c.rolling(w).rank(pct=True)
    f["mom24"] = (c - c.shift(24)) / a
    f["mom120"] = (c - c.shift(120)) / a
    f["ema200_dist"] = (c - c.ewm(span=200).mean()) / a
    return f


def walk(F, y, ok, start, block, window, hl=None, min_rows=300):
    out = np.full(len(y), np.nan)
    for s in range(start, len(y), block):
        hi = s - (TOL + 1)
        lo = 0 if window == 0 else max(0, hi - window)
        idx = np.arange(lo, hi)
        idx = idx[ok[idx]]
        if len(idx) < min_rows or len(np.unique(y[idx])) < 2:
            continue
        w = None if hl is None else 0.5 ** ((hi - idx) / hl)
        clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=0)
        clf.fit(F[idx], y[idx], sample_weight=w)
        sl = np.arange(s, min(s + block, len(y)))
        sl = sl[ok[sl]]
        if len(sl):
            out[sl] = clf.predict_proba(F[sl])[:, 1]
    return out


def main() -> int:
    src = sys.argv[1]
    S = B.Src(src)
    df = S.g
    F, y, ok = _frame(df)
    W = week_feats(df)
    FW = pd.concat([F, W], axis=1)
    okw = ok & W.notna().all(axis=1).to_numpy()
    start = 20_000 + TOL + 1
    arms = {
        "W20K": lambda: walk(F.values, y, ok, start, 500, 20_000),
        "EXPAND": lambda: walk(F.values, y, ok, start, 500, 0),
        "W1000": lambda: walk(F.values, y, ok, start, 100, 1_000),
        "W500": lambda: walk(F.values, y, ok, start, 100, 500),
        "RW2000": lambda: walk(F.values, y, ok, start, 500, 20_000, hl=2_000),
        "F_SHORT": lambda: walk(F[SHORT].values, y, ok, start, 500, 20_000),
        "F_WEEK": lambda: walk(FW.values, y, okw, start, 500, 20_000),
    }
    P = {}
    for k, f in arms.items():
        t0 = time.time()
        P[k] = f()
        print(f"{src} {k} done in {time.time() - t0:.0f}s", flush=True)
    P["BLEND"] = np.nanmean(np.vstack([P["W20K"], P["W1000"]]), axis=0)
    pd.DataFrame(P, index=df.index).to_parquet(OUT / f"probs_{src}.parquet")

    c = df.close.to_numpy()
    fwd = np.full(len(c), np.nan)
    fwd[:-48] = (c[48:] / c[:-48] - 1) * 1e4
    common = np.all([np.isfinite(v) for v in P.values()], axis=0) & ok & okw & np.isfinite(fwd)
    half = np.flatnonzero(common)[common.sum() // 2]
    t_start = df.index[np.flatnonzero(common)[0]]
    base_fwd = fwd[common].mean()
    ref = None
    rows = []
    for k in ["W20K", "EXPAND", "W1000", "W500", "RW2000", "BLEND", "F_SHORT", "F_WEEK"]:
        p = P[k]
        m1, m2 = common & (np.arange(len(y)) < half), common & (np.arange(len(y)) >= half)
        fire = common & (p >= 0.60)
        r, _, R = B.cell_returns(S, np.where(common, p, np.nan), B.INCUMBENT)
        r = r[r.index >= t_start.normalize()]
        if ref is None:
            ref = r
        rows.append(dict(arm=k, auc=roc_auc_score(y[common], p[common]), auc_h1=roc_auc_score(y[m1], p[m1]),
                         auc_h2=roc_auc_score(y[m2], p[m2]), fires_pct=100 * fire.sum() / common.sum(),
                         prec60=y[fire].mean(), fwd48_vs_base=fwd[fire].mean() - base_fwd, trades=len(R),
                         sharpe=B.sr(r), t_vs_W20K=(B.mv_t(r, ref) if k != "W20K" else 0.0)))
    A = pd.DataFrame(rows).round(4)
    ref_row = A.iloc[0]
    A["pass"] = (A.auc_h1 > ref_row.auc_h1) & (A.auc_h2 > ref_row.auc_h2) & (A.t_vs_W20K >= 1.65)
    txt = (f"ZIGZAG RECENT-DATA LEARNING, {src.upper()} gold-only H1, scored {t_start:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d}"
           f" ({common.sum():,} bars); base rate {y[common].mean():.4f}, base 48h fwd {base_fwd:+.2f}bp\n"
           + A.to_string(index=False) +
           "\n(prec60 = precision when P >= 0.60; fwd48_vs_base = 48h return of fired bars minus all bars, bp; sharpe = the"
           " live trading rule driven by that arm's probabilities over the scored span)")
    print(txt)
    (OUT / f"report_{src}.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
