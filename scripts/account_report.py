#!/usr/bin/env python3
"""READ-ONLY per-strategy performance report for one MT5 account (deal history grouped by magic).
Never sends orders, never calls shutdown() (shared bridge).

    ~/miniconda3/envs/envmt5/bin/python scripts/account_report.py --port 18815 [--since 2026-01-01]
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desk import MAGICS, connect  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18815)
    ap.add_argument("--since", default="2025-01-01")
    a = ap.parse_args()
    m = connect(a.port)
    acc = m.account_info()
    print(f"ACCOUNT {acc.login} {acc.server}  trade_mode {acc.trade_mode} ({'DEMO' if acc.trade_mode == 0 else 'REAL'})  "
          f"balance {acc.balance:,.2f}  equity {acc.equity:,.2f}  floating {acc.profit:+,.2f}  margin {acc.margin:,.2f}  "
          f"{acc.currency}")
    t0 = datetime.fromisoformat(a.since).replace(tzinfo=timezone.utc)
    deals = m.history_deals_get(t0, datetime.now(timezone.utc) + timedelta(days=2))
    rows = [dict(time=pd.Timestamp(d.time, unit="s"), magic=int(d.magic), symbol=d.symbol, type=int(d.type),
                 entry=int(d.entry), vol=d.volume, price=d.price, profit=d.profit, swap=d.swap,
                 comm=d.commission, fee=getattr(d, "fee", 0.0), pos=int(d.position_id)) for d in (deals or [])]
    df = pd.DataFrame(rows)
    if df.empty:
        print("no deals")
        return 0
    bal = df[df.type == 2]
    tr = df[df.type.isin([0, 1])].copy()
    tr["net"] = tr.profit + tr.swap + tr.comm + tr.fee
    print(f"history {df.time.min():%Y-%m-%d} -> {df.time.max():%Y-%m-%d}; deposits/credits {bal.profit.sum():+,.2f} "
          f"({len(bal)} balance ops)")
    # closed trades = positions with an exit deal
    pos = tr.groupby("pos").agg(magic=("magic", "first"), symbol=("symbol", "first"), opened=("time", "min"),
                                closed=("time", "max"), net=("net", "sum"), swap=("swap", "sum"),
                                exits=("entry", lambda e: int((e == 1).sum() + (e == 3).sum())))
    closed = pos[pos.exits > 0]
    print(f"\nPER STRATEGY (closed positions; net = profit + swap + commission)")
    print(f"  {'magic':>7} {'strategy':<22} {'symbols':<18} {'trades':>6} {'win%':>5} {'net $':>11} {'swap $':>9} "
          f"{'avg $':>8} {'best':>9} {'worst':>9} {'first':>10} {'last':>10}")
    for mg, g in closed.groupby("magic"):
        print(f"  {mg:>7} {MAGICS.get(mg, '?'):<22} {','.join(sorted(g.symbol.unique()))[:18]:<18} {len(g):>6} "
              f"{100 * (g.net > 0).mean():>5.0f} {g.net.sum():>+11,.2f} {g.swap.sum():>+9,.2f} {g.net.mean():>+8,.2f} "
              f"{g.net.max():>+9,.2f} {g.net.min():>+9,.2f} {g.opened.min():%Y-%m-%d} {g.closed.max():%Y-%m-%d}")
    print(f"  {'':>7} {'TOTAL':<22} {'':<18} {len(closed):>6} {100 * (closed.net > 0).mean():>5.0f} "
          f"{closed.net.sum():>+11,.2f} {closed.swap.sum():>+9,.2f}")
    # monthly by magic
    closed = closed.assign(month=closed.closed.dt.to_period("M"))
    print("\nMONTHLY NET $ BY STRATEGY")
    print(closed.pivot_table(index="month", columns="magic", values="net", aggfunc="sum").fillna(0).round(0).to_string())
    print("\nOPEN POSITIONS")
    for p in (m.positions_get() or []):
        print(f"  {MAGICS.get(int(p.magic), int(p.magic))!s:<22} {p.symbol:<9} {'BUY' if p.type == 0 else 'SELL'} {p.volume:>6} "
              f"@ {p.price_open:<10} now {p.price_current:<10} P/L {p.profit:+,.2f} swap {p.swap:+,.2f} "
              f"opened {pd.Timestamp(p.time, unit='s'):%Y-%m-%d %H:%M}")
    for o in (m.orders_get() or []):
        print(f"  ORDER {MAGICS.get(int(o.magic), int(o.magic))} {o.symbol} type {o.type} @ {o.price_open} vol {o.volume_current}")
    eq = closed.sort_values("closed").set_index("closed").net.cumsum()
    print(f"\nrealised P/L path: peak {eq.max():+,.2f}, trough {eq.min():+,.2f}, max drawdown from peak "
          f"{(eq - eq.cummax()).min():+,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
