#!/usr/bin/env python3
"""Feed-freshness probe (2026-12-16): once a minute, how OLD is the newest tick on every bridge?

Broker stamps are NY+7 (UTC+2 winter / UTC+3 summer) and were measured within 0.5 s of the NTP host, but
a busy terminal can show STALE quotes (gold 135-153 s old on 2026-12-16 15:16 UTC). Minute-precise bots
(NY-15h reversal, NAS ORB, PDH) act on whatever the terminal shows, so this logs the age per bridge.
Read-only; never calls shutdown(). Appends data/v5_runs/feed_lag.csv: utc, port, symbol, age_s, bid.
    python scripts/feed_lag_probe.py            # one sample per bridge
    python scripts/feed_lag_probe.py --report   # summary of the log
"""
import csv, sys, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "data" / "v5_runs" / "feed_lag.csv"
PROBES = [(18815, "XAUUSDs"), (18815, "USTECs"), (18822, "USTECs"), (18823, "XAUUSD"), (18821, "XAUUSD")]


def report():
    import pandas as pd
    d = pd.read_csv(LOG, parse_dates=["utc"])
    g = d.groupby(["port", "symbol"]).age_s
    print(f"{len(d)} samples {d.utc.min():%F %H:%M} .. {d.utc.max():%F %H:%M} UTC")
    print(pd.DataFrame({"median": g.median(), "p99": g.quantile(0.99), "max": g.max(),
                        "share>10s": g.apply(lambda s: (s > 10).mean())}).round(2).to_string())
    bad = d[d.age_s > 10]
    if len(bad):
        print("stale samples (>10 s):\n" + bad.tail(20).to_string(index=False))


def main():
    if "--report" in sys.argv:
        return report()
    from mt5linux import MetaTrader5
    rows, seen = [], {}
    for port, sym in PROBES:
        try:
            m = seen.get(port) or MetaTrader5(port=port)
            if port not in seen:
                m.initialize(); seen[port] = m
            m.symbol_select(sym, True)
            t = m.symbol_info_tick(sym)
            now = time.time()
            raw = int(t.time_msc) / 1000 - now
            age = -(raw - round(raw / 3600) * 3600)
            rows.append([datetime.now(timezone.utc).strftime("%F %T"), port, sym, round(age, 2), t.bid])
        except Exception as e:  # noqa: BLE001
            rows.append([datetime.now(timezone.utc).strftime("%F %T"), port, sym, "", f"ERR {e}"[:60]])
    new = not LOG.exists()
    with LOG.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["utc", "port", "symbol", "age_s", "bid"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
