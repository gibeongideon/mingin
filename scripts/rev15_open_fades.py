#!/usr/bin/env python3
"""Round 4 (PREREG ROUND 4): fade the pre-open move at the NYMEX 09:00 open (WTI, Brent) and the 09:30 cash
open (SPX500, NAS100, US30, US2000). OANDA M5 2006-2026 on the NY clock (bar-start stamps, verified), plus
the Switch raw-account M5 bars Apr-Dec 2026 as a second feed with the REAL per-slot spread.

    python scripts/rev15_open_fades.py      -> data/v5_runs/reversal15/round4_report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import scripts.rev15_lab as lab  # noqa: E402
from scripts.rev15_lab import P1_END, PRE_END, load, post, pre, stats, table  # noqa: E402
from src.evaluation.controls import paired_t, reality_check  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "reversal15"
SW = ROOT / "data" / "rev15_switch"
NY = ZoneInfo("America/New_York")
SWMAP = {"WTICOUSD": "WTI", "BCOUSD": "BRENT", "SPX500USD": "US500", "NAS100USD": "USTEC", "US30USD": "US30"}
L: list[str] = []


def out(s=""):
    print(s, flush=True); L.append(s)


def hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def load_switch(sw: str) -> tuple[dict, pd.Series]:
    """Switch M5 (server = NY+7) into the same (day x slot) matrices as rev15_lab.load; also the median
    spread in bp per NY slot."""
    d = pd.read_parquet(SW / f"{sw}_M5.parquet")
    ny = pd.to_datetime(d.time, unit="s") - pd.Timedelta(hours=7)
    day, slot = ny.dt.normalize(), (ny.dt.hour * 60 + ny.dt.minute) // 5
    M = {k: pd.DataFrame({"d": day, "s": slot, "v": d[k]}).pivot_table(index="d", columns="s", values="v", aggfunc="first")
         .reindex(columns=range(288)) for k in ("open", "high", "low", "close")}
    days = M["open"].index
    keep = days.dayofweek < 5
    r = {k: v[keep].values for k, v in M.items()}
    r["days"] = days[keep]
    sp = pd.Series(d.spread * d.point / d.close * 1e4).groupby(slot.values).median()
    return r, sp


def cost_bp(sp: pd.Series, t_in: int, t_out: int) -> float:
    return float((sp.get(t_in // 5, np.nan) + sp.get(t_out // 5 - 1, np.nan)) / 2)


def main():
    cells = []
    for sym in ("WTICOUSD", "BCOUSD"):
        for sg in ((480, 540), (510, 540)):
            for tr in ((540, 555), (540, 570), (540, 600), (540, 625)):
                cells.append(("O", sym, sg, tr))
    for sym in ("SPX500USD", "NAS100USD", "US30USD", "US2000USD"):
        for sg in ((510, 570), (540, 570)):
            for tr in ((570, 585), (570, 600), (570, 630)):
                cells.append(("S", sym, sg, tr))
    SWD = {}
    for sym, sw in SWMAP.items():
        try:
            SWD[sym] = load_switch(sw)
        except Exception as e:  # noqa: BLE001
            out(f"switch {sw} unavailable: {e}")
    out("REAL Switch raw spread (median bp) at the relevant M5 slots, Apr-Dec 2026:")
    for sym, (_, sp) in SWD.items():
        out(f"  {SWMAP[sym]:<6} " + "  ".join(f"{hm(m)}:{sp.get(m // 5, np.nan):.2f}" for m in (480, 510, 540, 545, 555, 565, 570, 575, 585, 595, 600, 625, 630)))
    G, rows = {}, []
    for fam, sym, sg, tr in cells:
        t = table(sym, sg, tr)
        key = f"{sym}|{hm(sg[0])}-{hm(sg[1])}|{hm(tr[0])}-{hm(tr[1])}"
        G[key] = t.pnl
        c = cost_bp(SWD[sym][1], *tr) if sym in SWD else np.nan
        if sym == "US2000USD":
            c = 1.1                                           # no Switch M5 pulled: live 16:00 median
        a, m_, b = stats(t.pnl[t.index < P1_END]), stats(t.pnl[(t.index >= P1_END) & (t.index < PRE_END)]), stats(post(t.pnl))
        sw_net = np.nan
        if sym in SWD:
            lab._cache["SW_" + sym] = SWD[sym][0]
            ts = table("SW_" + sym, sg, tr)
            x = ts.pnl.dropna(); x = x[x != 0]
            sw_net, sw_n = (x.mean() - c if len(x) else np.nan), len(x)
        rows.append(dict(cell=key, fam=fam, n_pre=stats(pre(t.pnl))["n"], bp_pre=stats(pre(t.pnl))["bp"], t_pre=stats(pre(t.pnl))["t"],
                         t_0618=a["t"], t_1923=m_["t"], bp_24=b["bp"], t_24=b["t"], cost=c, net_24=b["bp"] - c, sw_net=sw_net))
    R = pd.DataFrame(rows)
    A = pre(pd.DataFrame(G)).fillna(0.0)
    A = A[(A != 0).any(axis=1)]
    t_obs, mx = reality_check(A.values, n=1000, blk=5, seed=20261216)
    thr = float(np.quantile(mx, 0.95))
    R["PASS"] = (R.t_pre > thr) & (R.t_1923 > 0) & (R.t_24 >= 1.65) & (R.net_24 > 0) & (R.sw_net >= 0)
    out(f"\nfamily: {len(R)} cells, pre-2024 null 95% max-t {thr:.2f}, best t {t_obs.max():.2f}, p {(mx >= t_obs.max()).mean():.3f}")
    out(R.sort_values("t_pre", ascending=False).to_string(index=False, float_format=lambda v: f"{v:+.2f}"))
    out(f"\nPASS: {R[R.PASS].cell.tolist()}")
    # mechanism checks on the best pre-2024 cell of each family
    for fam in ("O", "S"):
        best = R[R.fam == fam].sort_values("t_pre", ascending=False).iloc[0]
        sym, sgs, trs = best.cell.split("|")
        f = lambda s: int(s[:2]) * 60 + int(s[3:])  # noqa: E731
        sg = tuple(f(x) for x in sgs.split("-")); tr = tuple(f(x) for x in trs.split("-"))
        t = table(sym, sg, tr); t = t[t.pos.notna() & (t.pos != 0)]
        dst = pd.Series([bool(pd.Timestamp(d).tz_localize(NY).dst()) for d in t.index], index=t.index)
        out(f"\nMECHANISM {fam}: best pre-2024 cell {best.cell}")
        out(f"  summer {stats(pre(t.pnl[dst]))['bp']:+.2f}bp t {stats(pre(t.pnl[dst]))['t']:+.1f} | winter {stats(pre(t.pnl[~dst]))['bp']:+.2f}bp t {stats(pre(t.pnl[~dst]))['t']:+.1f}")
        sh = 60 if fam == "O" else 60
        tp = table(sym, (sg[0] - sh, sg[1] - sh), (tr[0] - sh, tr[1] - sh))
        tp = tp[[not pd.Timestamp(d).tz_localize(NY).dst() for d in tp.index]]
        out(f"  UTC placebo (winter, same UTC hour = NY 1h earlier): {stats(pre(tp.pnl))['bp']:+.2f}bp t {stats(pre(tp.pnl))['t']:+.1f}")
        q = pd.qcut(pre(t).z15.abs(), 5, labels=False)
        out("  signal-size quintiles (pre): " + "  ".join(f"Q{k + 1}:{g.pnl.mean():+.2f}" for k, g in pre(t).groupby(q)))
        out("  by weekday (pre, bp/t): " + "  ".join(f"{'MTWTF'[d]}:{g.pnl.mean():+.2f}/{stats(g.pnl)['t']:+.1f}" for d, g in pre(t).groupby(pre(t).index.dayofweek)))
        out("  by year (bp): " + " ".join(f"{y}:{g.pnl.mean():+.1f}" for y, g in t.groupby(t.index.year)))
        if fam == "S":
            live = pd.read_csv(ROOT / "data" / "v5_runs" / "dts" / "combine" / "sleeves_daily.csv", index_col=0, parse_dates=True)
            j = live[["NAS"]].join((t.pnl / 1e4).rename("FADE"), how="inner").fillna(0)
            out(f"  corr with live NAS ORB daily: {j.corr().iloc[0, 1]:+.3f}")
    R.to_csv(OUT / "round4_cells.csv", index=False)
    (OUT / "round4_report.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
