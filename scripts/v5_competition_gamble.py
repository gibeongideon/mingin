#!/usr/bin/env python3
"""Competition-style gamble on the ZigZag bottom entry (branch competition-gamble, 2026-12-15).

The objective is NOT Sharpe. It is the distribution of a short CONTEST: start $10,000, run 30
calendar days, and read P(blown), P(>= +20/50/100%), median and mean. Each contest is simulated
independently (a fresh account), starting every 7 days across the whole history.

Entry: the live ZigZag B signal (P(bottom) >= 0.60 + intraday circuit breaker), next-bar open.
Money management variants (all long-only, one basket at a time):
    FIX r      ZigZag B exits (3-ATR trail, TP 4.3R, 120h), risk r of equity per trade
    MART       averaging down: base notional = b x equity; add m x the previous lot every
               `step` ATR lower, up to N levels; close ALL when price >= average entry +
               tp ATR; after the last level, a stop `step` ATR below it (or none: ride to
               stop-out); max hold 120h.
    PYR        anti-martingale: start at risk r, add `half` x the previous lot every +step
               ATR (up to N adds), whole basket on a 3-ATR trail, max hold 240h.
Costs: spread per oz (0.34 Goat/Switch, 0.25 CME) paid on every add; swap ignored (<= 30 days).
Stop-out: equity < 50% of required margin at 1:100 (notional/200). Bar order is pessimistic
(low is checked before high inside a bar).
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.v5_zigzag_long_history as Z  # noqa: E402
from scripts.v5_zigzag_fall_gate import circuit, daily as zdaily  # noqa: E402
OUT = ROOT / "data/v5_runs/competition_gamble"
START, DAYS = 10_000.0, 30

VARIANTS = {
    "FIX 0.25% (live B)": dict(kind="fix", r=0.0025),
    "FIX 2%":             dict(kind="fix", r=0.02),
    "FIX 5%":             dict(kind="fix", r=0.05),
    "MART x2 step1 N6 stop":   dict(kind="mart", b=1.0, m=2.0, step=1.0, N=6, tp=1.0, stop=True),
    "MART x2 step2 N6 stop":   dict(kind="mart", b=1.0, m=2.0, step=2.0, N=6, tp=1.0, stop=True),
    "MART x1.5 step1 N8 stop": dict(kind="mart", b=1.0, m=1.5, step=1.0, N=8, tp=1.0, stop=True),
    "MART x2 step1 N6 NOSTOP": dict(kind="mart", b=1.0, m=2.0, step=1.0, N=6, tp=1.0, stop=False),
    "MART x2 step2 N5 b3":     dict(kind="mart", b=3.0, m=2.0, step=2.0, N=5, tp=1.0, stop=True),
    "PYR r2% half step1.5 N4": dict(kind="pyr", r=0.02, half=0.5, step=1.5, N=4),
    "PYR r5% half step1.5 N4": dict(kind="pyr", r=0.05, half=0.5, step=1.5, N=4),
    "PYR r5% same step1.5 N4": dict(kind="pyr", r=0.05, half=1.0, step=1.5, N=4),
}


def contest(v, o, h, l, c, at, fire, i0, i1, spr):
    cash, i, ntr = START, i0, 0
    while i < i1 - 1:
        if not fire[i] or not np.isfinite(at[i]):
            i += 1
            continue
        A, s = at[i], i + 1
        e0 = o[s] + spr
        lots, px = [], []          # oz held per add, fill price per add

        def eq(p):
            return cash + sum(q * (p - x) for q, x in zip(lots, px))

        def stopped(p):            # margin stop-out at the bar's worst price
            notional = sum(lots) * p
            return eq(p) < notional / 200.0

        if v["kind"] == "fix":
            risk = Z.TRAIL * A
            q = cash * v["r"] / risk
            lots, px = [q], [e0]
            sl, best, tp = e0 - risk, e0, e0 + Z.TP_R * risk
            exitp, j = None, s
            for j in range(s, i1):
                if l[j] <= sl:
                    exitp = min(sl, o[j]); break
                if h[j] >= tp:
                    exitp = max(tp, o[j]); break
                if j - s >= Z.MAX_HOLD:
                    exitp = o[j]; break
                best = max(best, h[j]); sl = max(sl, best - Z.TRAIL * at[j])
            if exitp is None:
                exitp = c[j]
        elif v["kind"] == "mart":
            q0 = v["b"] * cash / e0
            lots, px = [q0], [e0]
            nxt, exitp, j = e0 - v["step"] * A, None, s
            for j in range(s, i1):
                # adds triggered by the low (limit fills at the level)
                added = False
                while len(lots) < v["N"] and l[j] <= nxt:
                    added = True
                    lots.append(lots[-1] * v["m"]); px.append(nxt + spr); nxt -= v["step"] * A
                avg = sum(q * x for q, x in zip(lots, px)) / sum(lots)
                if v["stop"] and len(lots) == v["N"] and l[j] <= px[-1] - v["step"] * A:
                    exitp = min(px[-1] - v["step"] * A, o[j]); break
                if stopped(l[j]):
                    exitp = l[j]; break
                tgt = avg + v["tp"] * A
                if h[j] >= tgt and not added:   # pessimistic: a bar that filled an add cannot also hit TP
                    exitp = max(tgt, o[j]); break
                if j - s >= Z.MAX_HOLD:
                    exitp = o[j]; break
            if exitp is None:
                exitp = c[j]
        else:  # pyr
            risk = Z.TRAIL * A
            lots, px = [cash * v["r"] / risk], [e0]
            best, sl, nxt, exitp, j = e0, e0 - risk, e0 + v["step"] * A, None, s
            for j in range(s, i1):
                if l[j] <= sl:
                    exitp = min(sl, o[j]); break
                if stopped(l[j]):
                    exitp = l[j]; break
                while len(lots) <= v["N"] and h[j] >= nxt:
                    lots.append(lots[-1] * v["half"]); px.append(nxt + spr); nxt += v["step"] * A
                if j - s >= 2 * Z.MAX_HOLD:
                    exitp = o[j]; break
                best = max(best, h[j]); sl = max(sl, best - Z.TRAIL * at[j])
            if exitp is None:
                exitp = c[j]
        cash = max(eq(exitp), 0.0)
        ntr += 1
        if cash <= START * 0.02:   # blown: nothing left to trade
            return 0.0, ntr
        i = j + 1
    return cash, ntr


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    L = ["COMPETITION GAMBLE — 30-day contests from $10,000, a new contest every 7 days",
         "Entry = live ZigZag B signal + circuit breaker. Goal: big upside with survival, not Sharpe.", ""]
    for src, spr in (("switch", 0.34), ("cme", 0.25)):
        cfg = Z.SRC[src]
        g = Z.load(src, cfg["gold"])
        p = pd.read_csv(Z.OUT / src / "probs.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(g.index).to_numpy()
        fire = np.isfinite(p) & (p >= Z.THR) & ~circuit(g, zdaily(g), 1.0, "day") & (g.index >= pd.Timestamp(cfg["start"]))
        o, h, l, c = (g[x].to_numpy() for x in ("open", "high", "low", "close"))
        at = Z.atr(g).to_numpy()
        T = g.index
        starts = pd.date_range(cfg["start"], T[-1] - pd.Timedelta(days=DAYS), freq="7D")
        idx = [(T.searchsorted(t), T.searchsorted(t + pd.Timedelta(days=DAYS))) for t in starts]
        L.append(f"== {src.upper()} gold H1, {len(idx)} contests {starts[0]:%Y-%m}..{starts[-1]:%Y-%m}, spread ${spr}/oz")
        L.append(f"{'variant':26s} {'blown':>6s} {'<-50%':>6s} {'>=+20%':>7s} {'>=+50%':>7s} {'>=+100%':>8s}"
                 f" {'median':>8s} {'mean':>8s} {'best':>8s} {'trades':>6s}")
        rows = []
        for name, v in VARIANTS.items():
            res = np.array([contest(v, o, h, l, c, at, fire, a, b, spr) for a, b in idx])
            R = res[:, 0] / START - 1
            rows.append(dict(src=src, variant=name, blown=(res[:, 0] == 0).mean(), lt50=(R <= -0.5).mean(),
                             ge20=(R >= .2).mean(), ge50=(R >= .5).mean(), ge100=(R >= 1).mean(),
                             median=np.median(R), mean=R.mean(), best=R.max(), trades=res[:, 1].mean()))
            r = rows[-1]
            L.append(f"{name:26s} {r['blown']:6.1%} {r['lt50']:6.1%} {r['ge20']:7.1%} {r['ge50']:7.1%} {r['ge100']:8.1%}"
                     f" {r['median']:+8.1%} {r['mean']:+8.1%} {r['best']:+8.0%} {r['trades']:6.1f}")
            print(L[-1], flush=True)
        pd.DataFrame(rows).to_csv(OUT / f"results_{src}.csv", index=False)
        L.append("")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
