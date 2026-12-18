#!/usr/bin/env python3
"""SAFE CONTINUOUS STRUCTURE PYRAMID for FundingPips (user 2026-12-18).

User asks: "more safe pyramid with SL" / "lose less when you lose, win much when you win" /
"continuous, direction from how the CURRENT structure looks, not history, short time frame".

ENGINE (risk-budget pyramid, both directions)
  Always in the market: when flat (and the day is not halted) open a pyramid at the next bar.
  Size so `stop` x ATR(14, this TF) = r0 of equity; broker SL there.
  Add the same lots every +step ATR (ATR frozen at entry), up to N adds, ONLY if all legs' common
  stop can be raised so the WHOLE pyramid still risks at most the first trade's $ (r0) with >= 1 ATR
  of room below the add price. All legs trail 3 ATR(now) behind the best price.
  Max loss of any pyramid = r0 (+ gaps/slippage). Bot daily stop `guard` vs day-start equity.
DIRECTION
  STRUCT k   market structure on the bars themselves: fractal swing highs/lows (k bars each side,
             known only k bars later). Close above the last confirmed swing high -> UP, close below
             the last confirmed swing low -> DOWN, otherwise keep the last state. No training, no
             history model: only the current swing structure.
  +flip      also close the pyramid at the bar close when the structure flips against it.
  LONG       always long (gold drift benchmark).
  RANDOM     coin-flip direction per pyramid, 20 seeds (THE CONTROL).

PRE-REGISTERED (before the first run)
  Primary cell: STRUCT k3 on M15, no flip. Structure direction is real only if its mean pyramid
  P&L beats ALL 20 random-direction seeds (p < 0.05) on BOTH sources (OANDA M5 2015-26, Switch M5
  Apr-Dec 2026). Other cells are exploratory (reported, not selectable without the same test).
  "Safe" shape is met if avg losing pyramid <= r0 + 0.25% and win/loss payoff >= 3.
Costs per leg 0.8bp of price (FundingPips XAUUSD 0.54bp + $5/lot commission ~ 0.68bp);
swap long -6.76%/yr, short -1%/yr of notional per day held. Pessimistic bar order: the stop is
checked before adds; a bar that fills an add is also tested against the raised stop.
FundingPips rules for the challenge table: fail at -5% vs day-start equity, -10% vs start.
Server day = NY + 7h (17:00 NY roll).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/v5_runs/safe_pyramid"
TRAIL, COST_BP, SW_L, SW_S = 3.0, 0.8, 0.0676, 0.01
ENG = dict(r0=0.01, stop=3.0, step=1.5, N=4, guard=0.02, hold_h=120)
N_RANDOM = 20


def load(src: str, tf: str) -> pd.DataFrame:
    if src == "oanda":
        d = pd.read_parquet(ROOT / "data/oanda_hf/5/XAUUSD.parquet")
        t = pd.to_datetime(d.time, unit="s", utc=True)
        srv = t.dt.tz_convert("America/New_York").dt.tz_localize(None) + pd.Timedelta(hours=7)
        d = d.assign(srv=srv.values).set_index("srv")[["open", "high", "low", "close"]]
        d = d[d.index >= "2015-01-01"]
    else:
        d = pd.read_parquet(ROOT / "data/rev15_switch/classic/XAUUSD_M5.parquet")
        d = d.assign(srv=pd.to_datetime(d.time, unit="s")).set_index("srv")[["open", "high", "low", "close"]]
    d = d[~d.index.duplicated()].sort_index()
    if tf != "M5":
        d = d.resample(tf.replace("M", "") + "min", label="left", closed="left").agg(
            dict(open="first", high="max", low="min", close="last")).dropna()
    return d


def atr(d: pd.DataFrame, n: int = 14) -> np.ndarray:
    pc = d.close.shift(1)
    tr = np.maximum(d.high - d.low, np.maximum((d.high - pc).abs(), (d.low - pc).abs()))
    return tr.rolling(n).mean().to_numpy()


def structure(d: pd.DataFrame, k: int) -> np.ndarray:
    """+1/-1 state at each bar CLOSE from confirmed fractal swings (known k bars after the pivot)."""
    h, l, c = d.high, d.low, d.close
    w = 2 * k + 1
    is_hi = h.rolling(w, center=True).max().eq(h)
    is_lo = l.rolling(w, center=True).min().eq(l)
    sh = h.where(is_hi).shift(k).ffill()       # level becomes known k bars after the pivot bar
    sl = l.where(is_lo).shift(k).ffill()
    st = pd.Series(np.where(c > sh, 1.0, np.where(c < sl, -1.0, np.nan)), index=d.index).ffill().fillna(0)
    return st.to_numpy()


def run(d, at, dirs, mode, flip=False, seed=0):
    """Continuous run from equity 1.0. Returns per-day (close eq, min eq) and pyramid P&L list."""
    o0, h0, l0, c0 = (d[x].to_numpy() for x in ("open", "high", "low", "close"))
    day = d.index.normalize().to_numpy()
    bars_h = pd.Series(d.index).diff().median().total_seconds() / 3600
    hold = int(ENG["hold_h"] / bars_h)
    rng = np.random.default_rng(seed)
    cash, legs, sg = 1.0, [], 1
    sl = best = nxt = risk = A = 0.0
    k0 = 0
    day_eq, day_min, halted = 1.0, 1.0, False
    out_day, out_close, out_min, pyr = [], [], [], []

    def eq(P):
        return cash + sum(q * (P - x) for q, x in legs)

    for j in range(1, len(o0)):
        O, H, L, C = (o0[j], h0[j], l0[j], c0[j]) if sg > 0 else (-o0[j], -l0[j], -h0[j], -c0[j])
        if day[j] != day[j - 1]:
            out_day.append(day[j - 1]); out_close.append(eq(c0[j - 1] * sg) if legs else cash)
            out_min.append(day_min)
            if legs:
                cash -= sum(q for q, _ in legs) * abs(O) * (SW_L if sg > 0 else SW_S) / 365
            day_eq = eq(O) if legs else cash
            day_min, halted = day_eq, False
        if not legs and not halted and np.isfinite(at[j - 1]) and at[j - 1] > 0:
            s = 1 if mode == "long" else int(rng.choice((-1, 1))) if mode == "random" else int(dirs[j - 1])
            if s != 0:
                sg = s
                O, H, L, C = (o0[j], h0[j], l0[j], c0[j]) if sg > 0 else (-o0[j], -l0[j], -h0[j], -c0[j])
                A = at[j - 1]
                cost = abs(O) * COST_BP * 1e-4
                e0 = O + cost
                q = ENG["r0"] * cash / (ENG["stop"] * A)
                legs, sl, best, nxt = [(q, e0)], e0 - ENG["stop"] * A, O, e0 + ENG["step"] * A
                risk, k0, eq_entry = ENG["r0"] * cash, j, cash
        if legs:
            exitp = None
            if L <= sl:
                exitp = min(sl, O)
            else:
                added = False
                while len(legs) <= ENG["N"] and H >= nxt:
                    q1, px = legs[0][0], nxt + abs(O) * COST_BP * 1e-4
                    Lg = legs + [(q1, px)]
                    tot = sum(q for q, _ in Lg)
                    s_new = sum(q * x for q, x in Lg) / tot - risk / tot
                    if s_new > px - A:
                        break
                    legs, sl, added = Lg, max(sl, s_new), True
                    nxt += ENG["step"] * A
                if added and L <= sl:
                    exitp = sl
                elif flip and dirs[j] == -sg:
                    exitp = C
                elif j - k0 >= hold:
                    exitp = C
            worst = eq(L if exitp is None else min(L, exitp))
            day_min = min(day_min, worst)
            if exitp is None and worst <= day_eq * (1 - ENG["guard"]):
                tot = sum(q for q, _ in legs)
                exitp = min(O, (day_eq * (1 - ENG["guard"]) - cash + sum(q * x for q, x in legs)) / tot)
                halted = True
            if exitp is not None:
                cash = eq(exitp)
                pyr.append(cash / eq_entry - 1)
                legs = []
                day_min = min(day_min, cash)
            else:
                best = max(best, H)
                if np.isfinite(at[j]):
                    sl = max(sl, best - TRAIL * at[j])
    out_day.append(day[-1]); out_close.append(cash if not legs else eq(c0[-1] * sg)); out_min.append(day_min)
    return np.array(out_close), np.array(out_min), np.array(pyr)


def challenges(E, M, target, days=42, every=5):
    """FundingPips-style windows on the daily path (scale-free: sizing is % of equity)."""
    res = []
    for s in range(1, len(E) - days, every):
        e0 = E[s - 1]
        r = "timeout"
        for k in range(s, s + days):
            if M[k] <= 0.90 * e0:
                r = "fail_max"; break
            if M[k] <= 0.95 * E[k - 1]:
                r = "fail_daily"; break
            if E[k] >= (1 + target) * e0:
                r = ("pass", k - s + 1); break
        res.append(r)
    n = len(res)
    passed = [x[1] for x in res if isinstance(x, tuple)]
    return dict(n=n, pass_=len(passed) / max(n, 1), fail_daily=sum(x == "fail_daily" for x in res) / max(n, 1),
                fail_max=sum(x == "fail_max" for x in res) / max(n, 1),
                med_days=float(np.median(passed)) if passed else np.nan)


def stats(P):
    win, loss = P[P > 0], P[P <= 0]
    return dict(pyrs=len(P), mean=P.mean() if len(P) else 0.0, hit=len(win) / max(len(P), 1),
                avg_win=win.mean() if len(win) else 0.0, avg_loss=loss.mean() if len(loss) else 0.0,
                worst=P.min() if len(P) else 0.0, best=P.max() if len(P) else 0.0,
                payoff=win.mean() / -loss.mean() if len(win) and len(loss) else np.nan)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    L = ["SAFE CONTINUOUS STRUCTURE PYRAMID — r0 1%, SL 3 ATR, same-lot adds every +1.5 ATR within the",
         "risk budget, 3-ATR trail, bot daily stop 2%. Pre-registration in the script header.", ""]
    rows = []
    for src in ("oanda", "switch"):
        for tf in ("M5", "M15"):
            d = load(src, tf)
            at = atr(d)
            L.append(f"== {src.upper()} {tf}: {len(d):,} bars {d.index[0]:%Y-%m-%d}..{d.index[-1]:%Y-%m-%d}")
            L.append(f"{'cell':18s} {'pyrs':>6s} {'mean':>7s} {'hit':>6s} {'avgWin':>7s} {'avgLoss':>8s} {'worst':>7s}"
                     f" {'best':>7s} {'payoff':>6s} {'yr ret':>7s} | {'pass5':>6s} {'pass8':>6s} {'failD':>6s} {'failM':>6s} {'days8':>5s}")
            cells = [("LONG", "long", None, False)]
            for k in (3, 6):
                dk = structure(d, k)
                cells += [(f"STRUCT k{k}", "dir", dk, False), (f"STRUCT k{k} +flip", "dir", dk, True)]
            rand_means = []
            for name, mode, dk, fl in cells + [(f"RANDOM s{s}", "random", None, False) for s in range(N_RANDOM)]:
                E, M, P = run(d, at, dk, mode, fl, seed=int(name[8:]) if mode == "random" else 0)
                yrs = (d.index[-1] - d.index[0]).days / 365.25
                cagr = E[-1] ** (1 / yrs) - 1 if E[-1] > 0 else -1
                st = stats(P)
                c5, c8 = challenges(E, M, 0.05), challenges(E, M, 0.08)
                row = dict(src=src, tf=tf, cell=name, cagr=cagr, **st, pass5=c5["pass_"], pass8=c8["pass_"],
                           fail_daily=c8["fail_daily"], fail_max=c8["fail_max"], days8=c8["med_days"])
                rows.append(row)
                if mode == "random":
                    rand_means.append(st["mean"])
                    continue
                L.append(f"{name:18s} {st['pyrs']:6d} {st['mean']:+7.3%} {st['hit']:6.1%} {st['avg_win']:+7.2%}"
                         f" {st['avg_loss']:+8.2%} {st['worst']:+7.2%} {st['best']:+7.2%} {st['payoff']:6.2f}"
                         f" {cagr:+7.1%} | {c5['pass_']:6.1%} {c8['pass_']:6.1%} {c8['fail_daily']:6.1%}"
                         f" {c8['fail_max']:6.1%} {c8['med_days']:5.0f}")
                print(L[-1], flush=True)
            R = np.array(rand_means)
            rr = [r for r in rows if r["src"] == src and r["tf"] == tf and r["cell"].startswith("RANDOM")]
            L.append(f"{'RANDOM x' + str(N_RANDOM):18s} mean pyramid P&L median {np.median(R):+.3%} "
                     f"[min {R.min():+.3%} max {R.max():+.3%}]; pass8 median {np.median([r['pass8'] for r in rr]):.1%}"
                     f", failD median {np.median([r['fail_daily'] for r in rr]):.1%}")
            for r in rows:
                if r["src"] == src and r["tf"] == tf and not r["cell"].startswith("RANDOM"):
                    r["beats_random"] = int((r["mean"] > R).sum())
            L.append("beats-random count (of " + str(N_RANDOM) + "): " + ", ".join(
                f"{r['cell']} {r['beats_random']}" for r in rows
                if r["src"] == src and r["tf"] == tf and not r["cell"].startswith("RANDOM")))
            L.append("")
            print("\n".join(L[-3:]), flush=True)
    pd.DataFrame(rows).to_csv(OUT / "results.csv", index=False)
    (OUT / "report.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
