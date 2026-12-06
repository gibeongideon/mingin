#!/usr/bin/env python3
"""Family C of the day-trader-skill study (data/v5_runs/dts/PREREG.md): the Time Machine as a GATE.

Event set FIXED = the pack book's trades (Family A default cell: OR15, or_mid stop, 1R, 3/day, discovery).
For each trade, TM is built from the SAME symbol's 59 prior full sessions; take the trade only if the verdict
leans to target by >= 5 points (share - 1/(1+R) >= 0.05), as the pack's 'Leans toward the target'.
Arms: PACK TM (i.i.d. same-slot draws) and SESSION TM (whole prior sessions, the improved replay).
Control: 1,000 random same-count drops from the same event set (memory: score filters vs a random drop).
Exploratory (not pre-registered, labelled): the same gates on the NAS100 Family A survivor.

    .venv/bin/python scripts/dts_family_c.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402
from scripts import dts_timemachine as TM  # noqa: E402
from scripts.dts_family_a import (HOLD_OANDA, HOLD_STOCKS, cell_rule, oanda, sharpe, stocks)  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "dts" / "family_c"
LOOK, REPLAYS = 59, 2000


def gate_stats(R_net: np.ndarray, dates: np.ndarray, keep: np.ndarray, all_days, rng, n_ctl=1000):
    def book(mask):
        s = pd.Series(R_net[mask] * 0.01, index=pd.DatetimeIndex(dates[mask])).groupby(level=0).sum()
        return s.reindex(all_days).fillna(0.0)
    full, gated = book(np.ones_like(keep)), book(keep)
    k = int(keep.sum())
    ctl = np.array([sharpe(book(np.isin(np.arange(len(keep)), rng.choice(len(keep), k, replace=False))))
                    for _ in range(n_ctl)])
    ev_ctl = np.array([R_net[rng.choice(len(keep), k, replace=False)].mean() for _ in range(n_ctl)])
    h = len(gated) // 2
    return dict(kept=k, of=len(keep), EV_all=R_net.mean(), EV_kept=R_net[keep].mean() if k else np.nan,
                EV_drop=R_net[~keep].mean() if (~keep).any() else np.nan,
                SR_all=sharpe(full), SR_gated=sharpe(gated), h1=sharpe(gated[:h]), h2=sharpe(gated[h:]),
                pct_vs_random_SR=float((ctl < sharpe(gated)).mean()), pct_vs_random_EV=float((ev_ctl < R_net[keep].mean()).mean()))


def leans(S_sym: np.ndarray, d: int, t: dict, r_target: float, last: int):
    P = S_sym[max(0, d - LOOK):d]
    if len(P) < 20:                                     # the pack's MIN_SESSIONS
        return np.nan, np.nan
    Q = TM.ratios(P)
    out = []
    for mode in ("pack", "session"):
        mc = TM.simulate(Q, t["entry"], t["entry"] - t["risk"], t["entry"] + r_target * t["risk"], t["slot"], last,
                         replays=REPLAYS, seed=19, mode=mode)
        out.append(TM.lean(mc, r_target))
    return out


def run_stocks(lines, rows, rng):
    z = stocks()
    disc = z["dates"] < np.datetime64(HOLD_STOCKS)
    days = pd.DatetimeIndex(np.unique(z["dates"][disc]))
    f, sl, en, rk, R, _ = E.run_fast(z["S"], cell_rule((15, ("or_mid", 0.0), 1.0, 0.0)))
    ok = f & disc & (z["pclose"] >= 5)
    idx = np.flatnonzero(ok)
    tf = pd.DataFrame(dict(i=idx, date=z["dates"][idx], slot=sl[idx], rank=np.nan_to_num(z["rank"][idx])))
    tf = tf.sort_values(["date", "slot", "rank"], ascending=[True, True, False]).groupby("date").head(3)
    sym = z["sym"]
    starts = {s: np.flatnonzero(sym == s)[0] for s in np.unique(sym)}
    L = []
    for i in tf.i.to_numpy():
        s = sym[i]
        S_sym = z["S"][sym == s]
        d = i - starts[s]
        t = dict(entry=en[i], risk=rk[i], slot=int(sl[i]))
        L.append(leans(S_sym, d, t, 1.0, 77))
    L = np.array(L, float)
    sel = tf.i.to_numpy()
    cost = z["S"][sel, sl[sel], E.SP] / rk[sel]          # Switch CFD; real-share below
    for cname, c in (("real-share", 0.02 / rk[sel]), ("Switch CFD", cost)):
        Rn = R[sel] - c
        valid = np.isfinite(L[:, 0])
        for k, arm in enumerate(("PACK TM", "SESSION TM")):
            keep = valid & (L[:, k] >= 0.05)
            st = gate_stats(Rn[valid], z["dates"][sel][valid], keep[valid], days, rng)
            rows.append(dict(source="stocks", cost=cname, arm=arm, **st))
            lines.append(f"  stocks {cname:<10} {arm:<10} kept {st['kept']:>4}/{st['of']}  EV kept {st['EV_kept']:+.3f}R "
                         f"dropped {st['EV_drop']:+.3f}R (all {st['EV_all']:+.3f})  SR all {st['SR_all']:+.2f} -> gated "
                         f"{st['SR_gated']:+.2f} (H1 {st['h1']:+.2f} H2 {st['h2']:+.2f})  vs random drop: SR pctile "
                         f"{100 * st['pct_vs_random_SR']:.0f}, EV pctile {100 * st['pct_vs_random_EV']:.0f}")
    lines.append(f"  correlation of TM lean with realised R: PACK {np.corrcoef(L[np.isfinite(L[:, 0]), 0], R[sel][np.isfinite(L[:, 0])])[0, 1]:+.3f}, "
                 f"SESSION {np.corrcoef(L[np.isfinite(L[:, 1]), 1], R[sel][np.isfinite(L[:, 1])])[0, 1]:+.3f}")


def run_nas(lines, rows, rng):
    dd, S = oanda("NAS100USD")
    m = dd < np.datetime64(HOLD_OANDA)
    dd, S = dd[m], S[m]
    days = pd.DatetimeIndex(dd)
    f, sl, en, rk, R, _ = E.run_fast(S, cell_rule((60, ("atr", 1.0), np.inf, 0.0), cents=False))
    idx = np.flatnonzero(f)
    L = np.array([leans(S, d, dict(entry=en[d], risk=rk[d], slot=int(sl[d])), 3.0, 76) for d in idx], float)
    Rn = R[idx] - en[idx] * 0.64 / 1e4 / rk[idx]
    valid = np.isfinite(L[:, 0])
    for k, arm in enumerate(("PACK TM", "SESSION TM")):
        keep = valid & (L[:, k] >= 0.05)
        st = gate_stats(Rn[valid], dd[idx][valid], keep[valid], days, rng)
        rows.append(dict(source="NAS100 (exploratory)", cost="Switch CFD", arm=arm, **st))
        lines.append(f"  NAS100 OR60 survivor [EXPLORATORY, TM at a 3R reference] {arm:<10} kept {st['kept']}/{st['of']}  "
                     f"EV kept {st['EV_kept']:+.3f}R dropped {st['EV_drop']:+.3f}R  SR {st['SR_all']:+.2f} -> {st['SR_gated']:+.2f}  "
                     f"vs random drop SR pctile {100 * st['pct_vs_random_SR']:.0f}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(19)
    lines, rows = ["FAMILY C (pre-registered): Time Machine verdict as a trade gate, event set fixed, vs random drop"], []
    run_stocks(lines, rows, rng)
    run_nas(lines, rows, rng)
    txt = "\n".join(lines)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    pd.DataFrame(rows).to_csv(OUT / "cells.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
