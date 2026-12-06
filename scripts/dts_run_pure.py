#!/usr/bin/env python3
"""Phase 1 of the day-trader-skill study: the pack's ORB rule run PURELY (no added filters).

  P1  313 US stocks, Switch CFD M5 bid bars 2024-05..2026-11 (data/us_m5), pack defaults:
      OR 15, stop or_mid, target 1R and 2R, window 09:45-15:30, flat 15:55, >= $5,
      at most 3 entries/day in trigger order (ties by prior-day dollar volume), 1% risk each.
  P2  US index CFDs SPX500/NAS100/US30/US2000, OANDA M5 2003-2026, same rule, one trade/index/day.
  P3  Gold and BTC, the same NY-open ORB (OANDA M5).

Every cell is priced three ways (round trip, price units):
  gross      0
  real-share $0.02/share (2 x ($0.005 commission + $0.005 half-spread), IBKR-style), P1 only
  CFD        Switch: stocks = the bar's own quoted spread (feed is BID: buy at ask, sell at bid);
             indices/gold/BTC = census spread (US500s 1.5, USTECs 1.9, US30s 2.6, US2000s 1.3,
             XAUUSDs 0.27; BTC 4.46bp of price)
Baselines beside each cell:
  EOD   the same entries held to 15:55 (no stop/target): what the bracket adds;
  RAND  a random entry slot in the same window on the same session, held to 15:55, in the same R units:
        the intraday drift a long-only rule harvests for free (memory: benchmark vs holding).

    .venv/bin/python scripts/dts_run_pure.py            # writes data/v5_runs/dts/pure/
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "dts" / "pure"
CENSUS = ROOT / "data" / "v5_runs" / "symbol_census" / "switch_census.csv"
IDX = {"SPX500USD": 1.5, "NAS100USD": 1.9, "US30USD": 2.6, "US2000USD": 1.3}
OTHER = {"XAUUSD": ("abs", 0.27), "BTCUSD": ("bp", 4.46)}
RNG = np.random.default_rng(19)


def eod_and_rand(S, trades, first=E.SLOT_0945_END, last=E.SLOT_1530_END):
    """R_rand: a RANDOM session (any day, not only breakout days: those are up-days by construction) and a
    random slot, long to 15:55, in the trade's own risk units (risk as a fraction of its entry)."""
    for t in trades:
        D = S[t["_d"]]
        t["R_eod"] = (D[E.SLOT_1555_END, E.C] - t["entry"]) / t["risk"]
        R2 = S[int(RNG.integers(0, len(S)))]
        k = int(RNG.integers(max(first, 3), last + 1))
        t["R_rand"] = (R2[E.SLOT_1555_END, E.C] / R2[k, E.C] - 1) / (t["risk"] / t["entry"])


def run_one(days, S, rule):
    tr = []
    for d in range(len(S)):
        t = E.one_session(S[d], rule)
        if t is not None:
            t["date"], t["_d"] = days[d], d
            tr.append(t)
    eod_and_rand(S, tr)
    return tr


def book(tf, cost_col, all_days, max_per_day, risk=0.01):
    x = tf.copy()
    x["R_net"] = x.R - x[cost_col] / x.risk
    x = x.sort_values(["date", "slot", "rank"], ascending=[True, True, False])
    if max_per_day:
        x = x.groupby("date", group_keys=False).head(max_per_day)
    r = (x.groupby("date").R_net.sum() * risk).reindex(all_days).fillna(0.0)
    return r, x


def line(name, r, x, col="R_net"):
    s = E.stats(r)
    base = 1 / (1 + x.target_r.iloc[0]) if "target_r" in x and np.isfinite(x.target_r.iloc[0]) else float("nan")
    hit = (x.outcome == "target").mean()
    return (f"  {name:<34} n {len(x):>6}  hit {100 * hit:5.1f}% (b/e {100 * base:4.1f}%)  "
            f"EV {x[col].mean():+.3f}R  SR {s['sharpe']:+6.2f}  H1 {s.get('h1', np.nan):+5.2f} "
            f"H2 {s.get('h2', np.nan):+5.2f}  maxDD {100 * s.get('maxdd', np.nan):6.1f}%"), s


