#!/usr/bin/env python3
"""TabPFN on the ZigZag trade list (walk-forward by year). Prereg data/v5_runs/zigzag_tabpfn/PREREG.md."""
from __future__ import annotations

import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.v5_zigzag_best_search as B  # noqa: E402
import scripts.v5_zigzag_long_history as Z  # noqa: E402
from scripts.v5_zigzag_recency import week_feats  # noqa: E402
from scripts.v5_zigzag_signal import _frame  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "zigzag_tabpfn"
FIRST = dict(cme=2015, switch=2020)
RNG = np.random.default_rng(31)


def tabpfn_model():
    """TabPFN v2 (public weights; v2.5+ need a Prior Labs account + licence acceptance, not used)."""
    from tabpfn import TabPFNClassifier
    from tabpfn.constants import ModelVersion
    return TabPFNClassifier.create_default_for_version(ModelVersion.V2, device="cpu", ignore_pretraining_limits=True,
                                                       random_state=0)


def hanley_se(auc, npos, nneg):
    q1, q2 = auc / (2 - auc), 2 * auc * auc / (1 + auc)
    return np.sqrt((auc * (1 - auc) + (npos - 1) * (q1 - auc * auc) + (nneg - 1) * (q2 - auc * auc)) / (npos * nneg))


def main() -> int:
    L = ["ZIGZAG TRADE-LIST META-MODEL: TabPFN vs HistGB vs logistic (walk-forward by year, target = trade wins)"]
    verdict = []
    for src in ("cme", "switch"):
        S = B.Src(src)
        S.pt = B.load_top(S)
        g = S.g
        fire = np.isfinite(S.p) & (S.p >= 0.60) & S.ok & ~S.cb
        sig, ex, R = B.engine(S.o, S.h, S.l, S.a, S.tdays, fire, 3.0, 4.3, 120, True, S.spread, S.swap)
        F, _, _ = _frame(g)
        Wf = week_feats(g)
        day_open = g.groupby(g.index.normalize()).open.transform("first")
        ny = g.index.tz_localize("UTC").tz_convert("America/New_York") if src == "cme" else \
            (g.index - pd.Timedelta(hours=7))
        X = pd.concat([F.reset_index(drop=True), Wf.reset_index(drop=True)], axis=1)
        X["p_bot"], X["p_top"], X["taper"] = S.p, S.pt, S.dvhigh.astype(float)
        X["day_move_atr"] = ((g.close - day_open) / S.a).to_numpy()
        X["hour_ny"], X["weekday"] = np.asarray(ny.hour), np.asarray(ny.dayofweek)
        Xt = X.iloc[sig].to_numpy(np.float64)
        y = (R > 0).astype(int)
        t_sig, t_ex = g.index[sig], g.index[ex]
        w_inc = B.weights(S, sig, S.p, True)
        preds = {k: np.full(len(R), np.nan) for k in ("tabpfn", "hgb", "logreg")}
        half = np.zeros(len(R), bool)
        t0 = time.time()
        for yr in range(FIRST[src], g.index[-1].year + 1):
            tr = t_ex < pd.Timestamp(f"{yr}-01-01")
            te = (t_sig >= pd.Timestamp(f"{yr}-01-01")) & (t_sig < pd.Timestamp(f"{yr + 1}-01-01"))
            if te.sum() == 0:
                continue
            Xtr = np.nan_to_num(Xt[tr]); Xte = np.nan_to_num(Xt[te])
            models = {"tabpfn": tabpfn_model(),
                      "hgb": HistGradientBoostingClassifier(max_iter=200, max_leaf_nodes=15, learning_rate=0.05,
                                                            random_state=0),
                      "logreg": make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, C=0.1))}
            for k, m in models.items():
                m.fit(Xtr, y[tr])
                preds[k][te] = m.predict_proba(Xte)[:, 1]
                if k == "tabpfn":
                    cut = np.quantile(m.predict_proba(Xtr)[:, 1], 1 / 3)
                    half[te] = preds[k][te] < cut
            print(f"{src} {yr}: train {tr.sum()} test {te.sum()} [{time.time() - t0:.0f}s]", flush=True)
        test = np.isfinite(preds["tabpfn"])
        L.append(f"\n{src.upper()}: {len(R)} trades, test {test.sum()} trades from {FIRST[src]}, win rate {y[test].mean():.1%}")
        for k, p in preds.items():
            auc = roc_auc_score(y[test], p[test])
            se = hanley_se(auc, y[test].sum(), (1 - y[test]).sum())
            rho = pd.Series(p[test]).corr(pd.Series(R[test]), method="spearman")
            L.append(f"  {k:<7} OOS AUC {auc:.4f} (z {(auc - 0.5) / se:+.2f})  Spearman(pred, R) {rho:+.3f}")
            if k == "tabpfn":
                auc_ok = (auc - 0.5) / se >= 2
        # sizing on the test trades
        st, ex_t, R_t, w_t, h_t = sig[test], ex[test], R[test], w_inc[test], half[test]

        def daily(mult):
            w = w_t * mult
            return S.daily(ex_t, Z.RISK * R_t * w / w.mean())

        inc = daily(np.ones(test.sum()))
        cell = daily(np.where(h_t, 0.5, 1.0))
        ctrl = []
        for _ in range(200):
            hz = np.zeros(test.sum(), bool)
            hz[RNG.choice(test.sum(), int(h_t.sum()), replace=False)] = True
            ctrl.append(B.sr(daily(np.where(hz, 0.5, 1.0))))
        pct = 100 * (np.array(ctrl) < B.sr(cell)).mean()
        t = B.mv_t(cell, inc)
        L.append(f"  sizing (half when TabPFN low, {h_t.mean():.0%} halved): Sharpe {B.sr(cell):+.2f} vs incumbent "
                 f"{B.sr(inc):+.2f}, matched-vol t {t:+.2f}, random-halving control pct {pct:.0f}  "
                 f"(R of halved trades {R_t[h_t].mean():+.3f} vs kept {R_t[~h_t].mean():+.3f})")
        verdict.append(auc_ok and pct >= 95 and t >= 1.65)
    L.append(f"\nVERDICT: {'PASS' if all(verdict) else 'FAIL'} (TabPFN must pass AUC z>=2, control >=95th, t>=1.65 in both sources)")
    txt = "\n".join(L)
    print(txt)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
