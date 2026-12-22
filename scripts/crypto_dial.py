#!/usr/bin/env python3
"""Crypto sizing dial: pooled HistGB on 5 coins -> weekly dial on the book's BTC sleeve.
PREREG data/v5_runs/crypto_dial/PREREG.md.   python scripts/crypto_dial.py -> report.txt
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("XAU_H4_CSV", str(ROOT / "data/v5_runs/live_parity/vps/bookdata/XAUUSDs_H4_switch3.csv"))
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import scripts.v5_basket_challenge as B  # noqa: E402
B.ROOT = str(ROOT / "data/v5_runs/live_parity/vps/bookdata")   # fresh BTC D1 (to 2026-12-22)

OUT = ROOT / "data/v5_runs/crypto_dial"
BTC_FILE = ROOT / "data/v5_runs/live_parity/vps/bookdata/data/BTC_D1_long.csv"
COINS = ["BTC", "ETH", "LTC", "SOL", "AVA"]
YEARS = range(2019, 2027)
CARRY = 0.15
ND = 200
L: list[str] = []


def out(s=""):
    print(s, flush=True); L.append(s)


def load(c):
    f = BTC_FILE if c == "BTC" else ROOT / f"data/{c}_D1_long.csv"
    d = pd.read_csv(f, parse_dates=["time"], index_col="time").sort_index()
    return d[~d.index.duplicated(keep="last")]


def feats(c, d):
    px = d["close"]; lr = np.log(px).diff()
    vol = lr.ewm(span=60, min_periods=30).std()
    F = pd.DataFrame(index=d.index)
    for k in (1, 3, 7, 14, 30, 60, 120):
        F[f"r{k}"] = np.log(px / px.shift(k)) / (vol * np.sqrt(k))
    for f, s in ((8, 32), (16, 64), (32, 128), (64, 256)):
        F[f"ew{f}"] = (px.ewm(span=f).mean() - px.ewm(span=s).mean()) / (px * vol)
    for n in (20, 55, 120):
        lo, hi = px.rolling(n).min(), px.rolling(n).max()
        F[f"rp{n}"] = (px - lo) / (hi - lo) - 0.5
    F["dd365"] = px / px.rolling(365, min_periods=120).max() - 1
    F["vr"] = lr.rolling(20).std() / lr.rolling(120).std()
    F["wd"] = d.index.dayofweek
    F["y"] = (np.log(px.shift(-7) / px) / (vol * np.sqrt(7))).clip(-3, 3)
    F["coin"] = c
    return F


def ann_sr(x, k=365):
    x = np.asarray(x); return float(x.mean() / x.std() * np.sqrt(k))


def mv_t(v, b):
    d = v * (b.std() / v.std()) - b
    return float(d.mean() / d.std() * np.sqrt(len(d)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = {c: load(c) for c in COINS}
    P = pd.concat([feats(c, raw[c]) for c in COINS])
    P["btc30"] = P.index.map(P[P.coin == "BTC"]["r30"].to_dict())
    P["xs30"] = P["r30"] - P.groupby(level=0)["r30"].transform("mean")
    X = [c for c in P.columns if c not in ("y", "coin")]
    P = P.replace([np.inf, -np.inf], np.nan).dropna(subset=X)
    out("=" * 100)
    out(f"CRYPTO SIZING DIAL (pooled HistGB, 5 coins), walk-forward {YEARS[0]}..{YEARS[-1]}; features {len(X)}")
    out("  panel: " + ", ".join(f"{c} {P[P.coin == c].index.min():%Y-%m}..{P[P.coin == c].index.max():%Y-%m}" for c in COINS))

    preds = {k: pd.Series(dtype=float) for k in ("hgb", "ridge", "hgb_btconly")}
    sdtr = {k: {} for k in preds}
    allc = []
    for yr in YEARS:
        t0 = pd.Timestamp(f"{yr}-01-01")
        tr = P[(P.index <= t0 - pd.Timedelta(days=8)) & P.y.notna()]
        te = P[(P.index >= t0) & (P.index < pd.Timestamp(f"{yr + 1}-01-01"))]
        models = {"hgb": (HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=300,
                                                         min_samples_leaf=200, l2_regularization=1.0, random_state=0), tr),
                  "ridge": (make_pipeline(StandardScaler(), Ridge(alpha=10.0)), tr),
                  "hgb_btconly": (HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=300,
                                                                min_samples_leaf=200, l2_regularization=1.0, random_state=0),
                                  tr[tr.coin == "BTC"])}
        for k, (m, d) in models.items():
            m.fit(d[X], d.y)
            sdtr[k][yr] = float(np.std(m.predict(d[X])))
            pr = pd.Series(m.predict(te[X]), index=te.index)
            if k == "hgb":
                tmp = te[["coin", "y"]].copy(); tmp["p"] = pr.values; allc.append(tmp)
            preds[k] = pd.concat([preds[k], pr[(te.coin == "BTC").values]])
        out(f"  {yr}: train {len(tr):,} rows (BTC {int((tr.coin == 'BTC').sum()):,}), test BTC {int((te.coin == 'BTC').sum())}")

    # ---- 1. IC on BTC, non-overlapping weekly (Sundays)
    yb = P[P.coin == "BTC"]["y"]
    out("\n  1. OOS IC on BTC (Spearman, Sunday decisions = non-overlapping 7-day targets)")
    for k in preds:
        s = preds[k]; s = s[s.index.dayofweek == 6]
        yy = yb.reindex(s.index); m = yy.notna()
        ic = spearmanr(s[m], yy[m])[0]; nobs = int(m.sum())
        t = ic * np.sqrt(nobs - 2) / np.sqrt(1 - ic ** 2)
        per = " ".join(f"{y}:{spearmanr(s[m][s[m].index.year == y], yy[m][yy[m].index.year == y])[0]:+.2f}" for y in YEARS
                       if (s[m].index.year == y).sum() > 10)
        out(f"     {k:<12} IC {ic:+.4f}  t {t:+.2f}  n {nobs}   by year {per}")
    A = pd.concat(allc); A = A[A.y.notna() & (A.index.dayofweek == 6)]
    out("     pooled all-coin IC (hgb): " + " ".join(f"{c} {spearmanr(g.p, g.y)[0]:+.3f}" for c, g in A.groupby("coin")))

    # ---- 2. BTC sleeve, calendar days incl. weekends
    d = raw["BTC"]
    lp, _ = B._load_asset("BTC")
    px = d["close"]; ret = px.pct_change().fillna(0.0)
    cf = (d["spread"].clip(lower=d["spread"].median()) / px)
    pos = lp.reindex(d.index).fillna(0.0)                 # decided at close t, earns ret t+1

    def dial_series(pr, k):
        s = pr[pr.index.dayofweek == 6]
        z = pd.Series([v / sdtr[k][t.year] if sdtr[k][t.year] > 0 else 0.0 for t, v in s.items()], index=s.index)
        return 1 + 0.5 * z.clip(-1, 1)

    def sleeve(dw):
        """dw: Sunday-indexed dial; applied to positions decided from that Sunday close through Saturday."""
        dd = dw.reindex(d.index).ffill().fillna(1.0)
        P_ = pos * dd
        net = P_.shift(1) * ret - P_.diff().abs() * cf - P_.shift(1).abs() * CARRY / 365
        return net.fillna(0.0)

    w0 = pd.Timestamp(f"{YEARS[0]}-01-01")
    base = sleeve(pd.Series(dtype=float)).loc[w0:]
    out(f"\n  2. BTC sleeve {w0:%Y-%m-%d}..{d.index[-1]:%Y-%m-%d}, calendar days incl. weekends (Sharpe x sqrt365)")
    out(f"     undialled: Sharpe {ann_sr(base):+.3f}  | weekday-only P&L Sharpe {ann_sr(base[base.index.dayofweek < 5]):+.3f}"
        f"  | weekend P&L total {100 * base[base.index.dayofweek >= 5].sum():+.2f}% vs weekday {100 * base[base.index.dayofweek < 5].sum():+.2f}%"
        f"  (book backtest DROPS the weekend part)")
    res = {}
    for k in preds:
        dw = dial_series(preds[k], k)
        v = sleeve(dw).loc[w0:]
        rng = np.random.default_rng(7)
        ctrl = []
        for _ in range(ND):
            sh = pd.Series(rng.permutation(dw.values), index=dw.index)
            ctrl.append(ann_sr(sleeve(sh).loc[w0:]))
        pct = float((np.array(ctrl) < ann_sr(v)).mean() * 100)
        res[k] = v
        out(f"     {k:<12} dialled Sharpe {ann_sr(v):+.3f} (d {ann_sr(v) - ann_sr(base):+.3f})  matched-vol t {mv_t(v, base):+.2f}"
            f"  random-shuffle pct {pct:.0f}  mean dial {dw.mean():.3f}  2024+ {ann_sr(v.loc['2024':]):+.2f} vs {ann_sr(base.loc['2024':]):+.2f}")

    # ---- 4. book A + NAS + REV_B (weekend BTC P&L folded into Monday)
    def wkday(s):
        s = s.copy(); idx = s.index
        s.index = idx + pd.to_timedelta(np.where(idx.dayofweek == 5, 2, np.where(idx.dayofweek == 6, 1, 0)), unit="D")
        return s.groupby(level=0).sum()
    lx, xn = B._load_asset("XAUCHAMP")
    live = pd.read_csv(ROOT / "data/v5_runs/dts/combine/sleeves_daily.csv", index_col=0, parse_dates=True)
    r3 = pd.read_csv(ROOT / "data/v5_runs/reversal15/round3_daily.csv", index_col=0, parse_dates=True)
    end = min(live.index.max(), r3.index.max())
    Dd = pd.DataFrame({"XAU": xn, "BTC0": wkday(base)}).loc[w0:end]
    for k in res:
        Dd[k] = wkday(res[k]).reindex(Dd.index)
    Dd = Dd.join(live[["NAS"]]).join(r3[["REV_B"]]).fillna(0.0)
    Dd = Dd[Dd.index.dayofweek < 5]
    sd = {c: Dd[c].std() for c in ("XAU", "BTC0", "NAS", "REV_B")}
    Aa = 0.5 * (Dd.XAU / sd["XAU"] + Dd.BTC0 / sd["BTC0"]); sdA = Aa.std()

    def book(bcol):
        a = 0.5 * (Dd.XAU / sd["XAU"] + Dd[bcol] / sd["BTC0"]) / sdA
        return (a + Dd.NAS / sd["NAS"] + Dd.REV_B / sd["REV_B"]) / 3
    b0 = book("BTC0")
    out(f"\n  4. Book A+NAS+REV_B {w0:%Y-%m}..{end:%Y-%m-%d} (BTC weekends folded into Monday): base Sharpe {ann_sr(b0, 252):+.3f},"
        f" 2024+ {ann_sr(b0.loc['2024':], 252):+.3f}")
    for k in res:
        bk = book(k)
        out(f"     {k:<12} Sharpe {ann_sr(bk, 252):+.3f} (d {ann_sr(bk, 252) - ann_sr(b0, 252):+.3f})  2024+ {ann_sr(bk.loc['2024':], 252):+.3f}"
            f"  paired mv t {mv_t(bk, b0):+.2f}")
    out("\n  PASS needs: hgb IC>0 t>=2.0, sleeve mv t>=+1.65, shuffle pct>=95, book lift>0 and 2024+ not lower.")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
