#!/usr/bin/env python3
"""FORWARD AUDIT: turn every live forward test into a decision (KEEP / KILL / UNDECIDED + trades still needed).

Runs ON THE VPS, read-only. Two sources:
  * R-based arms: the executors' own CSV logs ("closed" rows carry R = net P&L / risk at entry)
      PDH 360614, NAS100 ORB 360632, scalper 360626 / 360631
  * bp-based arms: MT5 deal history per magic (net P&L / entry notional, in bp), for the ZigZag variants,
    and the B-vs-V A/B on the same account.
Each arm is compared with its BACKTEST expectation (mean, sd per trade):
  t_live    = mean / (sd / sqrt n)                       (is it positive at all?)
  t_vs_bt   = (mean - bt_mean) / (sd / sqrt n)           (is it worse than the backtest promised?)
  n_needed  = ((1.96 + 0.84) * sd / bt_mean)^2           (80% power to see the backtest edge vs zero)
Verdict: KILL if t_vs_bt < -2.5 (live is significantly below the backtest); KEEP if t_live > 2;
otherwise UNDECIDED with the remaining trade count. Never calls shutdown() on a bridge.

    python scripts/forward_audit.py              # full table
    python scripts/forward_audit.py --short      # one line per arm (for the desk brief)
"""
from __future__ import annotations

import argparse
import csv
import math
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "v5_runs"

# name, csv, magic, backtest mean R, backtest sd R (None = use live sd), source of the expectation
R_ARMS = [
    ("PDH gold (Switch)", RUNS / "pdh_switch_log.csv", 360614, 0.039, 0.574, "§3ex backtest +0.039R sd 0.574"),
    ("NAS100 ORB (Switch3)", RUNS / "nas_orb_switch3_log.csv", 360632, 0.097, 2.28, "§3fd holdout +0.097R sd 2.28"),
    ("NAS100 ORB (Switch2 curated)", RUNS / "nas_orb_switch2_log.csv", 360651, 0.097, 2.28, "§3fd holdout +0.097R sd 2.28"),   # added 2026-12-23
    ("NAS100 ORB (Switch 40080430)", RUNS / "nas_orb_switch_log.csv", 360633, 0.097, 2.28, "§3fd holdout +0.097R sd 2.28"),
    ("Scalper (Switch)", RUNS / "scalp_bot" / "scalp_switch_log.csv", 360626, 0.034, None, "§3fc +2.88bp ~ +0.034R (approx)"),
    ("Scalper (Switch4)", RUNS / "scalp_bot" / "scalp_switch4_log.csv", 360631, 0.034, None, "§3fc +2.88bp ~ +0.034R (approx)"),
    ("Scalper (Switch2 40082926)", RUNS / "scalp_bot" / "scalp_switch2_log.csv", 360634, 0.034, None, "§3fc +2.88bp ~ +0.034R (approx)"),
    ("Scalper TRAIL 3A (Switch)", RUNS / "scalp_bot" / "scalp_switch-trail_log.csv", 360635, 0.09, None, "§3fk 2023-26 +7.6bp ~ +0.09R (approx; 2012-22 ~0)"),
    # added 2026-12-18
    ("NAS100 ORB (Switch4 2929)", RUNS / "nas_orb_switch4_log.csv", 360646, 0.097, 2.28, "§3fd holdout +0.097R sd 2.28"),
    ("NAS100 ORB (FundingPips)", RUNS / "nas_orb_fp_log.csv", 360648, 0.097, 2.28, "§3fd holdout +0.097R sd 2.28"),
]
# name, port, magic: ZigZag's own edge is NOT established (RANK: SR [-0.30, +0.70]), so its expectation is 0
BP_ARMS = [
    ("ZigZag A (Switch)", 18815, 360601), ("ZigZag C (Switch)", 18815, 360613),
    ("ZigZag B (Switch2)", 18821, 360627), ("ZigZag V (Switch2)", 18821, 360628),
    ("ZigZag B (Switch4)", 18823, 360630),
    ("ZigZag (Darwinex)", 18817, 360606), ("ZigZag C (Darwinex)", 18817, 360610),
    # added 2026-12-18. ZigZag S = §3fp near-miss stack; still no established edge -> expect 0.
    ("ZigZag S (Switch2)", 18821, 360636), ("ZigZag S (FundingPips)", 18816, 360647),
    ("ZigZag S quarter (Switch3 book)", 18822, 360649),   # added 2026-12-22, risk 0.30%
    # arms WITH a backtest edge in net bp: (name, port, magic, mean bp, sd bp, source)
    ("Rev15 A exit 16:50 (Switch4)", 18823, 360642, 0.15, 11.0, "REVERSAL15 2024+ +0.15bp raw, sd ~11"),
    ("Rev15 B exit 16:30 (Switch4)", 18823, 360643, 0.85, 11.0, "REVERSAL15 2024+ B = A + 0.7bp, sd ~11"),
    ("Rev15 B3 book leg (Switch3)", 18822, 360645, 0.70, 11.0, "REVERSAL15 B3 classic: B - 0.15bp, sd ~11"),
    ("Rev15 B2 curated leg (Switch2 raw)", 18821, 360652, 0.85, 11.0, "REVERSAL15 B raw: A + 0.7bp, sd ~11"),   # added 2026-12-23
    ("OIL 09:00 fade (Switch4)", 18823, 360644, 2.87, 50.0, "REVERSAL15 5d WTI 2024+ net +2.87bp, sd ~50"),
    ("Scalp BASKET (Switch4)", 18823, 360637, 1.0, None, "§3fq holdout ~+1bp avg (0.02-6.3 per instrument)"),
    ("Scalp BASKET (Switch 40080430)", 18815, 360638, 1.0, None, "§3fq holdout ~+1bp avg"),
]
ZZ_PRIOR_SD_BP = 120.0
AB = [("ZigZag V vs B (Switch2)", 360628, 360627), ("ZigZag S vs V (Switch2)", 360636, 360628),
      ("Rev15 B vs A (Switch4)", 360643, 360642)]
