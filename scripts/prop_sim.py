#!/usr/bin/env python3
"""Generic prop-challenge simulator for ANY daily return series (wraps scripts/v5_gft_check.py::challenge).

Input: a CSV with a date index and one or more return columns; listed columns are combined at equal risk
(each scaled to 10% vol, then averaged). Rules presets below; block-bootstrap paths from v5_lab001_check.

    .venv/bin/python scripts/prop_sim.py data/v5_runs/dts/combine/sleeves_daily.csv BOOK
    .venv/bin/python scripts/prop_sim.py data/v5_runs/dts/combine/sleeves_daily.csv BOOK,NAS --firm ftmo
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from v5_gft_check import challenge  # noqa: E402

FIRMS = {
    "goat2step": dict(targets=(0.10, 0.05), daily=0.03, maxloss=0.08, split=0.80, consistency=0.40),
    "ftmo": dict(targets=(0.10, 0.05), daily=0.05, maxloss=0.10, split=0.80, consistency=1.0),
    "fp2step5": dict(targets=(0.08, 0.05), daily=0.05, maxloss=0.10, split=0.80, consistency=1.0),
}


def combined(csv: str, cols: list[str]) -> np.ndarray:
    df = pd.read_csv(csv, index_col=0, parse_dates=True)[cols].fillna(0.0)
    z = df / (df.std() * np.sqrt(252)) * 0.10
    r = z.mean(axis=1)
    return (r * (0.10 / (r.std() * np.sqrt(252)))).to_numpy()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("cols", help="comma list of columns, combined at equal risk")
    ap.add_argument("--firm", default="goat2step", choices=list(FIRMS))
    ap.add_argument("--dials", default="0.05,0.07,0.09,0.12")
    a = ap.parse_args()
    r = combined(a.csv, a.cols.split(","))
    sd = r.std() * np.sqrt(252)
    rules = FIRMS[a.firm]
    print(f"{a.cols} on {a.firm} {rules}: Sharpe {r.mean() / r.std() * np.sqrt(252):+.2f}")
    print(f"  {'dial':>5} {'guard':>8} {'pass%':>6} {'med mo':>7} {'day%':>6} {'dd%':>6} {'time%':>6}")
    for dial in (float(x) for x in a.dials.split(",")):
        for gname, g, s in (("none", None, 0.0), ("2.0%", 0.02, 0.002)):
            pr, mo, dy, dd, tm = challenge(r, sd, dial, g, s, False, False, rules=rules)
            print(f"  {100 * dial:>4.0f}% {gname:>8} {pr:>6.1f} {mo:>7.1f} {dy:>6.1f} {dd:>6.1f} {tm:>6.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
