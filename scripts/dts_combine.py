#!/usr/bin/env python3
"""Phase 3 of the day-trader-skill study: combine the survivors with what we already run.

Sleeves (daily net returns, each scaled to 10% annual vol before combining; equal risk = equal weight):
  BOOK   live XAU+BTC champion book (scripts/v5_basket_challenge.py::build, classes xau/crypto)
  PDH    gold prior-day-high buy-stop (data/v5_runs/intraday_day_signal/pdh_trades.parquet, `ret`)
  NAS    NAS100 ORB OR60_atr1_EOD_v0 (Family A survivor; passed discovery + holdout), Switch USTEC 0.64bp
  BTCO   BTC ORB with the same cell (EXPLORATORY: holdout net +0.22, negative at 2x cost), Switch 4.08bp
Reports the correlation matrix, Sharpe/maxDD for each combination, the matched-vol paired t of each combination
against BOOK alone, the 2025-11-14+ holdout slice, and the path-to-3 arithmetic.

    .venv/bin/python scripts/dts_combine.py
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402
from scripts.dts_family_a import cell_rule, index_book, sharpe  # noqa: E402
from scripts.dts_family_e import BP, NAS_CELL, sessions  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "dts" / "combine"
HOLD = pd.Timestamp("2025-11-14")


def orb_sleeve(sym):
    dd, S = sessions(sym, "America/New_York", 570)
    g, c, _ = index_book(dd, S, E.run_fast(S, cell_rule(NAS_CELL, cents=False)), BP[sym])
    return (g - c).rename(sym)


def book_series():
    import scripts.v5_basket_challenge as B  # noqa: PLC0415
    B.CLASSES = {"xau": ["XAUCHAMP"], "crypto": ["BTC"]}
    B.CLASS_W = None
    _, book, _ = B.build(start="2016-01-01")
    return book.rename("BOOK")


def stats(r):
    r = r.dropna()
    eq = (1 + r).cumprod()
    return sharpe(r), float((eq / eq.cummax() - 1).min())


def paired_t(a, b):
    """Matched-vol paired t: scale a to b's vol, t of the daily difference."""
    a, b = a.align(b, join="inner")
    a = a * (b.std() / a.std())
    d = a - b
    return float(d.mean() / d.std() * np.sqrt(len(d)))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = ["PHASE 3: survivors combined with the live book (each sleeve at 10% vol, equal risk)"]
    sl = {"BOOK": book_series()}
    p = pd.read_parquet(ROOT / "data" / "v5_runs" / "intraday_day_signal" / "pdh_trades.parquet")
    sl["PDH"] = p["ret"].rename("PDH")
    sl["NAS"] = orb_sleeve("NAS100USD").rename("NAS")
    sl["BTCO"] = orb_sleeve("BTCUSD").rename("BTCO")
    df = pd.DataFrame(sl)
    df.index = pd.DatetimeIndex(df.index).normalize()
    df = df.groupby(level=0).sum(min_count=1)
    start = max(s.first_valid_index() for s in sl.values())
    df = df.loc[start:].fillna(0.0)
    df = df[df.index.dayofweek < 5]
    lines.append(f"  common window {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d} ({len(df)} weekdays)")
    for k in df:
        s, dd = stats(df[k])
        lines.append(f"  {k:<5} alone: SR {s:+.2f}  maxDD {100 * dd:.1f}% (own vol)")
    z = df / (df.std() * np.sqrt(252)) * 0.10
    lines.append("\n  correlation (daily):\n" + z.corr().round(3).to_string())
    lines.append("\n  combination                  SR full   maxDD   holdout SR   matched-vol t vs BOOK")
    rows = []
    for n in range(1, len(z.columns) + 1):
        for combo in itertools.combinations(z.columns, n):
            if "BOOK" not in combo:
                continue
            r = z[list(combo)].mean(axis=1)
            r = r * (0.10 / (r.std() * np.sqrt(252)))
            s, dd = stats(r)
            sh = sharpe(r[r.index >= HOLD])
            t = paired_t(r, z["BOOK"]) if len(combo) > 1 else 0.0
            rows.append(dict(combo="+".join(combo), SR=s, maxdd=dd, SR_hold=sh, t_vs_book=t))
            lines.append(f"  {'+'.join(combo):<28} {s:+7.2f} {100 * dd:7.1f}%   {sh:+7.2f}      {t:+6.2f}")
    R = pd.DataFrame(rows)
    R.to_csv(OUT / "combos.csv", index=False)
    best = R.sort_values("SR", ascending=False).iloc[0]
    rho = z.corr().values[np.triu_indices(len(z.columns), 1)].mean()
    lines.append(f"\n  PATH TO 3: best combination {best.combo} SR {best.SR:+.2f}. With mean pairwise corr {rho:+.2f}, "
                 f"N equal sleeves of Sharpe s give s*sqrt(N/(1+(N-1)rho)); reaching 3.0 at s = 0.8 needs "
                 f"N = {int(np.ceil((1 - rho) / ((0.8 / 3.0) ** 2 - rho))) if (0.8 / 3.0) ** 2 > rho else 'infinite (corr too high)'} "
                 f"independent sleeves.")
    txt = "\n".join(lines)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    df.to_csv(OUT / "sleeves_daily.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
