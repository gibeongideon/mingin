#!/usr/bin/env python3
"""Round 5 data pull (PREREG ROUND 5): Switch M5 bars + per-bar spread for every OANDA panel instrument, from the
RAW account bridge and the CLASSIC account bridge, plus the raw account's measured commission per lot.

Read-only: copy_rates / symbol_info / history_deals only. Never calls shutdown() (shared bridges).
    python scripts/rev16_pull_switch.py            -> data/rev15_switch/{raw,classic}/<PANEL>_M5.parquet + meta.json
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "rev15_switch"
ACCTS = {"raw": (18823, ""), "classic": (18822, "s")}
# panel name -> candidate Switch base names (suffix appended per account)
CAND = {
    "XAUUSD": ["XAUUSD"], "XAGUSD": ["XAGUSD"], "XAUEUR": ["XAUEUR"],
    "EURUSD": ["EURUSD"], "GBPUSD": ["GBPUSD"], "USDJPY": ["USDJPY"], "AUDUSD": ["AUDUSD"], "USDCAD": ["USDCAD"],
    "USDCHF": ["USDCHF"], "NZDUSD": ["NZDUSD"], "EURJPY": ["EURJPY"], "GBPJPY": ["GBPJPY"], "EURGBP": ["EURGBP"],
    "AUDJPY": ["AUDJPY"], "BTCUSD": ["BTCUSD"], "SPX500USD": ["US500", "SPX500"], "NAS100USD": ["USTEC", "NAS100"],
    "US30USD": ["US30"], "US2000USD": ["US2000", "RUSSELL", "US2K"], "UK100GBP": ["UK100"],
    "DE30EUR": ["DE40", "GER40", "DE30", "GER30"], "JP225USD": ["JP225", "JPN225"], "AU200AUD": ["AUS200", "AU200"],
    "WTICOUSD": ["WTI", "USOIL", "XTIUSD"], "BCOUSD": ["BRENT", "UKOIL", "XBRUSD"],
}


def main():
    from mt5linux import MetaTrader5
    meta = {}
    for acct, (port, suf) in ACCTS.items():
        m = MetaTrader5(port=port)
        m.initialize()
        d = OUT / acct
        d.mkdir(parents=True, exist_ok=True)
        meta[acct] = {"symbols": {}}
        for panel, names in CAND.items():
            for base in names:
                sym = base + suf
                if not m.symbol_select(sym, True):
                    continue
                time.sleep(0.3)
                info = m.symbol_info(sym)
                r = m.copy_rates_from_pos(sym, m.TIMEFRAME_M5, 0, 50000)
                if info is None or r is None or len(r) == 0:
                    continue
                df = pd.DataFrame({k: [x[i] for x in r] for i, k in enumerate(
                    ("time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"))})
                df["point"] = info.point
                df.to_parquet(d / f"{panel}_M5.parquet")
                meta[acct]["symbols"][panel] = dict(symbol=sym, n=len(df), contract=info.trade_contract_size,
                                                    first=str(pd.to_datetime(df.time.min(), unit="s")),
                                                    profit_ccy=info.currency_profit, base_ccy=info.currency_base)
                print(acct, panel, sym, len(df), flush=True)
                break
            else:
                print(acct, panel, "NOT FOUND", flush=True)
        # measured commission per lot per side (deal history, last 120 days)
        to = datetime.now(timezone.utc) + timedelta(days=1)
        deals = m.history_deals_get(to - timedelta(days=120), to) or []
        com = {}
        for x in deals:
            if x.volume > 0 and x.symbol:
                com.setdefault(x.symbol, []).append(x.commission / x.volume)
        meta[acct]["commission_per_lot_side"] = {k: float(pd.Series(v).median()) for k, v in com.items()}
        print(acct, "commission/lot/side:", meta[acct]["commission_per_lot_side"], flush=True)
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1, default=str))


if __name__ == "__main__":
    main()
