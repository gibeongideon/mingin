#!/usr/bin/env python3
"""Robustness of the gold scalp PICK (ML detector, TP 2A / SL 4A) before any bot is built.
Checks: one-bar-late entry, 2x Goat cost, long vs short, per-year holdout, and TRANSFER to a real broker feed
(model trained on OANDA 2009-2025 applied to Switch XAUUSDs M1 2026-07..11, bid prices, never trained on).

    python scripts/v5_scalp_robustness.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_scalp_detector import (HOLD_MIN, OUT, atr15, first_touch_long, load, ml_features,  # noqa: E402
                                       run_detector, run_pool)

TA, TB, COST = 2.0, 4.0, 0.93


def stats(pnl, hit, label):
    if len(pnl) < 10:
        return f"{label}: n {len(pnl)} (too few)"
    return (f"{label}: n {len(pnl):>5}  hit {100 * hit.mean():5.1f}%  EV {pnl.mean():+6.2f}bp  "
            f"t {pnl.mean() / pnl.std() * np.sqrt(len(pnl)):+5.2f}")


def main() -> int:
    lines = []

    def say(s=""):
        print(s, flush=True); lines.append(s)

    d, bm = load("oanda_xau_m1")
    o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    a = atr15(d)
    H = HOLD_MIN // bm
    fire = np.load(OUT / "ml_oanda_xau_m1.npy")
    split = np.searchsorted(d.index, pd.Timestamp("2019-01-01"))
    say("GOLD scalp pick: ML HistGB p>0.6/<0.4, TP 2A / SL 4A, OANDA M1, Goat cost 0.93bp")
    ts, sd, pnl, hit = run_detector(o, h, l, c, a, fire, TA, TB, H, COST)
    ho = ts >= split
    say("  " + stats(pnl[ho], hit[ho], "holdout 2019-26 (as tested)"))
    late = np.roll(fire, 1); late[0] = 0
    t2, s2, p2, h2 = run_detector(o, h, l, c, a, late, TA, TB, H, COST)
    say("  " + stats(p2[t2 >= split], h2[t2 >= split], "ONE BAR LATE entry      "))
    t3, s3, p3, h3 = run_detector(o, h, l, c, a, fire, TA, TB, H, 2 * COST)
    say("  " + stats(p3[t3 >= split], h3[t3 >= split], "2x Goat cost            "))
    for lab, side in (("LONG only ", 1), ("SHORT only", -1)):
        f1 = np.where(fire == side, fire, 0).astype(np.int8)
        tt, ss, pp, hh = run_detector(o, h, l, c, a, f1, TA, TB, H, COST)
        say("  " + stats(pp[tt >= split], hh[tt >= split], f"{lab}              "))
    yrs = d.index[ts].year
    say("  per-year holdout EV (bp): " + "  ".join(f"{y}:{pnl[(yrs == y)].mean():+.1f}(n{int((yrs == y).sum())})"
                                                  for y in range(2019, 2027)))
    hold_min = []
    # ---- TRANSFER to the Switch broker feed
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: PLC0415
    X = ml_features(d, bm, a)
    y = first_touch_long(o, h, l, c, a, 1.0, 1.0, H)
    tr = np.isfinite(X).all(axis=1) & (y >= 0) & (d.index.year.to_numpy() >= 2009) & (d.index < "2025-12-31")
    idx = np.flatnonzero(tr)[::5]
    clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_depth=4, random_state=0).fit(X[idx], y[idx])
    sw = pd.read_csv(ROOT / "data/XAUUSDs_M1_switch.csv", parse_dates=["time"]).set_index("time").sort_index()
    sw.index = sw.index - pd.Timedelta(hours=7)                      # server NY+7 -> New York
    sw = sw[~sw.index.duplicated(keep="last")][["open", "high", "low", "close"]].astype(float)
    so, sh, sl_, sc = (sw[k].to_numpy() for k in ("open", "high", "low", "close"))
    sa = atr15(sw)
    SX = ml_features(sw, 1, sa)
    ok = np.isfinite(SX).all(axis=1)
    p = np.full(len(sw), np.nan)
    p[ok] = clf.predict_proba(SX[ok])[:, 1]
    sf = np.where(p > 0.60, 1, np.where(p < 0.40, -1, 0)).astype(np.int8)
    sf = np.where((sf != 0) & (np.roll(sf, 1) != sf), sf, 0).astype(np.int8)
    sf[~np.isfinite(sa)] = 0
    tt, ss, pp, hh = run_detector(so, sh, sl_, sc, sa, sf, TA, TB, H, COST)
    valid = np.flatnonzero(np.isfinite(sa[:-H - 1]) & (sa[:-H - 1] > 0))[::5]
    pl, hl = run_pool(so, sh, sl_, sc, sa, valid, 1, TA, TB, H, COST)
    ps, hs = run_pool(so, sh, sl_, sc, sa, valid, -1, TA, TB, H, COST)
    fl = float((ss > 0).mean()) if len(ss) else 0.5
    say(f"\n  TRANSFER: model trained on OANDA 2009-2025, applied to SWITCH XAUUSDs M1 {sw.index[0]:%Y-%m-%d} -> {sw.index[-1]:%Y-%m-%d}")
    say("  " + stats(pp, hh, "Switch feed (never trained on)"))
    say(f"  random entries on the same feed, same side mix: hit {100 * (fl * hl.mean() + (1 - fl) * hs.mean()):.1f}%  "
        f"EV {fl * pl.mean() + (1 - fl) * ps.mean():+.2f}bp")
    (OUT / "robustness_report.txt").write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
