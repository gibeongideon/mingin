#!/usr/bin/env python3
"""Round 6 read-only pull from the Switch CLASSIC account bridge (18822 = 40082928).

  census.csv            every symbol: path, trade_mode, spread (bp), swap long/short (+mode, 3-day), contract, ccy
  d1/<SYM>.parquet      D1 history (up to 5000 bars) for every TRADABLE symbol
  m5/<SYM>.parquet      M5 (50,000 bars) for XAU crosses + BTC proxies (T1c/T2a)
  positions.csv         open positions (swap accrued so far) for the cost audit

All work runs SERVER-side (inside the bridge's Python). Each call returns one JSON string, so a 2,000-symbol
census takes a handful of RPC round trips instead of ~33,000 netref attribute reads. Symbols that were not
already in Market Watch are deselected again after their history is copied, to keep the live terminal lean.

Never trades, never calls shutdown(). Run on the VPS:  python scripts/round6_pull.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "round6"
PORT = 18822
FIELDS = ("time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume")

SERVER_CODE = r'''
import json, time as _t
def _census():
    rows = []
    for s in mt5.symbols_get() or []:
        rows.append(dict(symbol=s.name, path=s.path, trade_mode=s.trade_mode, digits=s.digits, point=s.point,
                         spread_pts=s.spread, bid=s.bid, swap_mode=s.swap_mode, swap_long=s.swap_long,
                         swap_short=s.swap_short, swap3=s.swap_rollover3days, contract=s.trade_contract_size,
                         ccy_base=s.currency_base, ccy_profit=s.currency_profit, vol_min=s.volume_min,
                         select=s.select, desc=s.description))
    return json.dumps(rows)

def _rates(sym, tf, n, was_selected):
    mt5.symbol_select(sym, True)
    r = mt5.copy_rates_from_pos(sym, tf, 0, n)
    if r is None or len(r) == 0:          # history not synced yet for a freshly selected symbol
        _t.sleep(1.5)
        r = mt5.copy_rates_from_pos(sym, tf, 0, n)
    info = mt5.symbol_info(sym)
    extra = dict(bid=info.bid, spread_pts=info.spread) if info else {}
    if not was_selected:
        mt5.symbol_select(sym, False)
    return json.dumps(dict(rows=[] if r is None else [list(map(float, x)) for x in r], **extra))
'''


def main():
    from mt5linux import MetaTrader5
    m = MetaTrader5(port=PORT); m.initialize()
    conn = m._MetaTrader5__conn
    conn.execute(SERVER_CODE)
    (OUT / "d1").mkdir(parents=True, exist_ok=True); (OUT / "m5").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    C = pd.DataFrame(json.loads(conn.eval("_census()")))
    C.to_csv(OUT / "census_raw.csv", index=False)
    print(f"census {len(C)} symbols in {time.time() - t0:.0f}s, {int((C.trade_mode == 4).sum())} full-access", flush=True)
    live = {}
    for i, row in C[C.trade_mode == 4].reset_index(drop=True).iterrows():
        sym = row.symbol
        try:
            d = json.loads(conn.eval(f"_rates({sym!r}, mt5.TIMEFRAME_D1, 5000, {bool(row.select)})"))
            live[sym] = (d.get("bid"), d.get("spread_pts"))
            if d["rows"]:
                pd.DataFrame(d["rows"], columns=FIELDS).to_parquet(OUT / "d1" / f"{sym}.parquet")
        except Exception as e:  # noqa: BLE001
            print("d1 fail", sym, e, flush=True)
        if i % 100 == 0:
            print(f"  d1 {i} {sym} {time.time() - t0:.0f}s", flush=True)
        time.sleep(0.05)
    for sym, (bid, sp) in live.items():          # unselected symbols report bid 0 in the census
        if bid:
            C.loc[C.symbol == sym, ["bid", "spread_pts"]] = [bid, sp]
    C["spread_bp"] = C.spread_pts * C.point / C.bid.where(C.bid > 0) * 1e4
    C.to_csv(OUT / "census.csv", index=False)
    want = [s for s in C.symbol if s.upper().startswith("XAU") or any(k in s.upper() for k in ("IBIT", "MSTR", "COIN", "BITO", "GBTC", "FBTC"))]
    for sym in want:
        try:
            sel = bool(C.loc[C.symbol == sym, "select"].iloc[0])
            d = json.loads(conn.eval(f"_rates({sym!r}, mt5.TIMEFRAME_M5, 50000, {sel})"))
            if d["rows"]:
                pd.DataFrame(d["rows"], columns=FIELDS).to_parquet(OUT / "m5" / f"{sym}.parquet")
        except Exception as e:  # noqa: BLE001
            print("m5 fail", sym, e, flush=True)
    pos = m.positions_get() or []
    pd.DataFrame([dict(symbol=p.symbol, magic=p.magic, volume=p.volume, type=p.type, time=p.time,
                       price_open=p.price_open, swap=p.swap, profit=p.profit) for p in pos]).to_csv(OUT / "positions.csv", index=False)
    print("done; m5 pulled:", want, f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