def p1(lines, rows):
    cen = pd.read_csv(CENSUS).set_index("name")
    syms = sorted(f.name[:-7] for f in (ROOT / "data" / "us_m5").glob("*.csv.gz"))
    allt, alldays = {1.0: [], 2.0: []}, set()
    for i, sym in enumerate(syms):
        point = 10.0 ** -int(cen.loc[sym, "digits"]) if sym in cen.index else 0.001
        try:
            days, S = E.load_switch_us(sym, point)
        except Exception as exc:  # noqa: BLE001
            print("skip", sym, exc); continue
        if len(days) < 60:
            continue
        alldays.update(days)
        dv = pd.Series(S[:, :, E.C].mean(1) * np.nansum(S[:, :, E.V], 1), index=days).shift(1)
        pc = pd.Series(S[:, -1, E.C], index=days).shift(1)
        for tr in allt:
            for t in run_one(days, S, E.Rule(target_r=tr)):
                if not (pc.get(t["date"], np.nan) >= 5):      # scan.py --min-price 5 on the prior close
                    continue
                t.update(sym=sym, rank=float(dv.get(t["date"], 0) or 0), target_r=tr)
                allt[tr].append(t)
        if i % 50 == 0:
            print(f"  P1 {i}/{len(syms)} {sym}", flush=True)
    all_days = pd.DatetimeIndex(sorted(alldays))
    lines.append(f"\nP1  US stocks (Switch CFD M5), {len(syms)} names, {all_days[0]:%Y-%m-%d} -> {all_days[-1]:%Y-%m-%d}")
    for tr, T in allt.items():
        tf = pd.DataFrame(T).drop(columns=["_d"])
        tf["c_gross"], tf["c_real"], tf["c_cfd"] = 0.0, 0.02, tf.spread
        tf.to_parquet(OUT / f"p1_trades_{tr:g}R.parquet")
        lines.append(f" target {tr:g}R  (spread per side in R, median {np.median(tf.spread / tf.risk):.2f})")
        for mp, lab in ((3, "pack: 3/day"), (0, "all triggers")):
            for cc, cl in (("c_gross", "gross"), ("c_real", "real-share"), ("c_cfd", "Switch CFD")):
                r, x = book(tf, cc, all_days, mp, 0.01 if mp else 0.01 / 10)
                s, st = line(f"{lab:<13} {cl}", r, x)
                lines.append(s); rows.append(dict(run="P1", target=tr, book=lab, cost=cl, **st))
            x = tf.copy()
            lines.append(f"    baselines (gross EV/trade): bracket {x.R.mean():+.3f}R | same entry to 15:55 "
                         f"{x.R_eod.mean():+.3f}R | random entry to 15:55 {x.R_rand.mean():+.3f}R")


def p23(lines, rows, syms, cost_of, tag):
    rets = {}
    for sym in syms:
        try:
            days, S = E.load_oanda_m5(sym)
        except Exception as exc:  # noqa: BLE001
            lines.append(f"  {sym}: load failed {exc}"); continue
        if len(days) < 200:
            lines.append(f"  {sym}: only {len(days)} full sessions"); continue
        all_days = pd.DatetimeIndex(days)
        lines.append(f"\n{tag} {sym}: {len(days)} full NY sessions {days[0]:%Y-%m-%d} -> {days[-1]:%Y-%m-%d}")
        for tr in (1.0, 2.0):
            T = run_one(days, S, E.Rule(target_r=tr, cents=False))
            if not T:
                continue
            tf = pd.DataFrame(T).drop(columns=["_d"])
            tf["rank"], tf["target_r"], tf["sym"] = 0.0, tr, sym
            tf["c_gross"] = 0.0
            tf["c_cfd"] = [cost_of(sym, e) for e in tf.entry]
            tf.to_parquet(OUT / f"{tag.lower()}_{sym}_{tr:g}R.parquet")
            for cc, cl in (("c_gross", "gross"), ("c_cfd", "Switch CFD")):
                r, x = book(tf, cc, all_days, 1)
                s, st = line(f"{tr:g}R {cl}", r, x)
                lines.append(s); rows.append(dict(run=tag, sym=sym, target=tr, cost=cl, **st))
                rets[(sym, tr, cl)] = r
            lines.append(f"    baselines (gross EV/trade): bracket {tf.R.mean():+.3f}R | same entry to 15:55 "
                         f"{tf.R_eod.mean():+.3f}R | random entry to 15:55 {tf.R_rand.mean():+.3f}R | "
                         f"spread/R median {np.median(tf.c_cfd / tf.risk):.3f}")
    return rets


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    lines, rows = ["DAY-TRADER-SKILL ORB, PURE (pack defaults; stop-first same-bar rule = pessimistic bound)"], []
    which = sys.argv[1:] or ["P1", "P2", "P3"]
    if "P1" in which:
        p1(lines, rows)
    if "P2" in which:
        rets = p23(lines, rows, list(IDX), lambda s, e: IDX[s], "P2")
        for tr in (1.0, 2.0):
            for cl in ("gross", "Switch CFD"):
                parts = [rets[k] for k in rets if k[1] == tr and k[2] == cl]
                if parts:
                    r = pd.concat(parts, axis=1).fillna(0.0).mean(1)
                    st = E.stats(r)
                    lines.append(f"  P2 4-index equal-weight book {tr:g}R {cl}: SR {st['sharpe']:+.2f} "
                                 f"H1 {st['h1']:+.2f} H2 {st['h2']:+.2f} maxDD {100 * st['maxdd']:.1f}%")
                    rows.append(dict(run="P2-book", target=tr, cost=cl, **st))
    if "P3" in which:
        p23(lines, rows, list(OTHER),
            lambda s, e: OTHER[s][1] if OTHER[s][0] == "abs" else e * OTHER[s][1] / 1e4, "P3")
    txt = "\n".join(lines)
    print(txt)
    (OUT / f"report_{'_'.join(which)}.txt").write_text(txt + "\n")
    pd.DataFrame(rows).to_csv(OUT / f"cells_{'_'.join(which)}.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
