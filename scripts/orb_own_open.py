#!/usr/bin/env python3
"""NAS-ORB behaviour elsewhere: the FROZEN live cell OR60_atr1_EOD_v0 at each market's OWN cash open (2026-12-21).
Prereg data/v5_runs/orb_own_open/PREREG.md (written before any cell ran).

    .venv/bin/python scripts/orb_own_open.py              # controls + discovery family (< 2025-11-14)
    .venv/bin/python scripts/orb_own_open.py --holdout    # opens the holdout ONCE (logged)
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402
from scripts.dts_family_a import HOLD_OANDA, cell_rule, family_test, index_book, sharpe  # noqa: E402
from scripts.dts_family_e import NAS_CELL  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "orb_own_open"
CACHE = OUT / "cache"
NY, NB = ("America/New_York", 570), E.SESSION_BARS

# name, source, symbol, tz, open minute, Switch classic spread bp (census 2026-11)
CELLS = [
    ("JP225_TOKYO", "oanda", "JP225USD", "Asia/Tokyo", 540, 2.4668),
    ("AU200_SYDNEY", "oanda", "AU200AUD", "Australia/Sydney", 600, 3.4059),
    ("HK33_HK", "hist", "HKXHKD", "Asia/Hong_Kong", 570, 6.5887),
    ("FR40_PARIS", "hist", "FRXEUR", "Europe/Paris", 540, 3.0417),
    ("EU50_PARIS", "hist", "ETXEUR", "Europe/Paris", 540, 4.3740),
    ("FR40_NY", "hist", "FRXEUR", *NY, 3.0417),
    ("EU50_NY", "hist", "ETXEUR", *NY, 4.3740),
    ("HK33_NY", "hist", "HKXHKD", *NY, 6.5887),
]
NAS_BP = 0.6402


def bars(source: str, sym: str) -> pd.DataFrame:
    """UTC-indexed M5 OHLC."""
    if source == "oanda":
        d = pd.read_parquet(ROOT / "data" / "oanda_hf" / "5" / f"{sym}.parquet")
        d.index = pd.to_datetime(d["time"], unit="s", utc=True)
        return d[["open", "high", "low", "close"]].astype(float).sort_index()
    d = pd.read_parquet(ROOT / "data" / "histdata" / f"{sym}_M1.parquet")
    d.index = pd.to_datetime(d["time"], unit="s", utc=True)
    g = d[["open", "high", "low", "close"]].astype(float).sort_index().resample("5min", label="left", closed="left")
    return pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(),
                         "close": g.close.last()}).dropna()


def sessions(name, source, sym, tz, om):
    f = CACHE / f"{name}.npz"
    if f.exists():
        z = np.load(f, allow_pickle=True)
        return z["days"], z["S"], str(z["note"])
    d = bars(source, sym)
    t = d.index.tz_convert(tz).tz_localize(None)
    days, S = E.to_sessions(t, d.open, d.high, d.low, d.close, open_min=om)
    mins = t.hour * 60 + t.minute
    inwin = (mins >= om) & (mins < om + 390)
    n_trading = pd.DatetimeIndex(t[inwin]).normalize().nunique()
    share = len(days) / max(n_trading, 1)
    note = f"full sessions {len(days)}/{n_trading} ({share:.0%})"
    if share < 0.60:      # PREREG: fill missing in-session bars with zero-range bars at the last close
        x = pd.DataFrame({"o": d.open.to_numpy(), "h": d.high.to_numpy(), "l": d.low.to_numpy(),
                          "c": d.close.to_numpy()}, index=t)[inwin]
        x = x[(x.index.minute % 5) == 0]
        x["day"], x["slot"] = x.index.normalize(), ((x.index.hour * 60 + x.index.minute) - om) // 5
        cnt = x.groupby("day").slot.nunique()
        keep = cnt.index[cnt >= 60]                      # at least 60 of 78 bars present
        days = np.array(sorted(keep))
        S = np.full((len(days), NB, 6), np.nan)
        S[:, :, 4:] = 0.0
        x = x[x.day.isin(keep)].drop_duplicates(["day", "slot"], keep="last")
        di = np.searchsorted(days, x.day.to_numpy())
        for k, col in enumerate("ohlc"):
            S[di, x.slot.to_numpy(), k] = x[col].to_numpy()
        for i in range(len(days)):                       # forward-fill gaps, back-fill a missing first bar
            c = pd.Series(S[i, :, 3]).ffill().bfill().to_numpy()
            miss = np.isnan(S[i, :, 0])
            for k in range(4):
                S[i, miss, k] = c[miss]
        note += f" -> FILLED: {len(days)} sessions with >=60/78 bars"
    days = np.asarray(days).astype("datetime64[ns]")
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(f, days=days, S=S, note=note)
    return days, S, note


def run_cell(days, S, bp, mask):
    d, s = days[mask], S[mask]
    res = E.run_fast(s, cell_rule(NAS_CELL, cents=False))
    g, c, tf = index_book(d, s, res, bp)
    return g, c, tf


def row(name, g, c, tf):
    net = g - c
    h = len(net) // 2
    return dict(cell=name, sessions=len(g), trades=len(tf), hit=(tf.R > 0).mean() if len(tf) else np.nan,
                ev=tf.R.mean(), drift=tf.drift.mean(), cost_R=tf.c_cfd.mean(), SR_gross=sharpe(g), SR_net=sharpe(net),
                SR_2x=sharpe(g - 2 * c), h1=sharpe(net[:h]), h2=sharpe(net[h:]),
                start=str(pd.Timestamp(g.index[0]).date()) if len(g) else "")


def main() -> int:
    hold = "--holdout" in sys.argv
    OUT.mkdir(parents=True, exist_ok=True)
    L = [f"ORB OWN-OPEN ROUND ({'HOLDOUT >= ' if hold else 'DISCOVERY < '}{HOLD_OANDA:%Y-%m-%d}), frozen cell "
         f"OR60_atr1_EOD_v0, Switch classic spread, run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC"]
    sel = (lambda d: d >= np.datetime64(HOLD_OANDA)) if hold else (lambda d: d < np.datetime64(HOLD_OANDA))

    # ---- C1: HistData NSXUSD vs OANDA NAS100 at the NY open
    ref_days, ref_S = E.load_oanda_m5("NAS100USD")
    ref_days = np.asarray(ref_days).astype("datetime64[ns]")
    rg, rc, rtf = run_cell(ref_days, ref_S, NAS_BP, sel(ref_days))
    nas_net = rg - rc
    hd, hS, hnote = sessions("NSX_NY", "hist", "NSXUSD", *NY)
    hg, hc, htf = run_cell(hd, hS, NAS_BP, sel(hd))
    common = rg.index.intersection(hg.index)
    a = rtf.set_index("date").R.reindex(common)
    b = htf.set_index("date").R.reindex(common)
    both = a.notna() & b.notna()
    c1_sr = (sharpe((rg - rc).reindex(common)), sharpe((hg - hc).reindex(common)))
    c1_corr = float(np.corrcoef(a[both], b[both])[0, 1]) if both.sum() > 30 else np.nan
    c1_ok = abs(c1_sr[0] - c1_sr[1]) <= 0.35 and c1_corr >= 0.7
    L.append(f"\nC1 source check (HistData NSXUSD vs OANDA NAS100 @NY, {len(common)} common sessions, {hnote}):")
    L.append(f"   net SR OANDA {c1_sr[0]:+.2f} vs HistData {c1_sr[1]:+.2f}; per-session R corr {c1_corr:.2f} on "
             f"{int(both.sum())} shared trades -> {'PASS' if c1_ok else 'FAIL: HistData cells are VOID'}")

    # ---- the family
    rows, G, C, notes = [], {}, {}, []
    for name, src, sym, tz, om, bp in CELLS:
        try:
            dd, S, note = sessions(name, src, sym, tz, om)
        except FileNotFoundError as e:
            L.append(f"  {name}: data missing ({e.filename})"); continue
        g, c, tf = run_cell(dd, S, bp, sel(dd))
        if len(g) < (150 if hold else 500):
            L.append(f"  {name}: only {len(g)} sessions"); continue
        G[name], C[name] = g, c
        r = row(name, g, c, tf)
        r["corr_NAS"] = float((g - c).corr(nas_net.reindex(g.index).fillna(0.0)))
        r["void"] = (src == "hist" and not c1_ok)
        rows.append(r)
        notes.append(f"  {name}: {note}")
    R = pd.DataFrame(rows)
    R.to_csv(OUT / ("holdout_cells.csv" if hold else "cells.csv"), index=False)
    L.append("\nSession construction:")
    L += notes
    L.append("")
    p, best = family_test(pd.DataFrame(G).fillna(0.0), pd.DataFrame(C).fillna(0.0), "own-open family K=%d" % len(G), L)
    L.append(f"\n{'cell':<14} {'start':<10} {'n':>5} {'hit':>5} {'EV R':>7} {'drift':>7} {'cost R':>7} "
             f"{'SRgross':>8} {'SRnet':>6} {'SR2x':>6} {'H1':>6} {'H2':>6} {'corrNAS':>7}  verdict")
    for _, r in R.sort_values("SR_net", ascending=False).iterrows():
        ok = r.SR_net > 0 and r.SR_2x > 0 and r.ev > r.drift and (hold or (r.h1 > 0 and r.h2 > 0))
        v = "VOID (C1)" if r.void else ("cell-pass" if ok else "")
        L.append(f"{r.cell:<14} {r.start:<10} {r.trades:>5} {r.hit:>5.0%} {r.ev:>+7.3f} {r.drift:>+7.3f} "
                 f"{r.cost_R:>7.3f} {r.SR_gross:>+8.2f} {r.SR_net:>+6.2f} {r.SR_2x:>+6.2f} {r.h1:>+6.2f} {r.h2:>+6.2f} "
                 f"{r.corr_NAS:>+7.2f}  {v}")
    nrow = row("NAS100_NY(ref)", rg, rc, rtf)
    L.append(f"{'NAS100 ref':<14} {nrow['start']:<10} {nrow['trades']:>5} {nrow['hit']:>5.0%} {nrow['ev']:>+7.3f} "
             f"{nrow['drift']:>+7.3f} {nrow['cost_R']:>7.3f} {nrow['SR_gross']:>+8.2f} {nrow['SR_net']:>+6.2f} "
             f"{nrow['SR_2x']:>+6.2f} {nrow['h1']:>+6.2f} {nrow['h2']:>+6.2f}")
    if not hold:
        L.append(f"\nFAMILY VERDICT: p {p:.3f} -> {'PASS (best ' + best + ')' if p < 0.05 else 'FAIL: no cell beats the 8-way null'}")
    txt = "\n".join(L)
    print(txt)
    (OUT / ("report_holdout.txt" if hold else "report.txt")).write_text(txt + "\n")
    if hold:
        with open(OUT / "HOLDOUT_LOG", "a") as fh:
            fh.write(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC holdout opened\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
