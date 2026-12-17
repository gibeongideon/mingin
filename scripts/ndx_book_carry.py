#!/usr/bin/env python3
"""NDX back in the book? (data/v5_runs/ndx_book/PREREG.md) XAU+BTC vs XAU+BTC+NDX, WITH Switch carry,
each combined with the NAS100 ORB and the gold 16:00 reversal, on challenge and funded-stage objectives.

    python scripts/ndx_book_carry.py   -> data/v5_runs/ndx_book/report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import scripts.v5_basket_challenge as B  # noqa: E402
import scripts.rev15_panel as panel  # noqa: E402
from src.evaluation.controls import paired_t  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "ndx_book"
# Switch long carry, %/yr, measured live 2026-12-17 (bridges 18822/18823, identical)
CARRY = {"XAUCHAMP": 6.63, "BTC": 15.0, "NDX": 5.59}
L: list[str] = []
_orig = B._load_asset
_carry_on = {"v": True}


def out(s=""):
    print(s, flush=True); L.append(s)


def load_with_carry(sym):
    """Same as v5_basket_challenge._load_asset, plus carry charged on the (long-only) position each bar."""
    live_pos, net = _orig(sym)
    if not _carry_on["v"]:
        return live_pos, net
    if sym == "XAUCHAMP":
        df = B.load_h4(); ann = B.ANN_H4
    else:
        df = pd.read_csv(ROOT / f"data/{sym}_D1_long.csv", parse_dates=["time"], index_col="time").sort_index()
        df = df[~df.index.duplicated(keep="last")]; ann = 252
    pos = live_pos.reindex(df.index).shift(1).fillna(0.0)
    carry = (pos.abs() * CARRY[sym] / 100.0 / ann).resample("D").sum()
    carry = carry[carry.index.dayofweek < 5].reindex(net.index).fillna(0.0)
    return live_pos, net - carry


B._load_asset = load_with_carry


def book(classes: dict) -> pd.Series:
    B.CLASSES = classes; B.CLASS_W = None
    _, bk, _ = B.build(start="2016-01-01")
    return bk


sr = lambda s: float(s.mean() / s.std() * np.sqrt(252))  # noqa: E731


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    live = pd.read_csv(ROOT / "data/v5_runs/dts/combine/sleeves_daily.csv", index_col=0, parse_dates=True)
    r3 = pd.read_csv(ROOT / "data/v5_runs/reversal15/round3_daily.csv", index_col=0, parse_dates=True)
    S = {}
    for carry in (False, True):
        _carry_on["v"] = carry
        tag = "carry" if carry else "nocarry"
        S[f"A_{tag}"] = book({"xau": ["XAUCHAMP"], "crypto": ["BTC"]})
        S[f"B_{tag}"] = book({"xau": ["XAUCHAMP"], "crypto": ["BTC"], "eq_us": ["NDX"]})
        S[f"NDX_{tag}"] = book({"eq_us": ["NDX"]})
    D = pd.DataFrame(S).join(live[["BOOK", "NAS"]], how="left").join(r3[["REV_B"]], how="left")
    end = min(pd.read_csv(ROOT / "data/NDX_D1_long.csv", usecols=["time"]).time.max(),
              str(B.load_h4().index.max().date()))
    D = D[(D.index >= "2016-01-01") & (D.index <= end)].fillna(0.0)
    out("=" * 104 + f"\nNDX BACK IN THE BOOK? XAU+BTC (A) vs XAU+BTC+NDX (B), Switch carry, 2016-01-01 .. {end}")
    out(f"  carry %/yr on longs: {CARRY}")
    out(f"  sanity: A_nocarry vs live BOOK series corr {D.A_nocarry.corr(D.BOOK):.4f}")
    out("\n  correlations (carry):\n" + D[["A_carry", "B_carry", "NDX_carry", "NAS", "REV_B"]].corr().round(3).to_string())

    eqr = lambda cols: (D[cols] / D[cols].std()).mean(axis=1)  # noqa: E731
    rows = {}
    for tag in ("nocarry", "carry"):
        for nm, cols in ((f"A book only ({tag})", [f"A_{tag}"]), (f"B book only ({tag})", [f"B_{tag}"]),
                         (f"A+NAS+REV_B ({tag})", [f"A_{tag}", "NAS", "REV_B"]),
                         (f"B+NAS+REV_B ({tag})", [f"B_{tag}", "NAS", "REV_B"]),
                         (f"A+NDX+NAS+REV_B 4-equal ({tag})", [f"A_{tag}", f"NDX_{tag}", "NAS", "REV_B"])):
            rows[nm] = eqr(cols)
    out("\n  portfolio                                   Sharpe   2024+    maxDD@10%vol   paired t vs A-counterpart")
    for nm, s in rows.items():
        tag = "carry" if "(carry)" in nm else "nocarry"
        base = rows[f"A book only ({tag})"] if "only" in nm else rows[f"A+NAS+REV_B ({tag})"]
        z = s * (0.10 / (s.std() * np.sqrt(252)))
        eq = (1 + z).cumprod(); mdd = float((eq / eq.cummax() - 1).min())
        pt = paired_t(s, base)[0] if not s.equals(base) else float("nan")
        out(f"  {nm:<42} {sr(s):+6.2f}  {sr(s[s.index >= '2024-01-01']):+6.2f}   {100 * mdd:+7.1f}%      {pt:+.2f}")
    out("\n  by year (Sharpe, carry): " + " ".join(
        f"{y}: A {sr(g[0]):+.1f} B {sr(g[1]):+.1f} |" for y, g in
        ((y, (rows['A+NAS+REV_B (carry)'][rows['A+NAS+REV_B (carry)'].index.year == y],
              rows['B+NAS+REV_B (carry)'][rows['B+NAS+REV_B (carry)'].index.year == y])) for y in range(2016, 2027))))
    out("\n  100K account (10K max DD, 5K daily), WITH carry — funded stage ($/yr, P(maxDD>10K)) and FP 2-step pass:")
    panel.L = L
    for nm in ("A+NAS+REV_B (carry)", "B+NAS+REV_B (carry)", "A+NDX+NAS+REV_B 4-equal (carry)",
               "A book only (carry)", "B book only (carry)"):
        panel.acct(rows[nm], nm)
    pd.DataFrame(rows).to_csv(OUT / "portfolios_daily.csv")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
