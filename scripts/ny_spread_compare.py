"""NY-session spread comparison across venues (2026-12-23, user: "test the NY also").

Sampler (one process per venue): every --every seconds between --start and --end UTC, read ONE tick per symbol
(symbol_info_tick only: no history pulls, safe on shared bridges, never shutdown()) and append
ts_utc, venue, symbol, bid, ask, spread_bp to a CSV.

Report: merge the venue CSVs, add the measured round-trip commission (bp of notional) and print medians by
NY hour and for the windows the live bots trade in.

    python scripts/ny_spread_compare.py sample --port 18812 --venue IC --syms XAUUSD,USTEC,BTCUSD,XAUEUR \
        --start 13:25 --end 21:10 --out data/v5_runs/ny_spread/IC.csv
    python scripts/ny_spread_compare.py report data/v5_runs/ny_spread/*.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# measured round-trip commission in bp of notional (2026-12-22/23 deal history); gold is per-oz so priced below
COMM_GOLD_USD_PER_OZ = {"IC": 0.07, "RAW": 0.07, "CLASSIC": 0.0, "FP": 0.05}   # FP: $4.30 on 0.86 lot, once at entry
COMM_BP = {("RAW", "USTEC"): 0.254}          # $0.70/lot on USTEC, charged once
BASE = {"XAUUSDs": "XAUUSD", "USTECs": "USTEC", "BTCUSDs": "BTCUSD", "XAUEURs": "XAUEUR", "NDX100": "USTEC"}   # FP names the Nasdaq NDX100


def _utc_today(hm: str) -> float:
    h, m = map(int, hm.split(":"))
    now = datetime.now(timezone.utc)
    return now.replace(hour=h, minute=m, second=0, microsecond=0).timestamp()


def sample(a) -> int:
    from mt5linux import MetaTrader5  # noqa: PLC0415
    t0, t1 = _utc_today(a.start), _utc_today(a.end)
    if time.time() < t0:
        time.sleep(t0 - time.time())
    m = MetaTrader5(host="localhost", port=a.port)
    if not m.initialize():
        print("init failed", m.last_error()); return 1
    syms = a.syms.split(",")
    for s in syms:
        m.symbol_select(s, True)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    new = not out.exists()
    with out.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["ts_utc", "venue", "symbol", "bid", "ask", "spread_bp", "tick_age_s"])
        while time.time() < t1:
            nxt = time.time() + a.every
            for s in syms:
                try:
                    t = m.symbol_info_tick(s)
                except Exception as e:  # bridge hiccup: skip this round, keep going
                    print(f"{datetime.now(timezone.utc):%H:%M:%S} {s} tick error {e}", file=sys.stderr); continue
                if t is None or t.bid <= 0 or t.ask <= 0:
                    continue
                mid = (t.bid + t.ask) / 2
                w.writerow([datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), a.venue, BASE.get(s, s),
                            t.bid, t.ask, round((t.ask - t.bid) / mid * 1e4, 4), ""])
            f.flush()
            time.sleep(max(0.0, nxt - time.time()))
    return 0


def report(paths) -> int:
    import pandas as pd  # noqa: PLC0415
    d = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)
    d["ts"] = pd.to_datetime(d["ts_utc"])
    d["ny"] = d["ts"].dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    mid = (d["bid"] + d["ask"]) / 2
    gold_comm = d["venue"].map(COMM_GOLD_USD_PER_OZ).fillna(0.0)
    d["comm_bp"] = [COMM_BP.get((v, s), 0.0) for v, s in zip(d["venue"], d["symbol"])]
    g = d["symbol"].eq("XAUUSD")
    d.loc[g, "comm_bp"] = gold_comm[g] / mid[g] * 1e4
    d["allin_bp"] = d["spread_bp"] + d["comm_bp"]
    venues = [v for v in ("IC", "FP", "RAW", "CLASSIC") if v in set(d["venue"])]
    print(f"NY-SESSION SPREADS {d['ny'].min():%Y-%m-%d %H:%M}..{d['ny'].max():%H:%M} NY, "
          f"{len(d):,} ticks; all-in = spread + measured round-trip commission (bp of notional)\n")
    wins = {"08:25-08:45 (US data)": ("08:25", "08:45"), "09:30-10:30 (NAS ORB range)": ("09:30", "10:30"),
            "10:30-15:30 (ORB entry window)": ("10:30", "15:30"), "15:50-16:00 (NAS exit)": ("15:50", "16:00"),
            "16:00-16:30 (gold reversal)": ("16:00", "16:30"), "whole sample": ("00:00", "23:59")}
    for sym in ["XAUUSD", "USTEC", "BTCUSD", "XAUEUR"]:
        s = d[d["symbol"] == sym]
        if s.empty:
            continue
        print(f"== {sym}  median all-in bp (p90 spread bp)")
        print(f"  {'window':32s}" + "".join(f"{v:>20s}" for v in venues))
        for name, (lo, hi) in wins.items():
            hm = s["ny"].dt.strftime("%H:%M")
            x = s[(hm >= lo) & (hm < hi)]
            cells = []
            for v in venues:
                y = x[x["venue"] == v]
                cells.append(f"{y['allin_bp'].median():8.3f} ({y['spread_bp'].quantile(.9):6.3f})" if len(y) else f"{'-':>20s}")
            print(f"  {name:32s}" + "".join(f"{c:>20s}" for c in cells))
        print("  by NY hour (median all-in bp):")
        h = s.assign(hr=s["ny"].dt.hour).groupby(["hr", "venue"])["allin_bp"].median().unstack()
        print("  " + h.reindex(columns=venues).round(3).to_string().replace("\n", "\n  "))
        print()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--port", type=int, required=True)
    s.add_argument("--venue", required=True)
    s.add_argument("--syms", required=True)
    s.add_argument("--start", default="13:25")
    s.add_argument("--end", default="21:10")
    s.add_argument("--every", type=float, default=60.0)
    s.add_argument("--out", required=True)
    r = sub.add_parser("report")
    r.add_argument("paths", nargs="+")
    a = ap.parse_args()
    return sample(a) if a.cmd == "sample" else report(a.paths)


if __name__ == "__main__":
    sys.exit(main())
