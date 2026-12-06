#!/usr/bin/env python3
"""Family B2 of the day-trader-skill study: the pack's daily tags as a PRE-FILTER on the stock ORB.

Event set FIXED = the Family A default cell on Switch CFD stocks (OR15, or_mid, 1R), DISCOVERY < 2025-11-06,
before the 3/day cap (the filter changes which names compete for the 3 slots, so the cap is applied after).
Tag on the PRIOR session close from the pack's own scan.py::find_setups on the trailing 63 session closes
(Switch closes at 15:55 NY). Control: 1,000 random same-count filters on the same event set.
Costs: real-share $0.02/share and Switch CFD bar spread.

    .venv/bin/python scripts/dts_family_b2.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402
from scripts.dts_family_a import HOLD_STOCKS, cell_rule, sharpe, stocks  # noqa: E402
from scripts.dts_family_b import TAGS, tag_matrix  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "dts" / "family_b"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    z = stocks()
    S, sym, dates = z["S"], z["sym"], z["dates"]
    tags = np.zeros((len(S), len(TAGS)), bool)
    for s in np.unique(sym):
        ix = np.flatnonzero(sym == s)
        tm = tag_matrix(S[ix, -1, E.C])
        tags[ix[1:]] = tm[:-1]                          # tag known at the PRIOR close
    disc = dates < np.datetime64(HOLD_STOCKS)
    days = pd.DatetimeIndex(np.unique(dates[disc]))
    f, sl, en, rk, R, _ = E.run_fast(S, cell_rule((15, ("or_mid", 0.0), 1.0, 0.0)))
    base = f & disc & (z["pclose"] >= 5)
    rng = np.random.default_rng(19)
    lines = ["FAMILY B2: pack daily tags (prior close) as a pre-filter on the stock ORB default cell, vs random filters"]

    def book(mask, cost):
        idx = np.flatnonzero(mask)
        tf = pd.DataFrame(dict(date=dates[idx], slot=sl[idx], rank=np.nan_to_num(z["rank"][idx]),
                               Rn=R[idx] - cost[idx]))
        tf = tf.sort_values(["date", "slot", "rank"], ascending=[True, True, False]).groupby("date").head(3)
        return (tf.groupby("date").Rn.sum() * 0.01).reindex(days).fillna(0.0), tf.Rn.mean()

    costs = {"real-share": np.where(f, 0.02 / np.where(f, rk, 1), 0),
             "Switch CFD": np.where(f, S[np.arange(len(S)), np.clip(sl, 0, 77), E.SP] / np.where(f, rk, 1), 0)}
    for cname, cost in costs.items():
        r0, ev0 = book(base, cost)
        lines.append(f"\n {cname}: all ORB triggers -> SR {sharpe(r0):+.2f}, EV {ev0:+.3f}R")
        for k, nm in enumerate(TAGS):
            m = base & tags[:, k]
            n = int(m.sum())
            if n < 30:
                lines.append(f"  {nm:<16} only {n} tagged triggers"); continue
            r, ev = book(m, cost)
            pool = np.flatnonzero(base)
            ctl = []
            for _ in range(1000):
                mm = np.zeros(len(S), bool)
                mm[rng.choice(pool, n, replace=False)] = True
                ctl.append(sharpe(book(mm, cost)[0]))
            ctl = np.array(ctl)
            h = len(r) // 2
            lines.append(f"  {nm:<16} n {n:>5}  EV {ev:+.3f}R  SR {sharpe(r):+.2f} (H1 {sharpe(r[:h]):+.2f} H2 {sharpe(r[h:]):+.2f})"
                         f"  random-filter pctile {100 * (ctl < sharpe(r)).mean():.0f} (median {np.median(ctl):+.2f})")
    txt = "\n".join(lines)
    print(txt)
    (OUT / "b2_report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
