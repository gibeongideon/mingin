#!/usr/bin/env python3
"""Free daily OHLCV for the day-trader-skill Family B/D tests (data/v5_runs/dts/PREREG.md).

Universe: current S&P 500 members (github.com/datasets/s-and-p-500-companies; SURVIVORSHIP BIAS in favour of
the rules, noted in every report) + SPY + the 11 SPDR sector ETFs (benchmarks).
Source: Yahoo v8 chart, period1=2000-01-01..now, interval=1d (NOT range=max: Yahoo silently downgrades that to
3-month bars for stocks and 1-month for SPY; the 2026-12-06 download was quarterly and is discarded), split/dividend-ADJUSTED OHLC (adjclose ratio applied to O/H/L).
Stooq blocks scripted access (JS challenge, 2026-12-06). Polite: one request per 0.4 s, cached per ticker.

    .venv/bin/python scripts/fetch_daily_free.py          # -> data/daily_free/<TICKER>.parquet
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "daily_free"
UA = {"User-Agent": "Mozilla/5.0 (research-script/1.0)"}
SECTORS = ["XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "XLRE", "XLC"]
SECTOR_ETF = {"Information Technology": "XLK", "Financials": "XLF", "Health Care": "XLV",
              "Consumer Discretionary": "XLY", "Consumer Staples": "XLP", "Energy": "XLE", "Industrials": "XLI",
              "Materials": "XLB", "Utilities": "XLU", "Real Estate": "XLRE", "Communication Services": "XLC"}


def get(url: str) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45).read()


def universe() -> pd.DataFrame:
    f = OUT / "_universe.csv"
    if f.exists():
        return pd.read_csv(f)
    u = pd.read_csv(io.BytesIO(get("https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/"
                                   "constituents.csv")))
    u["etf"] = u["GICS Sector"].map(SECTOR_ETF)
    OUT.mkdir(parents=True, exist_ok=True)
    u.to_csv(f, index=False)
    return u


def fetch(t: str) -> bool:
    f = OUT / f"{t}.parquet"
    if f.exists():
        return True
    y = t.replace(".", "-")
    try:
        doc = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{y}?period1=946684800"
                             f"&period2={int(time.time()) + 86400}&interval=1d&includeAdjustedClose=true"))
        r = doc["chart"]["result"][0]
        if r["meta"].get("dataGranularity") != "1d":
            raise ValueError(f"granularity {r['meta'].get('dataGranularity')}")
        q = r["indicators"]["quote"][0]
        adj = r["indicators"]["adjclose"][0]["adjclose"]
        d = pd.DataFrame(dict(open=q["open"], high=q["high"], low=q["low"], close=q["close"], volume=q["volume"],
                              adjclose=adj), index=pd.to_datetime(r["timestamp"], unit="s").normalize())
        d = d.dropna(subset=["close", "adjclose"])
        k = d.adjclose / d.close
        for c in ("open", "high", "low", "close"):
            d[c] = d[c] * k
        d = d[~d.index.duplicated(keep="last")].drop(columns="adjclose")
        gap = d.index.to_series().diff().dt.days.median()
        if len(d) < 20 or gap > 3:
            raise ValueError(f"not daily: {len(d)} bars, median gap {gap} days")
        d.to_parquet(f)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  {t}: {type(exc).__name__} {exc}")
        return False
    finally:
        time.sleep(0.4)


def main() -> int:
    u = universe()
    ticks = ["SPY", "QQQ", *SECTORS, *u.Symbol.tolist(), *sys.argv[1:]]   # extra tickers (e.g. PTR names)
    ok = 0
    for i, t in enumerate(ticks):
        ok += fetch(t)
        if i % 50 == 0:
            print(f"  {i}/{len(ticks)} ok {ok}", flush=True)
    print(f"done: {ok}/{len(ticks)} tickers in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
