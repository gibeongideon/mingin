"""§3fm event/calendar sleeve hunt. Prereg: data/v5_runs/calendar/PREREG.md"""
from __future__ import annotations
import argparse, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from nonxau_hunt import load_panel, vol, scale, TV, FIN  # noqa: E402
from skill_vs_beta import sleeve_lift  # noqa: E402
from src.evaluation.controls import family_p, sharpe  # noqa: E402

OUT = ROOT / "data/v5_runs/calendar"
D0, D1, HO = "2011-01-01", "2022-12-31", "2023-01-01"
CB = dict(ES=1.5e-4, NQ=1.5e-4, GC=2e-4, ZN=1.5e-4)


def masks(ix: pd.DatetimeIndex) -> dict[str, pd.Series]:
    s = pd.Series(ix, index=ix)
    ym = ix.to_period("M")
    pos = s.groupby(ym).cumcount()
    rev = s.groupby(ym).cumcount(ascending=False)
    tom = (rev == 0) | (pos <= 2)
    nxt = s.shift(-1)
    bd = pd.Series([np.busday_count(a.date(), b.date()) if pd.notna(b) else 1 for a, b in zip(ix, nxt)], index=ix)
    prehol = bd > 1
    f = pd.to_datetime(pd.read_csv(OUT / "fomc_statement_dates.txt", header=None, dtype=str)[0], format="%Y%m%d")
    fomc = pd.Series(ix.isin(f), index=ix)
    prefomc = fomc | fomc.shift(-1, fill_value=False)
    third_fri = {p: pd.date_range(p.start_time, p.end_time, freq="W-FRI")[2] for p in ym.unique()}
    opex = pd.Series([abs((d - third_fri[p]).days) <= 4 and d <= third_fri[p] for d, p in zip(ix, ym)], index=ix)
    return dict(TOM=tom, PREHOL=prehol, FOMC=fomc, PREFOMC=prefomc, OPEX=opex)


SPEC = dict(C1_TOM_IDX=("TOM", ["ES", "NQ"]), C2_PREHOL_IDX=("PREHOL", ["ES", "NQ"]),
            C3_FOMC_IDX=("FOMC", ["ES", "NQ"]), C4_PREFOMC_IDX=("PREFOMC", ["ES", "NQ"]),
            C5_OPEX_IDX=("OPEX", ["ES", "NQ"]), C6_TOM_GC=("TOM", ["GC"]), C7_FOMC_GC=("FOMC", ["GC"]),
            C8_TOM_ZN=("TOM", ["ZN"]), C9_FOMC_ZN=("FOMC", ["ZN"]))


def cell(mask, syms, P, R, V):
    """Event mask m[t] = hold over day t, i.e. decided at close t-1. Returns gross, cost."""
    w = pd.DataFrame({s: (TV / V[s]).shift(1) / len(syms) for s in syms}).mul(mask.astype(float).values, axis=0)
    g = (w * R[syms]).sum(axis=1)
    turn = w.diff().abs().fillna(w.abs())
    c = sum(turn[s] * CB[s] for s in syms) + w.abs().sum(axis=1) * FIN
    return g, c


def placebo(mask, syms, R, V, a, b, n=500, seed=7):
    rng = np.random.default_rng(seed)
    u = pd.DataFrame({s: R[s] * (TV / V[s]).shift(1) / len(syms) for s in syms}).sum(axis=1).loc[a:b].dropna()
    m = mask.reindex(u.index).fillna(False)
    obs = u[m].mean()
    yr = u.index.year
    draws = []
    for _ in range(n):
        pick = np.zeros(len(u), bool)
        for y in np.unique(yr):
            ii = np.flatnonzero(yr == y)
            k = int(m[yr == y].sum())
            if k: pick[rng.choice(ii, k, replace=False)] = True
        draws.append(u[pick].mean())
    return 100 * (np.array(draws) < obs).mean(), int(m.sum())


def main(open_holdout: bool) -> int:
    P = load_panel()[["ES", "NQ", "GC", "ZN"]].dropna()
    R, V = P.pct_change(), vol(P.pct_change())
    M = masks(P.index)
    C = {k: cell(M[m], s, P, R, V) for k, (m, s) in SPEC.items()}
    G = pd.DataFrame({k: g for k, (g, c) in C.items()}).loc[D0:D1].fillna(0)
    K = pd.DataFrame({k: c for k, (g, c) in C.items()}).loc[D0:D1].fillna(0)
    fam = family_p(G, K)
    L = [f"§3fm CALENDAR HUNT {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}",
         f"DISCOVERY {D0}..{D1}: best {fam['best']} net t {fam['t_net']:+.2f} p {fam['p']:.3f} null95 {fam['null95']:.2f}",
         f"{'cell':<16}{'days':>6}{'grossSR':>8}{'netSR':>7}{'h1':>7}{'h2':>7}{'net t':>7}{'placebo%':>9}"]
    passers, lifts = [], []
    for k, (m, s) in SPEC.items():
        n = G[k] - K[k]; h = len(n) // 2
        pct, cnt = placebo(M[m], s, R, V, D0, D1)
        ok = fam["t_net_all"][k] >= fam["null95"] and pct >= 95 and n.iloc[:h].sum() > 0 and n.iloc[h:].sum() > 0
        L.append(f"{k:<16}{cnt:6d}{sharpe(G[k]):+8.2f}{sharpe(n):+7.2f}{sharpe(n.iloc[:h]):+7.2f}{sharpe(n.iloc[h:]):+7.2f}"
                 f"{fam['t_net_all'][k]:+7.2f}{pct:9.1f}{'  PASS' if ok else ''}")
        lifts.append(sleeve_lift(k, scale(n, n).loc["2016":D1], "2016-01-01", D1))
        if ok: passers.append(k)
    L += ["\nBOOK LIFT vs BOOK+NAS 2016..2022:"] + ["  " + x for x in lifts] + [f"\nPASSERS: {passers or 'none'}"]
    if open_holdout:
        log = OUT / "HOLDOUT_LOG"
        if log.exists():
            print("HOLDOUT ALREADY OPENED:", log.read_text()); return 1
        log.write_text(f"opened {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ} for {passers or 'ALL (informational)'}\n")
        L.append(f"\nHOLDOUT {HO}..{P.index[-1]:%Y-%m-%d}:")
        for k, (m, s) in SPEC.items():
            g, c = C[k][0].loc[HO:], C[k][1].loc[HO:]
            pct, cnt = placebo(M[m], s, R, V, HO, P.index[-1])
            L.append(f"  {k:<16} net SR {sharpe(g - c):+.2f} gross {sharpe(g):+.2f} placebo {pct:.0f}% days {cnt}")
    txt = "\n".join(L); print(txt)
    (OUT / ("report_holdout.txt" if open_holdout else "report.txt")).write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--open-holdout", action="store_true")
    raise SystemExit(main(ap.parse_args().open_holdout))
