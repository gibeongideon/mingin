#!/usr/bin/env python3
"""SLEEVE HUNT H (data/v5_runs/sleeve_hunt/PREREG.md): 40 intraday-flat candidates judged by MARGINAL lift over
the live BOOK+NAS at equal risk, not standalone Sharpe. Gold first, then other assets.

Statistic per candidate: matched-vol paired t of eqrisk(BOOK, NAS, c) vs eqrisk(BOOK, NAS) on DISCOVERY
(2016-01-01..2025-11-13); family max-stat via controls.reality_check on the recentred difference matrix;
2x-cost t, discovery halves, and the holdout (2025-11-14..2026-11-12) opened once, with spent holdouts marked.

    .venv/bin/python scripts/dts_sleeve_hunt.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402
from scripts.dts_family_a import cell_rule, index_book  # noqa: E402
from scripts.dts_family_e import BP, sessions  # noqa: E402
from src.evaluation.controls import paired_t, reality_check, sharpe, vol_match  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "sleeve_hunt"
LIVE = ROOT / "data" / "v5_runs" / "dts" / "combine" / "sleeves_daily.csv"
PANEL = ROOT / "data" / "v5_runs" / "intraday_day_signal" / "panel"
D0, HOLD, D1 = pd.Timestamp("2016-01-01"), pd.Timestamp("2025-11-14"), pd.Timestamp("2026-11-12")
SPENT_ORB = {("XAUUSD", "NY", 60), ("BTCUSD", "NY", 60), ("US30USD", "NY", 60)}

ORB_JOBS = ([(s, "America/New_York", 570, "NY") for s in ("XAUUSD", "BTCUSD", "SPX500USD", "US30USD")]
            + [(s, "Europe/London", 480, "LDN") for s in ("XAUUSD", "DE30EUR", "UK100GBP")]
            + [("XAUUSD", "Asia/Tokyo", 540, "TKY")])


def orb_candidates() -> dict:
    out = {}
    for sym, tz, om, tag in ORB_JOBS:
        days, S = sessions(sym, tz, om)
        for orm in (30, 60):
            g, c, _ = index_book(days, S, E.run_fast(S, cell_rule((orm, ("atr", 1.0), np.inf, 0.0), cents=False)), BP[sym])
            out[f"ORB_{tag}_{sym}_OR{orm}"] = dict(gross=g, cost=c, spent=(sym, tag, orm) in SPENT_ORB)
    return out


def pdh_candidates() -> dict:
    out = {}
    for f in sorted(PANEL.glob("*_daily.parquet")):
        d = pd.read_parquet(f)
        sym = f.name.replace("_daily.parquet", "")
        out[f"PDH_{sym}"] = dict(gross=d["L|gross"], cost=d["L|cost"], spent=True)
    return out


def norm(s: pd.Series) -> pd.Series:
    s = s.copy()
    s.index = pd.DatetimeIndex(s.index).normalize()
    return s.groupby(level=0).sum()


def eqrisk(df: pd.DataFrame, vols: pd.Series) -> pd.Series:
    """Equal risk with sleeve vols FIXED on discovery (no holdout information in the weights)."""
    z = df / (vols * np.sqrt(252)) * 0.10
    return z.mean(axis=1)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    live = pd.read_csv(LIVE, index_col=0, parse_dates=True)[["BOOK", "NAS"]]
    live = live[(live.index >= D0) & (live.index <= D1) & (live.index.day_of_week < 5)]
    idx = live.index
    disc, hold = idx < HOLD, idx >= HOLD
    cands = {**orb_candidates(), **pdh_candidates()}
    base_vol = live[disc].std()
    base = eqrisk(live, base_vol)
    D, D2, rows = {}, {}, []
    for name, c in cands.items():
        g = norm(c["gross"]).reindex(idx).fillna(0.0)
        k = norm(c["cost"]).reindex(idx).fillna(0.0)
        net, net2 = g - k, g - 2 * k
        vol = pd.concat([base_vol, pd.Series({"C": net[disc].std()})])
        if not vol["C"] > 0:
            continue
        combo = eqrisk(live.assign(C=net), vol)
        combo2 = eqrisk(live.assign(C=net2), vol)
        dd = vol_match(combo[disc], base[disc]) - base[disc]
        D[name] = dd.to_numpy()
        D2[name] = (vol_match(combo2[disc], base[disc]) - base[disc]).to_numpy()
        h = int(disc.sum()) // 2
        t_h1 = paired_t(combo[disc].iloc[:h], base[disc].iloc[:h])[0]
        t_h2 = paired_t(combo[disc].iloc[h:], base[disc].iloc[h:])[0]
        t_ho = paired_t(combo[hold], base[hold])[0]
        rows.append(dict(cand=name, sr_alone=sharpe(net[disc]), corr_book=float(np.corrcoef(net[disc], live.BOOK[disc])[0, 1]),
                         corr_nas=float(np.corrcoef(net[disc], live.NAS[disc])[0, 1]),
                         sr_base=sharpe(base[disc]), sr_with=sharpe(combo[disc]),
                         t=paired_t(combo[disc], base[disc])[0], t_2x=paired_t(combo2[disc], base[disc])[0],
                         t_h1=t_h1, t_h2=t_h2, t_hold=t_ho, sr_with_hold=sharpe(combo[hold]),
                         sr_base_hold=sharpe(base[hold]), spent=c["spent"]))
    R = pd.DataFrame(rows).set_index("cand")
    A = np.column_stack([D[n] for n in R.index])
    t_obs, mx = reality_check(A, n=1000, blk=5, seed=19)
    R["family_p"] = [(mx >= t).mean() for t in t_obs]
    R["pass_disc"] = (R.family_p < 0.05) & (R.t_2x > 0) & (R.t_h1 > 0) & (R.t_h2 > 0)
    R["verdict"] = np.where(R.pass_disc & ~R.spent & (R.t_hold > 0), "SURVIVOR",
                            np.where(R.pass_disc & R.spent, "LEAD (holdout spent)",
                                     np.where(R.pass_disc, "FAIL (holdout)", "fail")))
    R = R.sort_values("t", ascending=False)
    R.to_csv(OUT / "cells.csv")
    L = [f"SLEEVE HUNT H: {len(R)} candidates, marginal lift over BOOK+NAS at equal risk",
         f"  discovery {idx[disc][0]:%Y-%m-%d}..{idx[disc][-1]:%Y-%m-%d} ({disc.sum()} days), holdout {idx[hold][0]:%Y-%m-%d}.."
         f"{idx[hold][-1]:%Y-%m-%d} ({hold.sum()} days, opened once)",
         f"  base BOOK+NAS: discovery SR {sharpe(base[disc]):+.2f}, holdout SR {sharpe(base[hold]):+.2f}",
         f"  family null (max over {len(R)} paired t): 95% {np.quantile(mx, 0.95):.2f}, 99% {np.quantile(mx, 0.99):.2f}", "",
         f"  {'candidate':<26}{'alone':>6}{'rBOOK':>7}{'rNAS':>6}{'SR with':>8}{'t':>7}{'p':>7}{'2x t':>7}{'H1':>6}{'H2':>6}"
         f"{'hold t':>8}  verdict"]
    for n, r in R.iterrows():
        L.append(f"  {n:<26}{r.sr_alone:+6.2f}{r.corr_book:+7.3f}{r.corr_nas:+6.2f}{r.sr_with:+8.2f}{r.t:+7.2f}{r.family_p:7.3f}"
                 f"{r.t_2x:+7.2f}{r.t_h1:+6.2f}{r.t_h2:+6.2f}{r.t_hold:+8.2f}{' (spent)' if r.spent else '':<9} {r.verdict}")
    gold = R[R.index.str.contains("XAUUSD")]
    L.append(f"\n  GOLD FIRST: {len(gold)} gold candidates; best {gold.index[0]} t {gold.t.iloc[0]:+.2f} p {gold.family_p.iloc[0]:.3f}")
    # path to 3 with every passer added (in-sample selected: inflated)
    keep = [n for n in R.index if R.loc[n, "pass_disc"]]
    if keep:
        allc = live.copy()
        vols = base_vol.copy()
        for n in keep:
            c = cands[n]
            net = (norm(c["gross"]) - norm(c["cost"])).reindex(idx).fillna(0.0)
            allc[n], vols[n] = net, net[disc].std()
        comb = eqrisk(allc, vols)
        L.append(f"  PATH TO 3: BOOK+NAS + {len(keep)} passers -> discovery SR {sharpe(comb[disc]):+.2f}, holdout {sharpe(comb[hold]):+.2f}"
                 f"  (in-sample selected: an upper bound)")
    else:
        L.append("  PATH TO 3: no candidate passes the family bar; the book stays BOOK+NAS.")
    txt = "\n".join(L)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
