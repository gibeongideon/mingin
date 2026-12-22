#!/usr/bin/env python3
"""Free HistData.com 1-minute index-CFD bars -> data/histdata/<SYM>_M1.parquet (2026-12-21, ORB own-open round).

HistData stamps are EST WITHOUT daylight saving (fixed UTC-5); this stores UTC epoch seconds.
Yearly zips for past years, monthly zips for the current year. One request at a time, 2 s apart.
    .venv/bin/python scripts/fetch_histdata.py FRXEUR ETXEUR HKXHKD NSXUSD --from 2010
"""
from __future__ import annotations

import io
import re
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import http.cookiejar
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "histdata"
BASE = "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes"
UA = {"User-Agent": "Mozilla/5.0"}


def fetch(s, sym: str, year: int, month: int | None) -> pd.DataFrame | None:
    url = f"{BASE}/{sym.lower()}/{year}" + (f"/{month}" if month else "")
    page = s.open(urllib.request.Request(url, headers=UA), timeout=60).read().decode(errors="replace")
    tk = re.search(r'id="tk" value="([^"]+)"', page)
    if not tk:
        return None
    form = dict(tk=tk.group(1), date=str(year), datemonth=f"{year}{month:02d}" if month else str(year),
                platform="ASCII", timeframe="M1", fxpair=sym.upper())
    req = urllib.request.Request("https://www.histdata.com/get.php", data=urllib.parse.urlencode(form).encode(),
                                 headers={**UA, "Referer": url})
    body = s.open(req, timeout=120).read()
    if body[:2] != b"PK":
        return None
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    (OUT / "raw" / f"{sym.upper()}_{year}{'%02d' % month if month else ''}.zip").write_bytes(body)
    return parse(io.BytesIO(body))


def parse(src) -> pd.DataFrame:
    z = zipfile.ZipFile(src)
    name = next(n for n in z.namelist() if n.endswith(".csv"))
    d = pd.read_csv(z.open(name), sep=";", header=None, names=["t", "open", "high", "low", "close", "v"])
    ny = pd.to_datetime(d.t, format="%Y%m%d %H%M%S")
    # HistData stamps are New York wall clock WITH daylight saving, not fixed EST (verified 2026-12-22 against OANDA
    # NAS100: summer corr 0.01 at fixed +5h, 0.90 at NY-local; winter 0.97). The fall-back hour is ambiguous: dropped.
    utc = ny.dt.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")
    d = d[utc.notna()].copy()
    # Unit-safe epoch seconds: pandas may parse to datetime64[us], so never use astype(int64)//1e9
    d["time"] = ((utc[utc.notna()].dt.tz_localize(None) - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")).astype("int64")
    return d[["time", "open", "high", "low", "close"]]


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    y0 = int(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 2010
    args = [a for a in args if a != str(y0)]
    OUT.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    s = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    for sym in args:
        parts = []
        jobs = [(y, None) for y in range(y0, now.year)] + [(now.year, m) for m in range(1, now.month + 1)]
        for y, m in jobs:
            raw = OUT / "raw" / f"{sym.upper()}_{y}{'%02d' % m if m else ''}.zip"
            try:
                d = parse(raw) if raw.exists() else fetch(s, sym, y, m)
            except (urllib.error.URLError, OSError, StopIteration) as e:
                d = None
                print(f"{sym} {y}{'-%02d' % m if m else ''}: error {e!r}", flush=True)
            if d is not None and len(d):
                parts.append(d)
                print(f"{sym} {y}{'-%02d' % m if m else ''}: {len(d):,} bars", flush=True)
            else:
                print(f"{sym} {y}{'-%02d' % m if m else ''}: none", flush=True)
            if not raw.exists() or d is None:
                time.sleep(2)
        if parts:
            d = pd.concat(parts).drop_duplicates("time").sort_values("time")
            d.to_parquet(OUT / f"{sym.upper()}_M1.parquet", index=False)
            print(f"== {sym}: {len(d):,} bars {pd.to_datetime(d.time.iloc[0], unit='s')} -> "
                  f"{pd.to_datetime(d.time.iloc[-1], unit='s')}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
