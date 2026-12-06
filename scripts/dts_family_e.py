#!/usr/bin/env python3
"""Family E of the day-trader-skill study (data/v5_runs/dts/PREREG.md): TRANSFER of the frozen cell.

Frozen input (VERDICT_DISCOVERY.md): OR60_atr1_EOD_v1.5 = 60-min opening range, stop entry - 1 x ATR(14 session
bars), no target (flat at the session's 15:55-equivalent), trigger bar volume >= 1.5 x OR-bar mean, long-only.
Run on every OANDA M5 instrument at the New York 09:30 open, plus the London 08:00 open for DE30 / UK100 /
XAU (positional slots: entry window open+15 .. open+6h, flat open+6h25).
Cost = Switch census spread in bp of price (2026-11 snapshot). DISCOVERY only (< 2025-11-14).
Also reported, EXPLORATORY: the NAS100 survivor cell OR60_atr1_EOD_v0 on the same panel.
Family test: signed max-stat over instruments (gross bootstrap, net statistic).

    .venv/bin/python scripts/dts_family_e.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402
from scripts.dts_family_a import HOLD_OANDA, cell_rule, family_test, index_book, sharpe  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "dts" / "family_e"
CACHE = ROOT / "data" / "v5_runs" / "dts" / "cache"
BP = {"AU200AUD": 3.41, "AUDJPY": 1.89, "AUDUSD": 2.27, "BCOUSD": 4.70, "BTCUSD": 4.08, "DE30EUR": 0.78,
      "EURGBP": 1.91, "EURJPY": 1.52, "EURUSD": 1.42, "GBPJPY": 1.37, "GBPUSD": 1.27, "JP225USD": 2.47,
      "NAS100USD": 0.64, "NZDUSD": 2.64, "SPX500USD": 1.94, "UK100GBP": 5.59, "US2000USD": 4.68, "US30USD": 0.49,
      "USDCAD": 1.21, "USDCHF": 1.94, "USDJPY": 1.46, "WTICOUSD": 4.06, "XAGUSD": 5.04, "XAUEUR": 1.63,
      "XAUUSD": 0.65}
LONDON = ("DE30EUR", "UK100GBP", "XAUUSD")
FROZEN = (60, ("atr", 1.0), np.inf, 1.5)
NAS_CELL = (60, ("atr", 1.0), np.inf, 0.0)


def sessions(sym, tz, om):
    f = CACHE / f"{sym}_{om}.npz"
    if f.exists():
        z = np.load(f, allow_pickle=True)
        return z["days"], z["S"]
    days, S = E.load_oanda_m5(sym, tz=tz, open_min=om)
    days = np.asarray(days).astype("datetime64[ns]")
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(f, days=days, S=S)
    return days, S


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = [f"FAMILY E (pre-registered transfer, DISCOVERY < {HOLD_OANDA:%Y-%m-%d}): frozen cell OR60_atr1_EOD_v1.5"]
    rows, G, C, G2, C2 = [], {}, {}, {}, {}
    jobs = [(s, "America/New_York", 570, "NY") for s in BP] + [(s, "Europe/London", 480, "LDN") for s in LONDON]
    for sym, tz, om, tag in jobs:
        try:
            dd, S = sessions(sym, tz, om)
        except Exception as exc:  # noqa: BLE001
            lines.append(f"  {sym} {tag}: load failed {exc}"); continue
        m = dd < np.datetime64(HOLD_OANDA)
        dd, S = dd[m], S[m]
        if len(dd) < 500:
            lines.append(f"  {sym} {tag}: only {len(dd)} sessions"); continue
        for cell, store_g, store_c, nm in ((FROZEN, G, C, "frozen"), (NAS_CELL, G2, C2, "nas-cell")):
            g, c, tf = index_book(dd, S, E.run_fast(S, cell_rule(cell, cents=False)), BP[sym])
            key = f"{sym}_{tag}"
            store_g[key], store_c[key] = g, c
            net = g - c
            h = len(net) // 2
            rows.append(dict(cell=nm, inst=key, sessions=len(dd), trades=len(tf), ev=tf.R.mean(), drift=tf.drift.mean(),
                             cost_R=(tf.c_cfd).mean(), SR_gross=sharpe(g), SR_net=sharpe(net), SR_2x=sharpe(g - 2 * c),
                             h1=sharpe(net[:h]), h2=sharpe(net[h:]), start=str(pd.Timestamp(dd[0]).date())))
    R = pd.DataFrame(rows)
    R.to_csv(OUT / "cells.csv", index=False)
    for nm, Gd, Cd in (("frozen OR60_atr1_EOD_v1.5", G, C), ("EXPLORATORY nas-cell OR60_atr1_EOD_v0", G2, C2)):
        Gm = pd.DataFrame(Gd).fillna(0.0)
        Cm = pd.DataFrame(Cd).fillna(0.0)
        lines.append(f"\n{nm}")
        family_test(Gm, Cm, nm, lines)
        sub = R[R.cell == ("frozen" if nm.startswith("frozen") else "nas-cell")].sort_values("SR_net", ascending=False)
        for _, r in sub.iterrows():
            flag = "PASS-candidate" if (r.SR_net > 0 and r.h1 > 0 and r.h2 > 0 and r.SR_2x > 0 and r.ev > r.drift) else ""
            lines.append(f"  {r.inst:<14} {r.start} n {r.trades:>5}  EV {r.ev:+.3f}R (drift {r.drift:+.3f}, cost {r.cost_R:.3f}R)  "
                         f"SR gross {r.SR_gross:+.2f} net {r.SR_net:+.2f} 2x {r.SR_2x:+.2f}  H1 {r.h1:+.2f} H2 {r.h2:+.2f}  {flag}")
    txt = "\n".join(lines)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
