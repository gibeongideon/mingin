#!/usr/bin/env python3
"""Two-detector round: P(top) as an exit, the P(bottom) x P(top) map + ML, sizing ideas 3-5, bear-regime shorts.
Prereg data/v5_runs/zigzag_two_detector/PREREG.md (user 2026-12-22).

    .venv/bin/python scripts/v5_zigzag_two_detector.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.v5_zigzag_best_search as B  # noqa: E402
import scripts.v5_zigzag_long_history as Z  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "zigzag_two_detector"
OOS = pd.Timestamp("2021-01-01")
N_CTRL = 200
RNG = np.random.default_rng(2026)


@njit(cache=True)
def engine_tx(o, h, l, a, tdays, fire, ptop, x, mode, spread, swap):
    """Incumbent exits (3 ATR trail, TP 4.3R, hold 120) plus a P(top) rule: mode 1 exit next open, 2 tighten to 1.5 ATR."""
    n = len(o)
    sig = np.empty(n, np.int64); ex = np.empty(n, np.int64); R = np.empty(n)
    k, i = 0, 0
    while i < n - 1:
        if not fire[i]:
            i += 1
            continue
        s = i + 1
        e = o[s] + spread
        risk = 3.0 * a[i]
        sl, best, tp = e - risk, e, e + 4.3 * risk
        jx, px, tight = n - 1, o[n - 1], False
        for j in range(s, n):
            jx = j
            if l[j] <= sl:
                px = min(sl, o[j]); break
            if h[j] >= tp:
                px = max(tp, o[j]); break
            if j - s >= 120:
                px = o[j]; break
            best = max(best, h[j])
            if mode == 2 and ptop[j] >= x:
                tight = True
            sl = max(sl, best - (1.5 if tight else 3.0) * a[j])
            if mode == 1 and ptop[j] >= x and j + 1 < n:
                jx = j + 1
                px = o[jx]
                break
        sig[k], ex[k] = i, jx
        R[k] = (px - e + e * swap * (tdays[jx] - tdays[s]) / 365.0) / risk
        k += 1
        i = jx
    return sig[:k], ex[:k], R[:k]


def base_fire(S, start=None):
    f = np.isfinite(S.p) & (S.p >= 0.60) & S.ok & ~S.cb
    if start is not None:
        f &= np.asarray(S.g.index >= start)
    return f


def daily_from(S, sig, ex, R, mult=None):
    w = B.weights(S, sig, S.p, True)
    if mult is not None:
        w = w * mult
        w = w / w.mean()
    return S.daily(ex, Z.RISK * R * w)


def judge(S, r, inc, start=None):
    """OOS matched-vol t, discovery matched-vol t, Sharpes."""
    lo = S.days[0] if start is None else start
    d = (r.index >= lo) & (r.index < OOS)
    o = r.index >= OOS
    return dict(t_oos=B.mv_t(r[o], inc[o]), t_disc=B.mv_t(r[d], inc[d]), sr_oos=B.sr(r[o]), inc_oos=B.sr(inc[o]),
                sr_full=B.sr(r[r.index >= lo]), inc_full=B.sr(inc[inc.index >= lo]))


def shifted(arr, s0, k):
    z = arr.copy()
    z[s0:] = np.roll(arr[s0:], int(k))
    return z


def line(name, src, j, pct, extra=""):
    ok = j["t_oos"] >= 1.65 and np.sign(j["t_disc"]) == np.sign(j["t_oos"]) and pct >= 95
    return (f"  {name:<12} {src:<6} OOS {j['sr_oos']:+.2f} vs {j['inc_oos']:+.2f}  t_oos {j['t_oos']:+.2f}  "
            f"t_disc {j['t_disc']:+.2f}  full {j['sr_full']:+.2f}  control pct {pct:3.0f}  {extra}"
            f"{'<- PASS' if ok else ''}"), ok


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    srcs = [B.Src("cme"), B.Src("switch")]
    L = ["ZIGZAG TWO-DETECTOR ROUND (prereg data/v5_runs/zigzag_two_detector/PREREG.md); incumbent = live arm S"]
    passes = []
    for S in srcs:
        S.pt = B.load_top(S)
        S.s0 = int((S.g.index < S.start).sum())
        sig, ex, R = engine_tx(S.o, S.h, S.l, S.a, S.tdays, base_fire(S), S.pt, 9.0, 0, S.spread, S.swap)
        S.inc = daily_from(S, sig, ex, R)
        S.inc_tr = (sig, ex, R)
        ref, _, _ = B.cell_returns(S, S.p, B.INCUMBENT)
        L.append(f"{S.name.upper()}: incumbent Sharpe full {B.sr(S.inc):+.2f} (best_search engine {B.sr(ref):+.2f}), "
                 f"OOS {B.sr(S.inc[S.inc.index >= OOS]):+.2f}, {len(R)} trades")

    # ---------------- Idea 1: P(top) exit / tighten
    L += ["", "IDEA 1: P(top) as an EXIT / TIGHTEN for the long"]
    for mode, nm in ((1, "EXIT"), (2, "TIGHT")):
        for x in (0.60, 0.70, 0.80):
            for S in srcs:
                sig, ex, R = engine_tx(S.o, S.h, S.l, S.a, S.tdays, base_fire(S), S.pt, x, mode, S.spread, S.swap)
                r = daily_from(S, sig, ex, R)
                j = judge(S, r, S.inc)
                ctrl = []
                for k in RNG.integers(500, len(S.o) - S.s0 - 500, N_CTRL):
                    s2, e2, R2 = engine_tx(S.o, S.h, S.l, S.a, S.tdays, base_fire(S), shifted(S.pt, S.s0, k), x, mode,
                                           S.spread, S.swap)
                    ctrl.append(B.sr(daily_from(S, s2, e2, R2)))
                pct = 100 * (np.array(ctrl) < j["sr_full"]).mean()
                s, ok = line(f"{nm}_{x:.2f}", S.name, j, pct, f"trades {len(R)} (base {len(S.inc_tr[2])}) ")
                L.append(s)
                passes.append((f"{nm}_{x:.2f}", S.name, ok))

    # ---------------- Idea 2: the map + ML
    L += ["", "IDEA 2: the P(bottom) x P(top) map (24-bar forward excess over drift, bp)"]
    edges = np.array([0, .2, .4, .5, .6, .7, 1.0001])
    maps = {}
    for S in srcs:
        c = S.g.close.to_numpy()
        fwd = np.full(len(c), np.nan)
        fwd[:-24] = np.log(c[24:] / c[:-24]) * 1e4
        S.fwd = fwd
        for w, m in (("disc", np.asarray(S.g.index < OOS)), ("oos", np.asarray(S.g.index >= OOS))):
            ok = m & S.ok & np.isfinite(S.p) & np.isfinite(S.pt) & np.isfinite(fwd)
            ex_ = fwd[ok] - fwd[ok].mean()
            bi = np.digitize(S.p[ok], edges) - 1
            ti = np.digitize(S.pt[ok], edges) - 1
            df = pd.DataFrame({"b": bi, "t": ti, "x": ex_}).groupby(["b", "t"]).x.agg(["mean", "size"])
            maps[(S.name, w)] = df
    C, W = srcs

    def rep(a, b):
        j = a.join(b, lsuffix="_a", rsuffix="_b", how="inner")
        j = j[(j.size_a >= 200) & (j.size_b >= 200)]
        return j["mean_a"].corr(j["mean_b"], method="spearman"), len(j)

    r1, n1 = rep(maps[("cme", "disc")], maps[("cme", "oos")])
    r2, n2 = rep(maps[("cme", "disc")], maps[("switch", "oos")])
    md = maps[("cme", "disc")]
    md = md[md["size"] >= 200].sort_values("mean", ascending=False)
    lab = lambda b, t: f"Pbot {edges[b]:.1f}-{min(edges[b + 1], 1):.1f} x Ptop {edges[t]:.1f}-{min(edges[t + 1], 1):.1f}"  # noqa: E731
    L.append(f"  replication Spearman: CME disc vs CME OOS {r1:+.2f} ({n1} cells), CME disc vs Switch OOS {r2:+.2f} ({n2} cells)"
             f"  -> ML gate {'OPEN' if r1 > 0.3 and r2 > 0.3 else 'CLOSED'}")
    L.append(f"  {'cell':<34} {'CME disc':>9} {'n':>6} {'CME oos':>8} {'SW oos':>8}")
    for (b, t), r in pd.concat([md.head(4), md.tail(3)]).iterrows():
        oo = maps[("cme", "oos")].reindex([(b, t)])
        so = maps[("switch", "oos")].reindex([(b, t)])
        L.append(f"  {lab(b, t):<34} {r['mean']:>+9.1f} {int(r['size']):>6} {oo['mean'].iloc[0]:>+8.1f} {so['mean'].iloc[0]:>+8.1f}")

    # ML
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    def feats(S):
        pb, pt = pd.Series(S.p), pd.Series(S.pt)
        return np.column_stack([pb, pt, pb - pb.shift(3), pt - pt.shift(3), pb * pt])

    for S in srcs:
        S.X = feats(S)
        S.fin = np.isfinite(S.X).all(axis=1) & np.isfinite(S.fwd) & S.ok
    tr = C.fin & np.asarray(C.g.index < OOS - pd.Timedelta(hours=30))
    y_tr = C.fwd[tr] > C.fwd[tr].mean()
    models = {"logreg": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
              "hgb": HistGradientBoostingClassifier(max_iter=200, max_leaf_nodes=15, learning_rate=0.05, random_state=0)}
    aucs = {}
    for nm, mdl in models.items():
        mdl.fit(C.X[tr], y_tr)
        row = {"disc_in": roc_auc_score(y_tr, mdl.predict_proba(C.X[tr])[:, 1])}
        for S in srcs:
            te = S.fin & np.asarray(S.g.index >= OOS)
            yt = S.fwd[te] > S.fwd[te].mean()
            row[S.name] = roc_auc_score(yt, mdl.predict_proba(S.X[te])[:, 1])
            row[S.name + "_pbot"] = roc_auc_score(yt, S.p[te])      # the bottom detector alone, same target
        aucs[nm] = row
        L.append(f"  ML {nm:<6}: AUC in-sample {row['disc_in']:.4f}; OOS CME {row['cme']:.4f}, Switch {row['switch']:.4f} "
                 f"(P(bottom) alone on the same target: CME {row['cme_pbot']:.4f}, Switch {row['switch_pbot']:.4f})")
    # ML trading cell: model with the better in-sample-honest choice = higher CME OOS? No: prereg says CME-disc AUC.
    best = max(aucs, key=lambda k: aucs[k]["disc_in"])
    mdl = models[best]
    discm = C.fin & np.asarray(C.g.index < OOS)
    rate = (base_fire(C) & discm).sum() / discm.sum()
    q = np.quantile(mdl.predict_proba(C.X[discm])[:, 1], 1 - rate)
    for S in srcs:
        sc = np.full(len(S.o), np.nan)
        m = np.isfinite(S.X).all(axis=1)
        sc[m] = mdl.predict_proba(S.X[m])[:, 1]
        f = np.isfinite(sc) & (sc >= q) & S.ok & ~S.cb
        sig, ex, R = engine_tx(S.o, S.h, S.l, S.a, S.tdays, f, S.pt, 9.0, 0, S.spread, S.swap)
        r = daily_from(S, sig, ex, R)
        j = judge(S, r, S.inc)
        ctrl = []
        for k in RNG.integers(500, len(S.o) - S.s0 - 500, N_CTRL):
            fz = np.isfinite(sc) & (shifted(sc, S.s0, k) >= q) & S.ok & ~S.cb
            s2, e2, R2 = engine_tx(S.o, S.h, S.l, S.a, S.tdays, fz, S.pt, 9.0, 0, S.spread, S.swap)
            ctrl.append(B.sr(daily_from(S, s2, e2, R2)))
        pct = 100 * (np.array(ctrl) < j["sr_full"]).mean()
        s, ok = line(f"ML_{best}", S.name, j, pct, f"trades {len(R)} ")
        L.append(s)
        passes.append((f"ML_{best}", S.name, ok))

    # ---------------- Ideas 3-5: sizing dials on the incumbent's trades
    L += ["", "IDEAS 3-5: half size on a condition (same trades; control = same number halved at random)"]

    def sizing(name, S, half, start=None):
        sig, ex, R = S.inc_tr
        keep = np.ones(len(sig), bool) if start is None else np.asarray(S.g.index[sig] >= start)
        sig, ex, R, half = sig[keep], ex[keep], R[keep], half[keep]
        mult = np.where(half, 0.5, 1.0)
        r = daily_from(S, sig, ex, R, mult)
        inc = daily_from(S, sig, ex, R)
        j = judge(S, r, inc, start)
        ctrl = []
        for _ in range(N_CTRL):
            hz = np.zeros(len(sig), bool)
            hz[RNG.choice(len(sig), int(half.sum()), replace=False)] = True
            x = daily_from(S, sig, ex, R, np.where(hz, 0.5, 1.0))
            ctrl.append(B.sr(x[x.index >= (start or S.days[0])]))
        pct = 100 * (np.array(ctrl) < j["sr_full"]).mean()
        s, ok = line(name, S.name, j, pct, f"halved {half.mean():.0%} ")
        L.append(s)
        passes.append((name, S.name, ok))

    for S in srcs:
        sig = S.inc_tr[0]
        for x in (0.50, 0.60):
            sizing(f"I3_top{x:.2f}", S, np.nan_to_num(S.pt[sig]) >= x)
        pb, pt = S.p, S.pt
        conf = (pb[sig] > pb[np.maximum(sig - 3, 0)]) & (pt[sig] < pt[np.maximum(sig - 3, 0)])
        sizing("I4_confirm", S, ~conf)
    si = pd.read_csv(ROOT / "data/v5_runs/zigzag_panel/probs.csv.gz", parse_dates=["time"], index_col="time")["SI"]
    si6 = si.rolling(6, min_periods=1).max().reindex(C.g.index).to_numpy()
    sig = C.inc_tr[0]
    sizing("I5_silver", C, np.isfinite(si6[sig]) & (si6[sig] < 0.60), start=pd.Timestamp("2018-01-01"))

    # ---------------- Idea 6: bear-regime top shorts added to the long
    L += ["", "IDEA 6: top shorts only in a bear regime (close < 200d SMA and 50d EMA falling), added to the long"]
    for S in srcs:
        d = S.g.close.resample("D").last().dropna()
        bear_d = ((d < d.rolling(200).mean()) & (d.ewm(span=50).mean() < d.ewm(span=50).mean().shift(5))).shift(1)
        bear = bear_d.reindex(S.g.index.normalize()).fillna(False).to_numpy().astype(bool)
        fl = base_fire(S)

        def ls(pt):
            fs = np.isfinite(pt) & (pt >= 0.60) & S.ok & bear
            sg, e_, sd, R_ = B.ls_engine(S.o, S.h, S.l, S.a, S.tdays, fl, fs, 3.0, 4.3, 120, 3.0, 4.3, 120, S.spread, S.swap)
            w = np.ones(len(R_))
            lm = sd > 0
            w[lm] = B.weights(S, sg[lm], S.p, True)
            return S.daily(e_, Z.RISK * R_ * w), (~lm).mean()

        r, shr = ls(S.pt)
        j = judge(S, r, S.inc)
        ctrl = [B.sr(ls(shifted(S.pt, S.s0, k))[0]) for k in RNG.integers(500, len(S.o) - S.s0 - 500, N_CTRL)]
        pct = 100 * (np.array(ctrl) < j["sr_full"]).mean()
        s, ok = line("I6_bearshort", S.name, j, pct, f"shorts {shr:.0%} of trades, bear {bear[S.ok].mean():.0%} of bars ")
        L.append(s)
        passes.append(("I6_bearshort", S.name, ok))

    P = pd.DataFrame(passes, columns=["cell", "src", "ok"]).pivot(index="cell", columns="src", values="ok")
    both = P.index[P.fillna(False).all(axis=1) & P.notna().all(axis=1)].tolist()
    one = P.index[P.fillna(False).any(axis=1)].tolist()
    L += ["", f"VERDICT: pass in both sources: {both or 'none'}; pass in one source (LEAD at most): "
          f"{[c for c in one if c not in both] or 'none'}"]
    txt = "\n".join(L)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
