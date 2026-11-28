#!/usr/bin/env python3
"""Trailing stop on the gold scalp bot (pre-registered addendum in data/v5_runs/scalp_detector/PREREG.md).
Event set FIXED: the live rule's long entries (ML p crossing 0.60, one at a time under the control exit) are
replayed under every exit variant. Control = TP 2A / SL 4A / 240 min. Trail = max(entry-4A, peak-kA), k 1..4,
with TP 2A kept or removed. Pessimistic same-minute rule (stop from previous minutes' highs, then update peak).

    python scripts/v5_scalp_trail.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_scalp_detector import HOLD_MIN, OUT, atr15, load, ml_detector, run_detector  # noqa: E402

COST = 0.93
MODE = "be" if "--be" in sys.argv else "trail"
KS = (1.0, 2.0, 3.0, 4.0)


@njit(cache=True)
def exit_trail(o, h, l, c, t, A, k, tp_on, H, cost_bp):
    """Long entered at o[t+1]. k <= 0 means the fixed control stop (entry - 4A). Returns net bp."""
    n = len(o)
    e = o[t + 1]
    sl0 = e - 4.0 * A
    tp = e + 2.0 * A
    peak = e
    last = min(n - 1, t + H)
    for j in range(t + 1, last + 1):
        stop = sl0
        if k > 0:
            s2 = peak - k * A
            if s2 > stop:
                stop = s2
        if j > t + 1 and o[j] <= stop:
            return (o[j] / e - 1) * 1e4 - cost_bp
        if l[j] <= stop:
            return (stop / e - 1) * 1e4 - cost_bp
        if tp_on:
            if j > t + 1 and o[j] >= tp:
                return (o[j] / e - 1) * 1e4 - cost_bp
            if h[j] >= tp:
                return (tp / e - 1) * 1e4 - cost_bp
        if h[j] > peak:
            peak = h[j]
    return (c[last] / e - 1) * 1e4 - cost_bp


@njit(cache=True)
def exit_be_trail(o, h, l, c, t, A, g, k, tp_on, H, cost_bp):
    """Long at o[t+1]: SL entry-4A; once peak >= entry+gA the stop jumps to BE = entry+0.1A, then trails
    max(BE, peak-kA). Pessimistic: the stop used in minute j is built from minutes before j."""
    n = len(o)
    e = o[t + 1]
    stop = e - 4.0 * A
    be = e + 0.1 * A
    tp = e + 2.0 * A
    peak = e
    armed = False
    last = min(n - 1, t + H)
    for j in range(t + 1, last + 1):
        if j > t + 1 and o[j] <= stop:
            return (o[j] / e - 1) * 1e4 - cost_bp
        if l[j] <= stop:
            return (stop / e - 1) * 1e4 - cost_bp
        if tp_on:
            if j > t + 1 and o[j] >= tp:
                return (o[j] / e - 1) * 1e4 - cost_bp
            if h[j] >= tp:
                return (tp / e - 1) * 1e4 - cost_bp
        if h[j] > peak:
            peak = h[j]
        if not armed and peak >= e + g * A:
            armed = True
        if armed:
            s2 = peak - k * A
            if s2 < be:
                s2 = be
            if s2 > stop:
                stop = s2
    return (c[last] / e - 1) * 1e4 - cost_bp


@njit(cache=True)
def replay_be(o, h, l, c, a, ts, g, k, tp_on, H, cost_bp):
    out = np.empty(len(ts))
    for i in range(len(ts)):
        out[i] = exit_be_trail(o, h, l, c, ts[i], a[ts[i]], g, k, tp_on, H, cost_bp)
    return out


@njit(cache=True)
def replay(o, h, l, c, a, ts, k, tp_on, H, cost_bp):
    out = np.empty(len(ts))
    for i in range(len(ts)):
        out[i] = exit_trail(o, h, l, c, ts[i], a[ts[i]], k, tp_on, H, cost_bp)
    return out


def entries(name: str, ml_year: int):
    d, bm = load(name)
    o, h, l, c = (d[x].to_numpy() for x in ("open", "high", "low", "close"))
    a = atr15(d)
    cache = OUT / f"ml_{name}.npy"
    fire = np.load(cache) if cache.exists() and len(np.load(cache)) == len(d) else ml_detector(d, bm, a, ml_year)
    if not cache.exists():
        np.save(cache, fire)
    longf = np.where(fire == 1, 1, 0).astype(np.int8)
    ts, _, _, _ = run_detector(o, h, l, c, a, longf, 2.0, 4.0, HOLD_MIN // bm, COST)   # the live rule's entries
    return d, (o, h, l, c, a), ts, HOLD_MIN // bm


def table(name, d, arr, ts, H, split, lines):
    o, h, l, c, a = arr
    cells = {"CONTROL TP2A/SL4A": (0.0, True)}
    if MODE == "be":
        for g in (0.25, 0.5, 1.0):
            for k in (1.0, 2.0, 3.0):
                for tp_on in (True, False):
                    cells[f"BE@{g:g}A trail {k:g}A {'+TP' if tp_on else 'noTP'}"] = (g, k, tp_on)
    else:
        for k in KS:
            cells[f"trail {k:g}A + TP2A"] = (k, True)
            cells[f"trail {k:g}A, no TP"] = (k, False)
    t_split = np.searchsorted(d.index, pd.Timestamp(split))
    res = {}
    for lab, v in cells.items():
        if len(v) == 3:
            g, k, tp_on = v
            res[lab] = (replay_be(o, h, l, c, a, ts, g, k, tp_on, H, COST), replay_be(o, h, l, c, a, ts, g, k, tp_on, H, 2 * COST))
        else:
            k, tp_on = v
            res[lab] = (replay(o, h, l, c, a, ts, k, tp_on, H, COST), replay(o, h, l, c, a, ts, k, tp_on, H, 2 * COST))
    ctl = res["CONTROL TP2A/SL4A"][0]
    rows = []
    lines.append(f"\n{name}: {len(ts)} long entries (fixed); split {split}")
    lines.append(f"  {'exit':<26}{'disc bp':>9}{'hold bp':>9}{'hold t':>8}{'paired t vs ctl (hold)':>24}{'2x hold bp':>12}{'win%':>7}")
    for lab, (p1, p2) in res.items():
        dm, hm = ts < t_split, ts >= t_split
        dlt = p1[hm] - ctl[hm]
        pt = dlt.mean() / dlt.std() * np.sqrt(hm.sum()) if dlt.std() > 0 else 0.0
        ht = p1[hm].mean() / p1[hm].std() * np.sqrt(hm.sum()) if hm.sum() > 2 else np.nan
        lines.append(f"  {lab:<26}{p1[dm].mean() if dm.any() else np.nan:>+9.2f}{p1[hm].mean():>+9.2f}{ht:>+8.2f}"
                     f"{pt:>+24.2f}{p2[hm].mean():>+12.2f}{100 * (p1[hm] > 0).mean():>6.1f}%")
        rows.append(dict(source=name, exit=lab, disc_bp=p1[dm].mean() if dm.any() else np.nan, hold_bp=p1[hm].mean(),
                         hold_t=ht, paired_t=pt, hold_2x=p2[hm].mean(), win=(p1[hm] > 0).mean()))
    return pd.DataFrame(rows)


def main() -> int:
    lines = [("BREAKEVEN-THEN-TRAIL" if MODE == "be" else "TRAILING-STOP") + " TEST on the scalp bot (event set fixed, Goat cost 0.93bp, pessimistic same-minute rule)"]
    d, arr, ts, H = entries("oanda_xau_m1", 2009)
    R = table("OANDA XAUUSD M1", d, arr, ts, H, "2019-01-01", lines)
    pick = R[R.exit != "CONTROL TP2A/SL4A"].sort_values("disc_bp", ascending=False).iloc[0]
    ctl = R[R.exit == "CONTROL TP2A/SL4A"].iloc[0]
    d2, arr2, ts2, H2 = entries("binance_paxg_m1", 2022)
    R2 = table("Binance PAXG M1 (second source, all = 'holdout')", d2, arr2, ts2, H2, "2000-01-01", lines)
    p2 = R2[R2.exit == pick.exit].iloc[0]; c2 = R2[R2.exit == "CONTROL TP2A/SL4A"].iloc[0]
    ok = (pick.paired_t >= 2 and pick.hold_bp > ctl.hold_bp and (p2.hold_bp - c2.hold_bp) > 0 and pick.hold_2x >= ctl.hold_2x)
    lines.append(f"\nPICK by discovery: {pick.exit} (disc {pick.disc_bp:+.2f} vs control {ctl.disc_bp:+.2f})")
    lines.append(f"  holdout {pick.hold_bp:+.2f} vs control {ctl.hold_bp:+.2f}, paired t {pick.paired_t:+.2f}; "
                 f"PAXG {p2.hold_bp:+.2f} vs control {c2.hold_bp:+.2f}; 2x {pick.hold_2x:+.2f} vs {ctl.hold_2x:+.2f}")
    lines.append(f"VERDICT: {'TRAIL ADOPTED' if ok else 'keep TP 2A / SL 4A (no trail)'}")
    print("\n".join(lines))
    (OUT / f"{'be_' if MODE == 'be' else ''}trail_report.txt").write_text("\n".join(lines) + "\n")
    pd.concat([R, R2]).to_csv(OUT / f"{'be_' if MODE == 'be' else ''}trail_cells.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
