"""§3fl non-XAU sleeve hunt: mean reversion / relative value on clean CME H1 (see data/v5_runs/nonxau/PREREG.md).

    .venv/bin/python scripts/nonxau_hunt.py                # discovery 2010-06..2024
    .venv/bin/python scripts/nonxau_hunt.py --open-holdout # 2025+ for discovery passers, logged once
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from glob import glob
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from skill_vs_beta import sleeve_lift  # noqa: E402
from src.evaluation.controls import family_p, paired_t, sharpe, vol_match  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "nonxau"
D0, D1, HO = "2010-06-07", "2024-12-31", "2025-01-01"
IDX, FX, MET = ["ES", "NQ", "YM", "RTY"], ["6A", "6B", "6C", "6E", "6J", "6S"], ["SI", "HG", "PL", "PA"]
COST = dict(ES=1.5, NQ=1.5, YM=1.5, RTY=1.5, CL=4.5, BZ=4.5, SI=5, HG=6.5, PL=17, PA=28,
            **{f: 1.5 for f in FX})
FIN = 0.03 / 252
TV = 0.10


def load_panel() -> pd.DataFrame:
    cols = {}
    for f in sorted(glob(str(ROOT / "data/databento/ohlcv_1h/*.csv.gz"))):
        s = Path(f).name.replace(".csv.gz", "")
        h = pd.read_csv(f, usecols=["time", "close_adj"], parse_dates=["time"], index_col="time")["close_adj"]
        h = h[(h.index.hour <= 20) & (h > 0)]
        cols[s] = h.groupby(h.index.normalize()).last()
    P = pd.DataFrame(cols)
    P = P[P.index.day_of_week < 5].ffill(limit=3)
    return P


def cost_bp(s: str) -> float:
    return COST.get(s, 5.0) * 1e-4


def book(W: pd.DataFrame, R: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """W = weights decided at close t (notional / equity). Returns (gross, cost) daily series."""
    W = W.reindex_like(R).fillna(0.0)
    held = W.shift(1).fillna(0.0)
    gross = (held * R.fillna(0.0)).sum(axis=1)
    c = pd.Series({s: cost_bp(s) for s in W.columns})
    cost = (W.diff().abs().shift(1).fillna(0.0) * c).sum(axis=1) + held.abs().sum(axis=1) * FIN
    return gross, cost


def vol(R: pd.DataFrame) -> pd.DataFrame:
    return (R.ewm(span=60, min_periods=40).std() * np.sqrt(252)).clip(lower=0.02)


def rsi2(c: pd.Series) -> pd.Series:
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=0.5).mean(), (-d.clip(upper=0)).ewm(alpha=0.5).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def c1_rsi2(P, R, V):
    W = {}
    for s in IDX:
        c, r, sma = P[s], rsi2(P[s]), P[s].rolling(200).mean()
        pos, age, out = 0, 0, np.zeros(len(c))
        for i in range(len(c)):
            if pos:
                age += 1
                if r.iloc[i] > 70 or age >= 5:
                    pos = 0
            elif r.iloc[i] < 10 and c.iloc[i] > sma.iloc[i]:
                pos, age = 1, 0
            out[i] = pos
        W[s] = pd.Series(out, c.index) * TV / V[s] / len(IDX)
    return pd.DataFrame(W)


def tsrev(P, R, V, syms):
    r5 = P[syms].pct_change(5)
    return -np.sign(r5) * TV / V[syms] / len(syms)


def xsrev(P, R, V, syms):
    z = P[syms].pct_change(5) / (V[syms] * np.sqrt(5 / 252))
    d = z.sub(z.mean(axis=1), axis=0)
    d = d.div(d.abs().sum(axis=1).replace(0, np.nan), axis=0)
    return -d * TV / V[syms]


def pair(P, R, a, b):
    la, lb = np.log(P[a]), np.log(P[b])
    ra, rb = R[a], R[b]
    beta = (ra.rolling(120, min_periods=80).cov(rb) / rb.rolling(120, min_periods=80).var()).shift(1)
    sp = la - beta * lb
    z = (sp - sp.rolling(20).mean()) / sp.rolling(20).std()
    pos, out = 0, np.zeros(len(z))
    for i, zi in enumerate(z.to_numpy()):
        if np.isnan(zi):
            pos = 0
        elif pos == 0 and abs(zi) > 2:
            pos = -np.sign(zi)
        elif pos != 0 and abs(zi) < 0.5:
            pos = 0
        out[i] = pos
    sv = (ra - beta * rb).ewm(span=60, min_periods=40).std() * np.sqrt(252)
    k = pd.Series(out, z.index) * TV / sv.clip(lower=0.02)
    return pd.DataFrame({a: k, b: -k * beta})


def cells(P: pd.DataFrame) -> dict:
    R = P.pct_change()
    V = vol(R)
    allx = [s for s in P.columns if s != "GC"]
    W = dict(C1_IDX_RSI2=c1_rsi2(P, R, V), C2_IDX_TSREV=tsrev(P, R, V, IDX), C3_IDX_XSREV=xsrev(P, R, V, IDX),
             C4_FX_XSREV=xsrev(P, R, V, FX), C5_FX_TSREV=tsrev(P, R, V, FX), C6_MET_XSREV=xsrev(P, R, V, MET),
             C7_CLBZ_Z=pair(P, R, "CL", "BZ"), C8_ESNQ_Z=pair(P, R, "ES", "NQ"),
             C9_ALL_TSREV=tsrev(P, R, V, allx))
    out = {k: book(w, R[w.columns]) for k, w in W.items()}
    hold = book(pd.DataFrame({s: TV / V[s] / len(IDX) for s in IDX}), R[IDX])
    return out, hold, W


def scale(s: pd.Series, ref: pd.Series) -> pd.Series:
    return s * (TV / (ref.std() * np.sqrt(252)))


def report(open_holdout: bool) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    P = load_panel()
    C, hold, W = cells(P)
    L = [f"§3fl NON-XAU HUNT  {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}  panel {P.index[0]:%Y-%m-%d}..{P.index[-1]:%Y-%m-%d}"]
    G = pd.DataFrame({k: g for k, (g, c) in C.items()}).loc[D0:D1].fillna(0.0)
    K = pd.DataFrame({k: c for k, (g, c) in C.items()}).loc[D0:D1].fillna(0.0)
    G, K = G.loc[G.ne(0).any(axis=1).idxmax():], K.loc[G.ne(0).any(axis=1).idxmax():]
    fam = family_p(G, K)
    L.append(f"\nDISCOVERY {G.index[0]:%Y-%m-%d}..{D1}: family best {fam['best']} net t {fam['t_net']:+.2f} p {fam['p']:.3f} "
             f"null95 {fam['null95']:.2f} (gross max t {fam['t_gross_max']:+.2f} p {fam['p_gross']:.3f})")
    L.append(f"{'cell':<14} {'grossSR':>7} {'netSR':>6} {'mirror':>6} {'cost/yr':>7} {'turn':>5} {'h1':>6} {'h2':>6} {'net t':>6}")
    passers = []
    lifts = []
    for k in G:
        g, c = G[k], K[k]
        n = g - c
        m = -g - c
        h = len(n) // 2
        turn = W[k].loc[D0:D1].diff().abs().sum(axis=1).mean() * 252
        L.append(f"{k:<14} {sharpe(g):+7.2f} {sharpe(n):+6.2f} {sharpe(m):+6.2f} {100 * c.mean() * 252 / (g.std() * np.sqrt(252)) * TV:6.2f}% "
                 f"{turn:5.0f} {sharpe(n.iloc[:h]):+6.2f} {sharpe(n.iloc[h:]):+6.2f} {fam['t_net_all'][k]:+6.2f}")
        lifts.append(sleeve_lift(k, scale(n, n).loc["2016":D1], "2016-01-01", D1))
        if fam["t_net_all"][k] >= fam["null95"]:
            passers.append(k)
    L.append("\nBOOK LIFT vs BOOK+NAS, 2016..2024 (net, scaled 10%):")
    L += ["  " + x for x in lifts]
    # C1 skill vs beta: matched-vol difference vs equal-risk index hold
    s1 = (C["C1_IDX_RSI2"][0] - C["C1_IDX_RSI2"][1]).loc[D0:D1]
    hh = (hold[0] - hold[1]).loc[D0:D1]
    t, nn = paired_t(vol_match(s1, hh), hh)
    L.append(f"\nC1 vs matched-vol index HOLD: C1 SR {sharpe(s1):+.2f}, hold SR {sharpe(hh):+.2f}, paired t {t:+.2f} "
             f"(exposure {100 * (W['C1_IDX_RSI2'].loc[D0:D1].abs().sum(axis=1) > 0).mean():.0f}% of days)")
    L.append(f"\nPASSERS (net t >= null95 {fam['null95']:.2f}): {passers or 'none'}")
    if open_holdout:
        log = OUT / "HOLDOUT_LOG"
        if log.exists():
            print("HOLDOUT ALREADY OPENED:", log.read_text())
            return 1
        log.write_text(f"opened {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ} for {passers or 'ALL (informational)'}\n")
        L.append(f"\nHOLDOUT {HO}..{P.index[-1]:%Y-%m-%d} (informational for non-passers):")
        for k in C:
            g, c = C[k][0].loc[HO:], C[k][1].loc[HO:]
            L.append(f"  {k:<14} net SR {sharpe(g - c):+.2f}  gross {sharpe(g):+.2f}")
    txt = "\n".join(L)
    print(txt)
    (OUT / ("report_holdout.txt" if open_holdout else "report.txt")).write_text(txt + "\n")
    pd.DataFrame({k: g - c for k, (g, c) in C.items()}).to_csv(OUT / "cells_net.csv")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--open-holdout", action="store_true")
    raise SystemExit(report(ap.parse_args().open_holdout))
