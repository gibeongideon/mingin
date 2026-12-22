#!/usr/bin/env python3
"""Accuracy screen (degraded oracle): how much book lift does a forecast of IC x buy, per target?
PREREG data/v5_runs/accuracy_screen/PREREG.md.   python scripts/accuracy_screen.py -> report.txt
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm, rankdata

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("XAU_H4_CSV", str(ROOT / "data/v5_runs/live_parity/vps/bookdata/XAUUSDs_H4_switch3.csv"))
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import scripts.ndx_book_carry as NB  # noqa: E402  (patches B._load_asset with Switch carry)
B = NB.B

OUT = ROOT / "data/v5_runs/accuracy_screen"
ICS = [0.0, 0.01, 0.02, 0.03, 0.05, 0.07, 0.10, 0.20, 0.30, 1.0]
ND = 200
START, END = "2016-01-01", "2026-10-21"
L: list[str] = []


def out(s=""):
    print(s, flush=True); L.append(s)


def sharpe_rows(M):
    M = np.atleast_2d(M)
    return M.mean(1) / M.std(1) * np.sqrt(252)


def sleeve(sym):
    """daily net (with carry), daily mean |position| and cost fraction per unit position change."""
    lp, net = B._load_asset(sym)
    if sym == "XAUCHAMP":
        df = B.load_h4(); cpx = df["spread_px"] / 2 + B.SLIP_USD
    else:
        df = pd.read_csv(ROOT / f"data/{sym}_D1_long.csv", parse_dates=["time"], index_col="time").sort_index()
        df = df[~df.index.duplicated(keep="last")]
        cpx = df["spread"].clip(lower=df["spread"].median())
    pos = lp.reindex(df.index).shift(1).fillna(0.0).abs()
    cf = (cpx / df["close"])
    return net, pos.resample("D").mean(), cf.resample("D").mean()


def noisy_mult(y, ic, rng, nd=ND):
    """rank-normal true score + noise at information coefficient ic -> dial in [0.5, 1.5]; also hit rate."""
    s = norm.ppf((rankdata(y) - 0.5) / len(y))
    if ic >= 1.0:
        sig = np.tile(s, (nd, 1))
    elif ic <= 0.0:
        sig = rng.standard_normal((nd, len(y)))
    else:
        sd = np.sqrt(1 / ic ** 2 - 1)
        sig = (s + sd * rng.standard_normal((nd, len(y)))) / np.sqrt(1 + sd ** 2)
    nz = y != 0
    hit = float((np.sign(sig[:, nz]) == np.sign(y[nz])).mean()) if nz.any() else np.nan
    return 1 + 0.5 * np.clip(sig, -1, 1), hit


def ic_star(ics, d, bar=0.10):
    for i in range(1, len(ics)):
        if d[i] >= bar:
            if d[i - 1] >= bar:
                return ics[i - 1]
            return ics[i - 1] + (bar - d[i - 1]) * (ics[i] - ics[i - 1]) / (d[i] - d[i - 1])
    return np.inf


def klass(x):
    return "PROMISING" if x <= 0.05 else "MARGINAL" if x <= 0.10 else "DEAD"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261222)
    xn, xp, xc = sleeve("XAUCHAMP")
    bn, bp, bc = sleeve("BTC")
    live = pd.read_csv(ROOT / "data/v5_runs/dts/combine/sleeves_daily.csv", index_col=0, parse_dates=True)
    r3 = pd.read_csv(ROOT / "data/v5_runs/reversal15/round3_daily.csv", index_col=0, parse_dates=True)
    D = pd.DataFrame({"XAU": xn, "BTC": bn}).loc[START:END]
    D = D.join(live[["NAS"]]).join(r3[["REV_B"]]).fillna(0.0)
    D["XPOS"] = xp.reindex(D.index).fillna(0.0); D["XCF"] = xc.reindex(D.index).ffill().fillna(0.0)
    D["BPOS"] = bp.reindex(D.index).fillna(0.0); D["BCF"] = bc.reindex(D.index).ffill().fillna(0.0)
    sd = {k: D[k].std() for k in ("XAU", "BTC", "NAS", "REV_B")}
    A = 0.5 * (D.XAU / sd["XAU"] + D.BTC / sd["BTC"]); sdA = A.std()
    P = (A / sdA + D.NAS / sd["NAS"] + D.REV_B / sd["REV_B"]) / 3
    base = float(sharpe_rows(P.values)[0])
    ref = NB.book({"xau": ["XAUCHAMP"], "crypto": ["BTC"]}).reindex(D.index).fillna(0.0)
    out("=" * 100)
    out(f"ACCURACY SCREEN (degraded oracle), {START}..{END}, {ND} noise draws per IC, dial 1±0.5·clip(z)")
    out(f"  sanity: my A vs NB.book corr {A.corr(ref):.4f}   baseline A+NAS+REV_B (carry) Sharpe {base:+.3f}"
        f"   sleeves: XAU {sharpe_rows(D.XAU.values)[0]:+.2f} BTC {sharpe_rows(D.BTC.values)[0]:+.2f}"
        f" NAS {sharpe_rows(D.NAS.values)[0]:+.2f} REV_B {sharpe_rows(D.REV_B.values)[0]:+.2f}")
    n = len(D)

    def dialed(name, Md):
        """Md: (ND, n) daily multiplier for sleeve `name` -> new sleeve matrix incl. dial turnover cost."""
        r = D[name].values
        new = Md * r
        if name in ("XAU", "BTC"):
            pos = D["XPOS" if name == "XAU" else "BPOS"].values
            cf = D["XCF" if name == "XAU" else "BCF"].values
            dm = np.abs(np.diff(np.concatenate([np.ones((Md.shape[0], 1)), Md], axis=1), axis=1))
            new = new - dm * pos * cf
        return new

    def port(mats):
        x = mats.get("XAU", np.tile(D.XAU.values, (ND, 1)))
        b = mats.get("BTC", np.tile(D.BTC.values, (ND, 1)))
        nq = mats.get("NAS", np.tile(D.NAS.values, (ND, 1)))
        rv = mats.get("REV_B", np.tile(D.REV_B.values, (ND, 1)))
        a = 0.5 * (x / sd["XAU"] + b / sd["BTC"]) / sdA
        return (a + nq / sd["NAS"] + rv / sd["REV_B"]) / 3

    def blocks(name, H):
        r = D[name].values
        if name in ("NAS", "REV_B"):
            idx = np.where(r != 0)[0]
            bid = np.full(n, -1); bid[idx] = np.arange(len(idx))
            return bid, r[idx]
        bid = np.arange(n) // H
        return bid, np.bincount(bid, weights=r)

    def expand(mult, bid):
        Md = np.ones((ND, n))
        m = bid >= 0
        Md[:, m] = mult[:, bid[m]]
        return Md

    cells = [("T1 XAU next day", [("XAU", 1)]), ("T2 XAU next week", [("XAU", 5)]),
             ("T3 BTC next day", [("BTC", 1)]), ("T4 BTC next week", [("BTC", 5)]),
             ("T5 NAS next trade", [("NAS", 1)]), ("T6 REV_B next trade", [("REV_B", 1)]),
             ("T7 all 4 next month", [("XAU", 21), ("BTC", 21), ("NAS", 21), ("REV_B", 21)])]
    rows = []
    out(f"\n  {'target':<22} " + " ".join(f"IC{ic:>5.2f}" for ic in ICS) + "   IC*(+0.10)  class")
    for nm, parts in cells:
        dP, dS, hits, ppos = [], [], [], []
        for ic in ICS:
            mats, hh = {}, []
            for s, H in parts:
                bid, y = blocks(s, H if s not in ("NAS", "REV_B") or H == 1 else H)
                if s in ("NAS", "REV_B") and H > 1:
                    bid = np.arange(n) // H; y = np.bincount(bid, weights=D[s].values)
                mult, hit = noisy_mult(y, ic, rng)
                mats[s] = dialed(s, expand(mult, bid)); hh.append(hit)
            sp = sharpe_rows(port(mats))
            dP.append(float((sp - base).mean())); ppos.append(float((sp > base).mean())); hits.append(np.nanmean(hh))
            s0 = parts[0][0]
            dS.append(float((sharpe_rows(mats[s0]) - sharpe_rows(D[s0].values)[0]).mean()))
        ics = ic_star(ICS, dP)
        rows.append(dict(target=nm, ic_star=ics, cls=klass(ics), **{f"dP_{ic}": v for ic, v in zip(ICS, dP)},
                         **{f"hit_{ic}": v for ic, v in zip(ICS, hits)}, **{f"dS_{ic}": v for ic, v in zip(ICS, dS)}))
        out(f"  {nm:<22} " + " ".join(f"{v:+7.3f}" for v in dP) + f"   {ics:9.3f}   {klass(ics)}")
        out(f"  {'  hit rate':<22} " + " ".join(f"{v:7.3f}" for v in hits))
        out(f"  {'  sleeve dSharpe':<22} " + " ".join(f"{v:+7.3f}" for v in dS)
            + f"   P(port lift>0) at IC .05 = {ppos[ICS.index(0.05)]:.2f}")

    # ---- T8 ZigZag incumbent, standalone, per trade
    import scripts.v5_zigzag_best_search as Z
    out("\n  T8 ZigZag incumbent, per-trade dial, STANDALONE dSharpe (not in the book)")
    for src in ("switch", "cme"):
        S = Z.Src(src)
        thr, stop, tp, hold, cb, ov = Z.INCUMBENT
        fire = np.isfinite(S.p) & (S.p >= thr) & S.ok
        fire &= ~S.cb
        sig, ex, R = Z.engine(S.o, S.h, S.l, S.a, S.tdays, fire, stop, tp, hold, True, S.spread, S.swap)
        w = Z.weights(S, sig, S.p, ov)
        base_d = S.daily(ex, Z.Z.RISK * R * w).values
        b_sr = float(sharpe_rows(base_d)[0])
        dz, hz = [], []
        for ic in ICS:
            mult, hit = noisy_mult(R, ic, rng)
            srs = np.array([sharpe_rows(S.daily(ex, Z.Z.RISK * R * w * mult[k]).values)[0] for k in range(ND)])
            dz.append(float((srs - b_sr).mean())); hz.append(hit)
        ics = ic_star(ICS, dz)
        rows.append(dict(target=f"T8 ZigZag {src}", ic_star=ics, cls=klass(ics), **{f"dP_{ic}": v for ic, v in zip(ICS, dz)},
                         **{f"hit_{ic}": v for ic, v in zip(ICS, hz)}))
        out(f"  {'T8 ZZ ' + src + f' (SR {b_sr:+.2f})':<22} " + " ".join(f"{v:+7.3f}" for v in dz) + f"   {ics:9.3f}   {klass(ics)}")
        out(f"  {'  hit rate':<22} " + " ".join(f"{v:7.3f}" for v in hz) + f"   ({len(R)} trades)")
    pd.DataFrame(rows).to_csv(OUT / "screen.csv", index=False)
    out("\n  IC* = information coefficient needed for +0.10 Sharpe (portfolio; ZigZag standalone). "
        "PROMISING <= 0.05, MARGINAL <= 0.10, DEAD above.")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
