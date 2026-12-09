#!/usr/bin/env python3
"""Combined scalper (§3fk): scalper p + ZigZag P(bottom) + matched trade label, and a TRAILING-exit family.
PREREG: data/v5_runs/scalp_combo/PREREG.md.

    .venv/bin/python scripts/v5_scalp_combo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from scripts.v5_scalp_detector import HOLD_MIN, atr15, first_touch_long, load, ml_features, run_detector, run_pool  # noqa: E402
from scripts.v5_scalp_trail import replay, replay_be  # noqa: E402
from scripts.v5_xau_turning_ml import atr as h_atr, features as h_features, label_near, zigzag_swings  # noqa: E402
from src.evaluation.controls import family_p  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "scalp_combo"
PV2 = ROOT / "data" / "v5_runs" / "scalp_v2" / "p.npy"
TA, TB = 2.0, 4.0
GOAT, RAW = 0.34, 0.19
SEL, CONF = ("2012-01-01", "2022-12-31"), ("2023-01-01", "2026-12-31")


def p_bottom_m1(d: pd.DataFrame) -> np.ndarray:
    f = OUT / "pbottom_m1.npy"
    if f.exists() and len(np.load(f)) == len(d):
        return np.load(f)
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: PLC0415
    g = d.resample("1h", label="left", closed="left")
    H = pd.DataFrame(dict(open=g.open.first(), high=g.high.max(), low=g.low.min(), close=g.close.last())).dropna()
    F = h_features(H).drop(columns=["hour"])
    _, buys = zigzag_swings(H, 5, 1.5 * h_atr(H))
    y = label_near(np.asarray(buys, int), len(H), 3)
    ok = F.notna().all(axis=1).to_numpy()
    yrs = H.index.year.to_numpy()
    pb = np.full(len(H), np.nan)
    for yr in range(2009, yrs.max() + 1):           # from 2009 so the stacked model has P(bottom) history
        cut = np.searchsorted(H.index, pd.Timestamp(f"{yr}-01-01")) - 200
        tr = np.zeros(len(H), bool)
        tr[max(0, cut - 20000):cut] = True
        tr &= ok
        te = ok & (yrs == yr)
        if tr.sum() < 4000:
            continue
        clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=0)
        clf.fit(F.to_numpy()[tr], y[tr])
        pb[te] = clf.predict_proba(F.to_numpy()[te])[:, 1]
        print(f"  P(bottom) refit {yr}: {tr.sum():,} H1 rows, base rate {y[tr].mean():.3f}", flush=True)
    s = pd.Series(pb, index=H.index + pd.Timedelta(hours=1))   # usable only once the H1 bar has closed
    out = s.reindex(d.index, method="ffill").to_numpy()
    np.save(f, out)
    return out


def wf_model(d, a, X, y, tag):
    f = OUT / f"p_{tag}.npy"
    if f.exists() and len(np.load(f)) == len(d):
        return np.load(f)
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: PLC0415
    ok = np.isfinite(X).all(axis=1) & (y >= 0)
    yrs = d.index.year.to_numpy()
    p = np.full(len(d), np.nan)
    for yr in range(2012, yrs.max() + 1):
        tr = ok & (yrs < yr)
        tr[np.searchsorted(d.index, pd.Timestamp(f"{yr}-01-01")) - HOLD_MIN - 1:] = False
        te = np.isfinite(X).all(axis=1) & (yrs == yr)
        idx = np.flatnonzero(tr)[::5]
        if len(idx) < 20000:
            print(f"  {tag} {yr}: too few training rows ({len(idx)}), skipped", flush=True)
            continue
        clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_depth=4, random_state=0).fit(X[idx], y[idx])
        p[te] = clf.predict_proba(X[te])[:, 1]
        print(f"  {tag} refit {yr}: {len(idx):,} rows", flush=True)
    np.save(f, p)
    return p


def cross(p, thr, a):
    prev = np.roll(p, 1)
    f = ((p > thr) & (prev <= thr) & np.isfinite(p) & np.isfinite(prev)).astype(np.int8)
    f[~np.isfinite(a)] = 0
    return f


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 1 and x.std() > 0 else np.nan


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    L = []
    say = lambda s="": (print(s, flush=True), L.append(s))  # noqa: E731
    d, _ = load("oanda_xau_m1")
    a = atr15(d)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    idx = d.index
    p0 = np.load(PV2)
    assert len(p0) == len(d), "run scripts/v5_scalp_v2.py first"
    pb = p_bottom_m1(d)
    X = ml_features(d, 1, a)
    Xs = np.column_stack([X, pb])
    y1 = first_touch_long(o, h, l, c, a, 1.0, 1.0, HOLD_MIN)
    y24 = first_touch_long(o, h, l, c, a, TA, TB, HOLD_MIN)
    p_stack = wf_model(d, a, Xs, y1, "stack")
    p_match = wf_model(d, a, X, y24, "match")
    p_both = wf_model(d, a, Xs, y24, "both")

    rng = np.random.default_rng(7)
    valid = np.flatnonzero(np.isfinite(a[:-HOLD_MIN - 2]) & (a[:-HOLD_MIN - 2] > 0) & np.isfinite(p0[:-HOLD_MIN - 2]))
    st = np.sort(rng.choice(valid, 60000, replace=False))
    rp, _ = run_pool(o, h, l, c, a, st, 1, TA, TB, HOLD_MIN, 0.0)
    ry = pd.Series(rp, index=idx[st].year).groupby(level=0).mean()

    def run(fire):
        ts, _, g, hit = run_detector(o, h, l, c, a, fire, TA, TB, HOLD_MIN, 0.0)
        return pd.DataFrame(dict(ti=ts, t=idx[ts], gross=g, entry=o[ts + 1], rnd=ry.reindex(idx[ts].year).to_numpy()))

    def thr_matching(p, n_target):
        sel = (idx >= SEL[0]) & (idx <= SEL[1] + " 23:59")
        lo, hi = 0.3, 0.95
        for _ in range(30):
            m = (lo + hi) / 2
            n = len(run(np.where(sel, cross(p, m, a), 0).astype(np.int8)))
            lo, hi = (m, hi) if n > n_target else (lo, m)
        return (lo + hi) / 2

    T = {"C0 LIVE": run(cross(p0, 0.60, a))}
    n0 = int(((T["C0 LIVE"].t >= SEL[0]) & (T["C0 LIVE"].t <= SEL[1] + " 23:59")).sum())
    g = T["C0 LIVE"]
    pbt = pb[g.ti.to_numpy()]
    T["C1 GATE P(bottom)>=0.5"] = g[pbt >= 0.5].reset_index(drop=True)
    T["C2 STACK"] = run(cross(p_stack, 0.60, a))
    th3 = thr_matching(p_match, n0)
    T[f"C3 MATCHED LABEL (thr {th3:.3f})"] = run(cross(p_match, th3, a))
    th4 = thr_matching(p_both, n0)
    T[f"C4 STACK+MATCHED (thr {th4:.3f})"] = run(cross(p_both, th4, a))

    def win(df, cost, w):
        x = df[(df.t >= w[0]) & (df.t <= w[1] + " 23:59")]
        return x, x.gross - cost / x.entry * 1e4, x.gross - x.rnd

    say(f"COMBINED SCALPER  OANDA M1 {idx[0]:%Y-%m-%d}..{idx[-1]:%Y-%m-%d}  LONG TP2A/SL4A/240m")
    say(f"  P(bottom) at C0 fires, by tercile (diagnostic): " + "  ".join(
        f"{lab} {((g.gross - GOAT / g.entry * 1e4)[m]).mean():+.2f}bp (n {int(m.sum())})"
        for lab, m in (("low", pbt < np.nanquantile(pbt, 1 / 3)),
                       ("mid", (pbt >= np.nanquantile(pbt, 1 / 3)) & (pbt < np.nanquantile(pbt, 2 / 3))),
                       ("high", pbt >= np.nanquantile(pbt, 2 / 3)))))
    say(f"\n  {'cell':<34} {'sel n':>6} {'sel bp':>7} {'sel t':>6} | {'conf n':>6} {'conf bp':>8} {'conf t':>6} "
        f"{'exc t':>6} | {'raw conf':>8} | {'2026':>6}")
    res = {}
    for k, df in T.items():
        xs, ns, _ = win(df, GOAT, SEL)
        xc, nc, ec = win(df, GOAT, CONF)
        _, rc, _ = win(df, RAW, CONF)
        _, n6, _ = win(df, GOAT, ("2026-01-01", "2026-12-31"))
        res[k] = (ns.mean(), nc.mean(), tstat(ec))
        say(f"  {k:<34} {len(ns):>6} {ns.mean():>+7.2f} {tstat(ns):>+6.2f} | {len(nc):>6} {nc.mean():>+8.2f} {tstat(nc):>+6.2f} "
            f"{tstat(ec):>+6.2f} | {rc.mean():>+8.2f} | {n6.mean():>+6.2f}")
    # random-drop control for the gate (confirmation window)
    keep = int((pbt >= 0.5).sum())
    gc = g.assign(net=g.gross - GOAT / g.entry * 1e4)
    obs = T["C1 GATE P(bottom)>=0.5"]
    obs_c = (obs.gross - GOAT / obs.entry * 1e4)[obs.t >= CONF[0]].mean()
    rr = np.random.default_rng(3)
    draws = []
    for _ in range(1000):
        s = gc.iloc[np.sort(rr.choice(len(gc), keep, replace=False))]
        draws.append(s.net[s.t >= CONF[0]].mean())
    say(f"  C1 random-drop control (same count {keep}/{len(gc)}): gate conf {obs_c:+.2f}bp at pctile "
        f"{100 * (np.array(draws) < obs_c).mean():.0f}")
    D = {}
    base_d = (g.gross - g.rnd)[g.t >= CONF[0]].groupby(g.t[g.t >= CONF[0]].dt.normalize()).sum()
    for k, df in T.items():
        if k.startswith("C0"):
            continue
        x = df[df.t >= CONF[0]]
        D[k] = (x.gross - x.rnd).groupby(x.t.dt.normalize()).sum()
    Dm = pd.DataFrame(D).fillna(0.0).sub(base_d.reindex(pd.DataFrame(D).index).fillna(0.0), axis=0)
    fam = family_p(Dm)
    say(f"  FAMILY (C1-C4 daily excess vs C0, confirmation): best {fam['best']} t {fam['t_net']:+.2f} p {fam['p']:.3f}")
    live = res["C0 LIVE"]
    passed = [k for k, v in res.items() if not k.startswith("C0") and v[0] > live[0] and v[1] > live[1] and v[2] >= 2]
    say(f"  cells beating C0 in BOTH windows with excess t>=2: {passed or 'none'}")

    # ---------------- trailing exits on the LIVE entry set (event set fixed, RANK 14)
    ts = g.ti.to_numpy().astype(np.int64)
    entry = g.entry.to_numpy()
    sel_m = ((g.t >= SEL[0]) & (g.t <= SEL[1] + " 23:59")).to_numpy()
    conf_m = (g.t >= CONF[0]).to_numpy()
    say(f"\n  TRAILING EXITS on the live scalper's {len(ts)} entries (fixed event set; Goat cost; pessimistic same-minute)")
    say(f"  {'exit':<34} {'sel bp':>7} {'conf bp':>8} {'conf t vs ctl':>13} {'win%':>5}")
    ctl = replay(o, h, l, c, a, ts, 0.0, True, HOLD_MIN, 0.0) - GOAT / entry * 1e4
    rows = [("CONTROL TP2A/SL4A", ctl)]
    for k in (1.0, 2.0, 3.0, 4.0):
        for tp in (True, False):
            rows.append((f"trail {k:g}A {'+TP2A' if tp else 'no TP'}", replay(o, h, l, c, a, ts, k, tp, HOLD_MIN, 0.0) - GOAT / entry * 1e4))
    for gg in (0.5, 1.0):
        for k in (1.0, 2.0):
            rows.append((f"BE at +{gg:g}A then trail {k:g}A +TP", replay_be(o, h, l, c, a, ts, gg, k, True, HOLD_MIN, 0.0) - GOAT / entry * 1e4))
    best = []
    for lab, x in rows:
        dlt = x[conf_m] - ctl[conf_m]
        say(f"  {lab:<34} {x[sel_m].mean():>+7.2f} {x[conf_m].mean():>+8.2f} {tstat(dlt) if lab != 'CONTROL TP2A/SL4A' else float('nan'):>+13.2f} "
            f"{100 * (x[conf_m] > 0).mean():>5.0f}")
        if lab != "CONTROL TP2A/SL4A" and x[sel_m].mean() > ctl[sel_m].mean() and x[conf_m].mean() > ctl[conf_m].mean():
            best.append(lab)
    say(f"  trails beating the fixed exit in BOTH windows: {best or 'none -> keep TP2A/SL4A'}")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
