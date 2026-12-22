#!/usr/bin/env python3
"""Stream GDELT 2.0 Events (the :00 file of every hour) and keep hourly aggregates + finance/geopolitics URL slugs.
PREREG data/v5_runs/gdelt_news/PREREG.md.   python scripts/gdelt_news_pull.py [--start 2017-01-01] [--workers 6]
Resumable: months already in data/gdelt/agg/ are skipped. Nothing raw is stored.
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/gdelt"
UA = {"User-Agent": "Mozilla/5.0 (research client)"}
ME = {"IS", "IR", "IZ", "SY", "LE", "YM", "SA", "GZ", "WE", "JO"}
RU = {"RS", "UP"}
KW = {"fed": {"fed", "fomc", "powell", "federal-reserve"},
      "infl": {"inflation", "cpi", "prices"},
      "war": {"war", "missile", "missiles", "attack", "attacks", "strike", "strikes", "invasion"},
      "tariff": {"tariff", "tariffs", "sanction", "sanctions"},
      "gold": {"gold", "bullion"}, "dollar": {"dollar", "greenback"}}
KEEP = {"fed", "infl", "tariff", "gold", "dollar"}           # slugs saved for Stage B
TOK = re.compile(r"[a-z]+")


def slug_tokens(url):
    path = url.lower().split("://", 1)[-1].split("/", 1)[-1]
    toks = set(TOK.findall(path))
    if "federal" in toks and "reserve" in toks:
        toks.add("federal-reserve")
    return toks


def one(ts, sess):
    url = f"https://data.gdeltproject.org/gdeltv2/{ts:%Y%m%d%H%M%S}.export.CSV.zip"
    for attempt in range(3):
        try:
            r = sess.get(url, headers=UA, timeout=60)
            if r.status_code == 404:
                return None, []
            r.raise_for_status()
            z = zipfile.ZipFile(io.BytesIO(r.content))
            rows = csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8", errors="replace"), delimiter="\t")
            break
        except Exception:  # noqa: BLE001
            time.sleep(3 * (attempt + 1))
    else:
        return None, []
    a = dict(ts=ts, n=0, arts=0.0, q3=0.0, q4=0.0, gold_w=0.0, tone_w=0.0, us_arts=0.0, us_tone_w=0.0,
             me4=0.0, ru4=0.0, urls=0, **{f"k_{k}": 0 for k in KW})
    seen, slugs = set(), []
    for x in rows:
        if len(x) < 61:
            continue
        try:
            q = int(x[29]); g = float(x[30]); na = float(x[33]); tone = float(x[34])
        except ValueError:
            continue
        a["n"] += 1; a["arts"] += na; a["gold_w"] += g * na; a["tone_w"] += tone * na
        if q == 3:
            a["q3"] += na
        if q == 4:
            a["q4"] += na
            if x[53] in ME:
                a["me4"] += na
            if x[53] in RU:
                a["ru4"] += na
        if x[7] == "USA" or x[17] == "USA":
            a["us_arts"] += na; a["us_tone_w"] += tone * na
        u = x[60]
        if u and u not in seen:
            seen.add(u); a["urls"] += 1
            t = slug_tokens(u); hit = [k for k, s in KW.items() if t & s]
            for k in hit:
                a[f"k_{k}"] += 1
            if KEEP & set(hit):
                slugs.append((f"{ts:%Y%m%d%H%M%S}", u))
    return a, slugs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2017-01-01"); ap.add_argument("--end", default="2026-12-22 17:00")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    (OUT / "agg").mkdir(parents=True, exist_ok=True); (OUT / "slugs").mkdir(parents=True, exist_ok=True)
    hours = pd.date_range(args.start, args.end, freq="h")
    sess = requests.Session()
    for mon, hh in pd.Series(hours, index=hours).groupby(hours.to_period("M")):
        f = OUT / "agg" / f"{mon}.csv"
        if f.exists():
            continue
        t0 = time.time()
        with ThreadPoolExecutor(args.workers) as ex:
            res = list(ex.map(lambda t: one(t, sess), hh))
        aggs = [r[0] for r in res if r[0]]
        sl = [s for r in res for s in r[1]]
        pd.DataFrame(aggs).to_csv(f, index=False)
        pd.DataFrame(sl, columns=["ts", "url"]).to_csv(OUT / "slugs" / f"{mon}.csv", index=False)
        print(f"{mon}: {len(aggs)}/{len(hh)} files, {len(sl)} slugs, {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