Z = 1.96 + 0.84


def r_from_csv(path: Path) -> list[float]:
    if not path.exists():
        return []
    with path.open(newline="") as fh:
        return [float(r["R"]) for r in csv.DictReader(fh) if r.get("event") == "closed" and r.get("R") not in ("", None)]


def verdict(x: list[float], bt_mean: float, bt_sd: float | None) -> dict:
    n = len(x)
    if n == 0:
        return dict(n=0, mean=float("nan"), sd=float("nan"), t=float("nan"), t_bt=float("nan"),
                    need=None, verdict="NO TRADES YET")
    a = np.asarray(x, float)
    sd = float(a.std(ddof=1)) if n > 1 else (bt_sd or float("nan"))
    sd_use = sd if (n >= 10 or bt_sd is None) else bt_sd          # few trades: trust the backtest sd
    se = sd_use / math.sqrt(n) if sd_use and sd_use > 0 else float("nan")
    t = float(a.mean() / se) if se == se else float("nan")
    t_bt = float((a.mean() - bt_mean) / se) if se == se else float("nan")
    need = int(math.ceil((Z * sd_use / bt_mean) ** 2)) if bt_mean > 0 and sd_use == sd_use else None
    if t_bt == t_bt and t_bt < -2.5:
        v = "KILL (live significantly below backtest)"
    elif t == t and t > 2.0:
        v = "KEEP (live edge t > 2)"
    else:
        v = f"UNDECIDED ({max(need - n, 0)} more trades to resolve)" if need else "UNDECIDED"
    return dict(n=n, mean=float(a.mean()), sd=sd, t=t, t_bt=t_bt, need=need, verdict=v)


