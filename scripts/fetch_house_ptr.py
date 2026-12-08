#!/usr/bin/env python3
"""House PTR history for Family D1 of the day-trader-skill study, parsed with the PACK'S OWN code
(external/day-trader-skill/trader-pelosi/ptr.py: parse_index, parse_ptr_text) so the event set is the pack's.

  index  https://disclosures-clerk.house.gov/public_disc/financial-pdfs/<YEAR>FD.zip (FilingType P)
  PDFs   https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/<YEAR>/<DocID>.pdf -> pdftotext -layout
Scanned (paper) PTRs have no text layer and yield no rows; they are counted, not guessed.
Polite: one request per 0.35 s; PDFs and text cached under data/house_ptr/ (git-ignored).

    .venv/bin/python scripts/fetch_house_ptr.py 2014 2026
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "house_ptr"
spec = importlib.util.spec_from_file_location("ptr", ROOT / "external" / "day-trader-skill" / "trader-pelosi" / "ptr.py")
ptr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ptr)
UA = {"User-Agent": "Mozilla/5.0 (research-script/1.0)"}


def get(url: str, tries: int = 3) -> bytes:
    for k in range(tries):
        time.sleep(0.35 * (k + 1))
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
    raise RuntimeError("unreachable")


def prefetch(idx: list[dict], workers: int = 4) -> None:
    """Download the year's missing PDFs with a few polite threads (each still sleeps per request)."""
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

    def one(f):
        pdf = OUT / "pdf" / f"{f['doc_id']}.pdf"
        if pdf.exists() or pdf.with_suffix(".txt").exists():
            return
        try:
            pdf.write_bytes(get(f["url"]))
        except Exception as exc:  # noqa: BLE001
            print(f"  {f['doc_id']}: {type(exc).__name__}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, idx))


def main() -> int:
    y0, y1 = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (2014, 2026)
    (OUT / "pdf").mkdir(parents=True, exist_ok=True)
    rows, stats = [], []
    for y in range(y0, y1 + 1):
        zf = OUT / f"{y}FD.zip"
        if not zf.exists() or y >= 2026:
            zf.write_bytes(get(ptr.INDEX_URL % (y, "FD")))
        idx = [f for f in ptr.parse_index(ptr.read_index_bytes(zf.read_bytes()), y) if f["type"] == "P"]
        n_txt = n_rows = 0
        prefetch(idx)
        for i, f in enumerate(idx):
            pdf = OUT / "pdf" / f"{f['doc_id']}.pdf"
            txt = pdf.with_suffix(".txt")
            try:
                if not txt.exists():
                    if not pdf.exists():
                        continue
                    subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], check=False, timeout=60)
                text = txt.read_text(errors="ignore") if txt.exists() else ""
            except Exception as exc:  # noqa: BLE001
                print(f"  {f['doc_id']}: {type(exc).__name__}", flush=True)
                continue
            if len(text.strip()) < 50:
                continue
            n_txt += 1
            try:
                got = ptr.parse_ptr_text(text, f["filed"]).get("rows", [])
            except Exception:  # noqa: BLE001
                continue
            for r in got:
                opt = r.pop("option", None) or {}
                r.update(doc_id=f["doc_id"], member=f["name"], last=f["last"], filed=f["filed"], year=y,
                         option_kind=opt.get("kind") if isinstance(opt, dict) else None)
                rows.append(r)
            n_rows += len(got)
            if i % 200 == 0:
                print(f"  {y}: {i}/{len(idx)} filings, {n_rows} rows", flush=True)
        stats.append(dict(year=y, ptr_filings=len(idx), with_text=n_txt, rows=n_rows))
        print(f"{y}: {len(idx)} PTR filings, {n_txt} with a text layer, {n_rows} transaction rows", flush=True)
        pd.DataFrame(rows).astype(str).to_parquet(OUT / "trades.parquet")
    pd.DataFrame(stats).to_csv(OUT / "coverage.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
