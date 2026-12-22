#!/usr/bin/env python3
"""Read-only index spread sampler: raw 40082929 (18823) vs classic 40080430 (18815), once a minute (2026-12-22).
For §3gb: are the Nikkei / Hang Seng / CAC / Stoxx / ASX cheap enough at their OWN cash open on the raw account?
One server-side eval per bridge per minute (no bulk pulls). Never calls shutdown(), never trades.
    python scripts/spread_sampler.py --hours 26
    python scripts/spread_sampler.py --report
"""
from __future__ import annotations

import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "v5_runs" / "orb_own_open" / "spreads.csv"
SETS = {
    18823: ["JPN225", "HKG33", "F40", "STOXX50", "AUS200", "ESP35", "NL25", "DE40", "USTEC",
            "JP225.H7", "FRA40.F7", "EU50.H7"],
    18815: ["JPN225s", "HKG33s", "F40s", "STOXX50s", "AUS200s", "ESP35s", "DE40s", "USTECs"],
}
CODE = """
import MetaTrader5 as _m, json as _j
def _spr(names):
    out = []
    for n in names:
        _m.symbol_select(n, True)
        t = _m.symbol_info_tick(n)
        if t is not None and t.bid > 0 and t.ask > 0:
            out.append([n, int(t.time), float(t.bid), float(t.ask)])
    return _j.dumps(out)
"""
# local cash-open windows in UTC (winter 2026-27): the OR hour plus the 6 h entry window
WINDOWS = {"JPN225": (0, 6.5), "JP225.H7": (0, 6.5), "HKG33": (1.5, 8), "AUS200": (23, 29.5),
           "F40": (8, 14.5), "FRA40.F7": (8, 14.5), "STOXX50": (8, 14.5), "EU50.H7": (8, 14.5),
           "ESP35": (8, 14.5), "NL25": (8, 14.5), "DE40": (8, 14.5), "USTEC": (14.5, 21)}


def sample(hours: float) -> None:
    from mt5linux import MetaTrader5
    conns = {}
    for port in SETS:
        m = MetaTrader5(host="localhost", port=port)
        m.initialize()
        c = m._MetaTrader5__conn
        c.execute(CODE)
        conns[port] = (m, c)
    new = not OUT.exists()
    end = time.time() + hours * 3600
    with open(OUT, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["utc", "port", "symbol", "tick_time", "bid", "ask", "spread_bp"])
        while time.time() < end:
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            for port, names in SETS.items():
                try:
                    rows = json.loads(conns[port][1].eval(f"_spr({names!r})"))
                except Exception as e:  # a slow bridge must not end the run
                    print(f"{now} {port} error {e!r}", flush=True)
                    continue
                for n, tt, b, a in rows:
                    w.writerow([now, port, n, tt, b, a, round((a - b) / ((a + b) / 2) * 1e4, 4)])
            fh.flush()
            time.sleep(60 - time.time() % 60)


def report() -> None:
    import pandas as pd
    d = pd.read_csv(OUT, parse_dates=["utc"])
    d["base"] = d.symbol.str.rstrip("s").where(d.port == 18815, d.symbol)
    h = d.utc.dt.hour + d.utc.dt.minute / 60
    rows = []
    for base, g in d.groupby("base"):
        lo, hi = WINDOWS.get(base, (0, 24))
        hh = h[g.index]
        inwin = ((hh >= lo) & (hh < hi)) | ((hh + 24 >= lo) & (hh + 24 < hi))
        for port, gg in g[inwin].groupby("port"):
            gg = gg[gg.tick_time.diff().fillna(1) != 0] if len(gg) > 5 else gg   # drop frozen (no new tick) rows
            if len(gg):
                rows.append(dict(index=base, account="raw 2929" if port == 18823 else "classic 0430", n=len(gg),
                                 median_bp=gg.spread_bp.median(), p90_bp=gg.spread_bp.quantile(0.9),
                                 open_hour_bp=gg.spread_bp.iloc[:60].median()))
    print(pd.DataFrame(rows).round(3).sort_values(["index", "account"]).to_string(index=False))


if __name__ == "__main__":
    if "--report" in sys.argv:
        report()
    else:
        sample(float(sys.argv[sys.argv.index("--hours") + 1]) if "--hours" in sys.argv else 26)
