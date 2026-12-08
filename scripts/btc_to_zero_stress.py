#!/usr/bin/env python3
"""What happens to the live XAU+BTC book if BTC goes to zero? Appends synthetic collapse paths to the real
BTC D1 history and runs the LIVE position engine (champ_recipe_lo + vol-target + buffer, v5_basket_challenge)
at the live account weights (standard model, 7% vol dial). Reports the account loss from the BTC leg.

    .venv/bin/python scripts/btc_to_zero_stress.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import v5_basket_challenge as B  # noqa: E402

B.CLASSES = {"xau": ["XAUCHAMP"], "crypto": ["BTC"]}
B.CLASS_W = None
W, _, _ = B.build(start="2016-01-01")
w = W["BTC"]

real = pd.read_csv(ROOT / "data/BTC_D1_long.csv", parse_dates=["time"], index_col="time").sort_index()
real = real[~real.index.duplicated(keep="last")]
sp_frac = float((real["spread"] / real["close"]).iloc[-250:].median())


def path(kind, rng):
    p0, n = real["close"].iloc[-1], 400
    if kind == "slow bleed -99% over 12 months":
        mu = np.log(0.01) / 365
        r = mu + rng.normal(0, 0.8 / np.sqrt(365), 365)
    elif kind == "crash -95% over 60 days":
        r = np.log(0.05) / 60 + rng.normal(0, 1.2 / np.sqrt(365), 60)
    elif kind == "two-day collapse -50% then -90%":
        r = np.log([0.5, 0.1])
    elif kind == "overnight gap -99% (fraud/ban)":
        r = np.log([0.01])
    r = np.concatenate([r, rng.normal(0, 0.02, n - len(r))])   # then it lies near zero
    px = p0 * np.exp(np.cumsum(r))
    idx = pd.date_range(real.index[-1] + pd.Timedelta(days=1), periods=n, freq="D")
    return pd.Series(px, idx)


def run(close):
    df = pd.DataFrame({"close": close})
    df["spread_px"] = df["close"] * sp_frac
    fc = B.champ_recipe_lo(df["close"])
    ret = df["close"].pct_change()
    vol = ret.ewm(halflife=42, min_periods=20).std() * np.sqrt(252)
    lp = B._buffered_pos(fc, vol, df["spread_px"], df["close"], 252)
    pos = lp.shift(1).fillna(0.0)
    acct = w * (pos * ret - pos.diff().abs() * sp_frac).fillna(0.0)    # account return from the BTC leg
    return lp, acct, fc


lp0, _, fc0 = run(real["close"])
print(f"live BTC account weight w={w:.3f}; today's BTC exposure = {w * lp0.iloc[-1]:.2f}x equity "
      f"(forecast {fc0.iloc[-1]:.2f}, floor 0.15); typical 2016+ median {w * lp0.loc['2016':].median():.2f}x")
print(f"(1.00x = a position worth the whole account; a total wipe-out of BTC at that size = -100%)\n")
rng = np.random.default_rng(1)
for kind in ("slow bleed -99% over 12 months", "crash -95% over 60 days",
             "two-day collapse -50% then -90%", "overnight gap -99% (fraud/ban)"):
    worst, worst_day, exp_start, exp_end = [], [], [], []
    for _ in range(200):
        c = pd.concat([real["close"], path(kind, rng)])
        lp, acct, fc = run(c)
        a = acct.loc[real.index[-1] + pd.Timedelta(days=1):]
        eq = (1 + a).cumprod()
        worst.append(eq.min() - 1)
        worst_day.append(a.min())
        exp_end.append(w * lp.loc[a.index].iloc[60] if len(a) > 60 else np.nan)
    print(f"{kind:<34} account loss from BTC: median {100 * np.median(worst):+.1f}%  worst {100 * np.min(worst):+.1f}%;  "
          f"worst single day {100 * np.min(worst_day):+.1f}%;  exposure after 60d {np.nanmedian(exp_end):.3f}x")
