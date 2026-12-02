#!/usr/bin/env python3
"""Is the Goat Pay Later funded stage worth the $598 activation fee for the gold PDH bot? (user 2026-12-02)
Funded rules: daily 3%, max loss 6% TRAILING (locks at the initial balance; resets to 6% below initial after each payout),
FLOATING LOSS 2% of all open trades = account closed, min 5 profitable days per payout (a profitable day = closed profit
>= 0.5% of initial), consistency 30% (best day <= 30% of the period's profit), payouts every 14 days, split 80%.
Per-trade R from the PDH trade list (data/v5_runs/intraday_day_signal/pdh_trades.parquet, OANDA M1 2007-26, stop 1 ATR,
flat at the day's close). Floating loss of a trade is at least its stop (1R) and more on a gap (realised R < -1).
Block bootstrap over days (21), 3 x 2000 paths, 12 months funded.
    python scripts/v5_paylater_funded_check.py
"""
import numpy as np
import pandas as pd

d = pd.read_parquet("data/v5_runs/intraday_day_signal/pdh_trades.parquet")
d = d[d.index >= "2007-01-01"]
on = d.on.to_numpy()
R = np.nan_to_num(np.where(on, d.ret * d.entry / d.atr, 0.0))
FEE, SPLIT, DAYS, BLOCK, N = 598.0, 0.80, 252, 21, 2000


def sim(risk, seed):
    rng = np.random.default_rng(seed)
    pays, breach, reason, n_pay = [], 0, {"daily": 0, "trail": 0, "float": 0}, []
    for _ in range(N):
        idx = []
        while len(idx) < DAYS:
            s = rng.integers(0, len(R)); idx.extend(range(s, s + rng.geometric(1 / BLOCK)))
        idx = np.array(idx[:DAYS]) % len(R)
        bal, peak, paid, prof_days, per_start, best, k, alive = 1.0, 1.0, 0.0, 0, 1.0, 0.0, 0, True
        for t, i in enumerate(idx):
            if on[i]:
                worst = risk * max(1.0, -R[i])                    # intraday floating loss on this trade
                if worst >= 0.02:
                    breach += 1; reason["float"] += 1; alive = False; break
                pnl = risk * R[i]
                if pnl <= -0.03:
                    breach += 1; reason["daily"] += 1; alive = False; break
                bal += pnl
                peak = max(peak, bal)
                floor = min(peak - 0.06, 1.0)
                if bal <= floor:
                    breach += 1; reason["trail"] += 1; alive = False; break
                if pnl >= 0.005:
                    prof_days += 1
                best = max(best, pnl)
            if (t + 1) % 10 == 0:                                 # every 14 calendar days ~ 10 trading days
                per = bal - per_start
                if prof_days >= 5 and per > 0 and best <= 0.30 * per and bal > 1.0:
                    paid += (bal - 1.0); k += 1
                    bal, peak, per_start, prof_days, best = 1.0, 1.0, 1.0, 0, 0.0
        pays.append(paid * 100_000 * SPLIT); n_pay.append(k)
    return np.array(pays), breach / N, reason, np.array(n_pay)


print("Goat Pay Later FUNDED stage, gold PDH bot, 12 months, 100K, fee $598, split 80%")
print(f"{'risk/trade':>10} {'P(>=1 payout)':>14} {'payouts/yr':>11} {'mean $/yr':>10} {'median $/yr':>12} "
      f"{'P(account lost)':>16} {'lost by: float/daily/trail':>28} {'mean net of fee':>16}")
for risk in (0.0025, 0.005, 0.0075, 0.01, 0.015):
    P, B, RS, K = [], 0.0, {"daily": 0, "trail": 0, "float": 0}, []
    for s in range(3):
        p, b, rs, k = sim(risk, s); P.append(p); B += b / 3; K.append(k)
        for x in RS: RS[x] += rs[x]
    P, K = np.concatenate(P), np.concatenate(K)
    tot = sum(RS.values()) or 1
    print(f"{100 * risk:>9.2f}% {100 * (K > 0).mean():>13.1f}% {K.mean():>11.2f} {P.mean():>10,.0f} {np.median(P):>12,.0f} "
          f"{100 * B:>15.1f}% {100 * RS['float'] / tot:>9.0f}%/{100 * RS['daily'] / tot:>3.0f}%/{100 * RS['trail'] / tot:>3.0f}% "
          f"{P.mean() - FEE:>+16,.0f}")
wins = R[on.astype(bool)]
print(f"\nPDH trades: {len(wins)} over {len(R)} days ({len(wins) / len(R) * 252:.0f}/yr); share of trades >= +1R: {(wins >= 1).mean():.1%}, "
      f">= +0.5R: {(wins >= 0.5).mean():.1%}, >= +0.67R: {(wins >= 0.667).mean():.1%}; worst {wins.min():.2f}R; R <= -2: {(wins <= -2).mean():.2%}")
