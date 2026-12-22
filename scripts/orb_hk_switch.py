#!/usr/bin/env python3
"""Hang Seng re-test of the frozen NAS ORB cell on Switch raw HKG33 (PREREG Amendment 2, orb_own_open/PREREG.md).

Step S1 only (source check on the discovery span 2025-06-24 -> 2025-11-13). Prints agreement and counts, never the
span's mean R / SR / P&L. Step S2 (holdout) is not in this script; it is added only after S1 passes and the user says go.

    .venv/bin/python scripts/orb_hk_switch.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import orb_own_open as O  # noqa: E402
from scripts.dts_family_a import HOLD_OANDA  # noqa: E402

SW = ROOT / "data" / "round6" / "HKG33_M5_raw.parquet"
HK = ("Asia/Hong_Kong", 570)
_bars = O.bars


def bars(source: str, sym: str) -> pd.DataFrame:
    if source != "switch":
        return _bars(source, sym)
    d = pd.read_parquet(SW)
    ny = pd.to_datetime(d["time"], unit="s") - pd.Timedelta(hours=7)          # server = NY+7 -> NY wall clock
    idx = ny.dt.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")
    d.index = pd.DatetimeIndex(idx)
    d = d[d.index.notna()]
    return d[["open", "high", "low", "close"]].astype(float).sort_index()


O.bars = bars


def trades(days, S, mask):
    g, c, tf = O.run_cell(days, S, 2.52, mask)
    return g, tf.set_index("date")


def main() -> int:
    hd, hS, hnote = O.sessions("HK33_HK", "hist", "HKXHKD", *HK)
    sd, sS, snote = O.sessions("HK33_HK_SWITCH", "switch", "HKG33", *HK)
    lo, hi = np.datetime64("2025-06-24"), np.datetime64(HOLD_OANDA)
    hg, ht = trades(hd, hS, (hd >= lo) & (hd < hi))
    sg, st = trades(sd, sS, (sd >= lo) & (sd < hi))
    common = hg.index.intersection(sg.index)
    th, ts = ht.index.intersection(common), st.index.intersection(common)
    traded_h = pd.Series(common.isin(th), index=common)
    traded_s = pd.Series(common.isin(ts), index=common)
    agree = float((traded_h == traded_s).mean())
    shared = th.intersection(ts)
    corr = float(np.corrcoef(ht.R.reindex(shared), st.R.reindex(shared))[0, 1]) if len(shared) > 10 else np.nan
    # bar-level check on the same sessions: correlation of in-session 5-min close-to-close returns
    hi_ = np.searchsorted(hd, common.to_numpy().astype("datetime64[ns]"))
    si_ = np.searchsorted(sd, common.to_numpy().astype("datetime64[ns]"))
    rh = np.diff(np.log(hS[hi_, :, 3]), axis=1).ravel()
    rs = np.diff(np.log(sS[si_, :, 3]), axis=1).ravel()
    ok = np.isfinite(rh) & np.isfinite(rs) & (rh != 0) & (rs != 0)
    bar_corr = float(np.corrcoef(rh[ok], rs[ok])[0, 1])
    s1 = corr >= 0.7 and agree >= 0.80
    L = ["HANG SENG RE-TEST, step S1: source check Switch raw HKG33 vs HistData HKXHKD (discovery span only)",
         f"  HistData : {hnote}", f"  Switch   : {snote}",
         f"  span 2025-06-24 -> {HOLD_OANDA:%Y-%m-%d}: {len(common)} common sessions",
         f"  traded on HistData {len(th)}, on Switch {len(ts)}, on both {len(shared)}",
         f"  trigger agreement (traded / not traded same day): {agree:.0%}   (bar >= 80%)",
         f"  per-session R correlation on shared trades: {corr:.2f}   (bar >= 0.70)",
         f"  5-min in-session return correlation (non-zero bars, n={int(ok.sum())}): {bar_corr:.2f}   (diagnostic)",
         f"S1 VERDICT: {'PASS - HistData HK33_HK discovery result reinstated' if s1 else 'FAIL - HK33 closed'}"]
    txt = "\n".join(L)
    print(txt)
    (O.OUT / "report_hk_switch_s1.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
