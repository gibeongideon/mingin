#!/usr/bin/env python3
"""§3fq: the live gold ML scalper, frozen, on 24 non-gold OANDA M5 instruments. PREREG data/v5_runs/scalp_panel/PREREG.md
    .venv/bin/python scripts/v5_scalp_panel.py [--holdout]
"""
from __future__ import annotations
import sys, gc, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_scalp_detector import _et, atr15, first_touch_long, ml_features, run_detector, run_pool  # noqa: E402
from src.evaluation.controls import family_p  # noqa: E402

OUT = ROOT / "data/v5_runs/scalp_panel"
BM, H = 5, 240 // 5
SEL_END, HO = "2025-11-13", "2025-11-14"
MAP = dict(XAGUSD="XAGUSDs", XAUEUR="XAUEURs", BCOUSD="BRENTs", WTICOUSD="WTIs", NAS100USD="USTECs", SPX500USD="US500s",
           US30USD="US30s", US2000USD="US2000s", DE30EUR="DE40s", UK100GBP="UK100s", JP225USD="JPN225s",
           AU200AUD="AUS200s", BTCUSD="BTCUSDs", **{k: k + "s" for k in "EURUSD GBPUSD USDJPY AUDUSD NZDUSD USDCAD USDCHF EURGBP EURJPY GBPJPY AUDJPY".split()})


def wf_p(name, d, a):
    f = OUT / f"p_{name}.npy"
    if f.exists() and len(np.load(f)) == len(d):
        return np.load(f)
    from sklearn.ensemble import HistGradientBoostingClassifier
    X = ml_features(d, BM, a).astype(np.float32)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    y = first_touch_long(o, h, l, c, a, 1.0, 1.0, H)
    ok = np.isfinite(X).all(axis=1) & (y >= 0)
    yrs = d.index.year.to_numpy()
    p = np.full(len(d), np.nan, np.float32)
    for yr in range(2012, yrs.max() + 1):
        tr = ok & (yrs < yr)
        tr[max(0, np.searchsorted(d.index, pd.Timestamp(f"{yr}-01-01")) - H - 1):] = False
        te = np.isfinite(X).all(axis=1) & (yrs == yr)
        if tr.sum() < 20000 or not te.any():
            continue
        idx = np.flatnonzero(tr)[::5]
        clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_depth=4, random_state=0).fit(X[idx], y[idx])
        p[te] = clf.predict_proba(X[te])[:, 1]
    np.save(f, p)
    return p


def run(name, cost_bp):
    d = pd.read_parquet(ROOT / f"data/oanda_hf/5/{name}.parquet")
    d.index = _et(pd.to_datetime(d.time, unit="s"))
    d = d[["open", "high", "low", "close"]].astype(float)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    d = d[d.index >= "2005-01-01"]
    a = atr15(d)
    p = wf_p(name, d, a).astype(float)
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    prev = np.roll(p, 1)
    fire = ((p > 0.60) & (prev <= 0.60) & np.isfinite(p) & np.isfinite(prev)).astype(np.int8)
    fire[~np.isfinite(a)] = 0
    ts, _, g, hit = run_detector(o, h, l, c, a, fire, 2.0, 4.0, H, 0.0)
    rng = np.random.default_rng(7)
    valid = np.flatnonzero(np.isfinite(a[:-H - 2]) & (a[:-H - 2] > 0) & np.isfinite(p[:-H - 2]))
    st = np.sort(rng.choice(valid, min(40000, len(valid)), replace=False))
    rp, _ = run_pool(o, h, l, c, a, st, 1, 2.0, 4.0, H, 0.0)
    ry = pd.Series(rp, index=d.index[st].year).groupby(level=0).mean()
    t = d.index[ts]
    df = pd.DataFrame(dict(t=t, gross=g, hit=hit, rnd=ry.reindex(t.year).to_numpy()))
    df["net"] = df.gross - cost_bp
    del d, p, a, o, h, l, c; gc.collect()
    return df


def tt(s):
    return s.mean() / s.std() * np.sqrt(len(s)) if len(s) > 2 and s.std() > 0 else np.nan


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ho = "--holdout" in sys.argv
    cen = pd.read_csv(ROOT / "data/v5_runs/symbol_census/switch_census.csv").set_index("name").spread_bp
    L = []; say = lambda s="": (print(s, flush=True), L.append(s))  # noqa: E731
    say(f"§3fq SCALPER PANEL  OANDA M5, live model frozen, LONG thr0.60 TP2A/SL4A/240m; selection 2012..{SEL_END}")
    say(f"{'inst':<10} {'cost':>5} {'n':>6} {'gross':>7} {'net':>7} {'net t':>6} {'exc':>6} {'exc t':>6} {'H1 net':>7} {'H2 net':>7} {'hit%':>5}" + (f" | {'HO n':>5} {'HO net':>7} {'HO t':>6}" if ho else ""))
    G, K, rows = {}, {}, {}
    for name in ["XAUUSD"] + list(MAP):
        cost = 0.34 / 3600 * 1e4 if name == "XAUUSD" else float(cen[MAP[name]])
        df = run(name, cost)
        s = df[(df.t >= "2012-01-01") & (df.t <= SEL_END + " 23:59")]
        h1, h2 = s[s.t < "2019-01-01"], s[s.t >= "2019-01-01"]
        exc = s.gross - s.rnd
        line = (f"{name:<10} {cost:>5.2f} {len(s):>6} {s.gross.mean():>+7.2f} {s.net.mean():>+7.2f} {tt(s.net):>+6.2f} "
                f"{exc.mean():>+6.2f} {tt(exc):>+6.2f} {h1.net.mean():>+7.2f} {h2.net.mean():>+7.2f} {100*s.hit.mean():>5.1f}")
        r = dict(n=len(s), net=s.net.mean(), exc_t=tt(exc), h1=h1.net.mean(), h2=h2.net.mean())
        if ho:
            x = df[df.t >= HO]
            line += f" | {len(x):>5} {x.net.mean():>+7.2f} {tt(x.net):>+6.2f}"
            r["ho"] = x.net.mean()
        say(line + ("   (reference)" if name == "XAUUSD" else ""))
        df.to_parquet(OUT / f"trades_{name}.parquet")
        if name != "XAUUSD":
            day = s.t.dt.normalize()
            G[name] = s.gross.groupby(day).sum(); K[name] = (s.gross * 0 + cost).groupby(day).sum()
            rows[name] = r
    Gd = pd.DataFrame(G).fillna(0.0); Kd = pd.DataFrame(K).reindex(Gd.index).fillna(0.0)[Gd.columns]
    fam = family_p(Gd, Kd)
    say(f"\nFAMILY (24 inst, selection, daily, gross null / net stat): best {fam['best']} net t {fam['t_net']:+.2f} p {fam['p']:.3f} null95 {fam['null95']:.2f}")
    surv = [k for k, r in rows.items()
            if (fam["p"] <= 0.05 or fam["t_net_all"][k] >= fam["null95"]) and r["net"] > 0 and r["exc_t"] >= 2 and r["h1"] > 0 and r["h2"] > 0
            and (not ho or r.get("ho", -1) > 0)]
    say(f"SURVIVORS ({'incl. holdout' if ho else 'selection only, holdout CLOSED'}): {surv or 'none'}")
    (OUT / ("report_holdout.txt" if ho else "report.txt")).write_text("\n".join(L) + "\n")
    if ho:
        with open(OUT / "HOLDOUT_LOG", "a") as f:
            f.write(f"{pd.Timestamp.utcnow():%FT%TZ} holdout opened once; survivors {surv}\n")


if __name__ == "__main__":
    main()