def deals_by_magic(port: int, days: int = 180) -> dict[int, list[float]]:
    """Closed positions per magic -> list of net bp on entry notional. Read-only, never shutdown()."""
    from mt5linux import MetaTrader5  # noqa: PLC0415
    m = MetaTrader5(host="localhost", port=port)
    ok = False
    for i in range(4):
        if m.initialize():
            ok = True
            break
        time.sleep(2 + 2 * i)
    if not ok:
        return {}
    now = int(time.time()) + 86400
    deals = m.history_deals_get(now - days * 86400, now) or []
    pos: dict[int, dict] = {}
    for d in deals:
        p = pos.setdefault(int(d.position_id), dict(magic=None, net=0.0, notional=0.0, closed=False))
        p["net"] += float(d.profit) + float(d.swap) + float(getattr(d, "commission", 0.0)) + float(getattr(d, "fee", 0.0))
        if int(d.entry) == 0:
            si = m.symbol_info(d.symbol)
            cs = float(si.trade_contract_size) if si else 1.0
            p["notional"] += float(d.volume) * cs * float(d.price)
            p["magic"] = int(d.magic)
        elif int(d.entry) in (1, 2, 3):
            p["closed"] = True
    out: dict[int, list[float]] = {}
    for p in pos.values():
        if p["closed"] and p["magic"] is not None and p["notional"] > 0:
            out.setdefault(p["magic"], []).append(p["net"] / p["notional"] * 1e4)
    return out


def audit() -> list[dict]:
    rows = []
    for name, path, magic, mu, sd, src in R_ARMS:
        rows.append(dict(arm=name, magic=magic, unit="R", src=src, **verdict(r_from_csv(path), mu, sd)))
    cache: dict[int, dict] = {}
    for arm in BP_ARMS:
        name, port, magic = arm[:3]
        if port not in cache:
            try:
                cache[port] = deals_by_magic(port)
            except Exception as exc:  # noqa: BLE001
                print(f"  (port {port}: {type(exc).__name__}: {exc})")
                cache[port] = {}
        x = cache[port].get(magic, [])
        if len(arm) == 6:                                   # backtest edge known: same rule as the R arms
            rows.append(dict(arm=name, magic=magic, unit="bp", src=arm[5], **verdict(x, arm[3], arm[4])))
            continue
        # Below 10 trades use a prior sd (the live ZigZag arms run ~76-161bp, median ~120) so 2 lucky
        # trades cannot read KEEP (2026-12-18: ZigZag S showed t +3.04 on n = 2 with live sd 24bp).
        v = verdict(x, 0.0, ZZ_PRIOR_SD_BP)
        v["need"] = None
        if v["n"]:
            v["verdict"] = ("KEEP (live edge t > 2)" if v["t"] > 2 else
                            "KILL (live t < -2.5)" if v["t"] < -2.5 else "UNDECIDED (no backtest edge to confirm)")
        rows.append(dict(arm=name, magic=magic, unit="bp", src="edge not established (expect 0)", **v))
    for name, a, b in AB:
        port = next(arm[1] for arm in BP_ARMS if arm[2] == a)
        xa, xb = cache.get(port, {}).get(a, []), cache.get(port, {}).get(b, [])
        if len(xa) > 1 and len(xb) > 1:
            d = np.mean(xa) - np.mean(xb)
            se = math.sqrt(np.var(xa, ddof=1) / len(xa) + np.var(xb, ddof=1) / len(xb))
            t = d / se if se > 0 else float("nan")
            rows.append(dict(arm=name, magic=f"{a}-{b}", unit="bp", src="Welch t of mean difference", n=len(xa) + len(xb),
                             mean=float(d), sd=float("nan"), t=float(t), t_bt=float("nan"), need=None,
                             verdict="A/B: " + ("first better" if t > 2 else "second better" if t < -2 else "no difference yet")))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--short", action="store_true")
    a = ap.parse_args()
    rows = audit()
    if a.short:
        for r in rows:
            m = "" if r["n"] == 0 else f" n {r['n']} mean {r['mean']:+.3f}{r['unit']} t {r['t']:+.2f}"
            print(f"{r['arm']}:{m} -> {r['verdict']}")
        return 0
    print("FORWARD AUDIT (live vs backtest)")
    print(f"  {'arm':<26}{'magic':>14}{'n':>5}{'mean':>9}{'sd':>8}{'t live':>8}{'t vs bt':>9}{'need':>7}  verdict   [expectation]")
    for r in rows:
        need = "" if r["need"] is None else str(r["need"])
        print(f"  {r['arm']:<26}{str(r['magic']):>14}{r['n']:>5}{r['mean']:>+8.3f}{r['unit'][0]}{r['sd']:>8.3f}{r['t']:>+8.2f}"
              f"{r['t_bt']:>+9.2f}{need:>7}  {r['verdict']}   [{r['src']}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
