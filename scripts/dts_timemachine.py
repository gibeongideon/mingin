#!/usr/bin/env python3
"""Vectorised port of the pack's Time Machine (timemachine.py::build_pool + simulate) and an 'improved' variant.

PACK  pool[i] = every prior full session's bar i as (o,h,l,c) / bar i-1's close (59 sessions); each replay walks
      bars k+1..last drawing, for bar i, a random prior session's bar at slot clip(i + U{-2..2}, 1, 77), i.i.d.;
      stop first, then target; else mark at `last`. Verdict share = p_t / (p_t + p_s) vs breakeven 1/(1+R).
SESSION (improved) draw ONE whole prior session per replay and replay its bars k+1..last in order (keeps the
      intraday autocorrelation / vol clustering the i.i.d. draw destroys).
Same statistics as the pack; RNG differs (numpy), so numbers agree in distribution, not bit for bit
(tests/test_dts_engine.py checks the TSLA fixture within Monte Carlo error).
"""
from __future__ import annotations

import numpy as np

SESSION_BARS = 78


def ratios(P: np.ndarray) -> np.ndarray:
    """P[s, i, (o,h,l,c,...)] prior sessions -> Q[s, i, 4] = bar i / close of bar i-1 (slot 0 unused)."""
    Q = np.full(P.shape[:2] + (4,), np.nan)
    pc = P[:, :-1, 3:4]
    Q[:, 1:, :] = P[:, 1:, :4] / pc
    return Q


def simulate(Q, entry, stop, target, k, last, replays=2000, seed=19, window=2, mode="pack"):
    rng = np.random.default_rng(seed)
    ns = Q.shape[0]
    bars = np.arange(k + 1, last + 1)
    nb = len(bars)
    if nb <= 0:
        return dict(p_target=0.0, p_stop=0.0, p_neither=1.0, avg_R=0.0)
    if mode == "pack":
        sl = np.clip(bars[None, :] + rng.integers(-window, window + 1, size=(replays, nb)), 1, SESSION_BARS - 1)
        ss = rng.integers(0, ns, size=(replays, nb))
        X = Q[ss, sl]                                   # replays x nb x 4
    else:
        ss = rng.integers(0, ns, size=replays)
        X = Q[ss][:, bars]                              # whole sessions, in order
    cl = np.cumprod(X[:, :, 3], axis=1)
    prev = np.concatenate([np.ones((replays, 1)), cl[:, :-1]], axis=1)
    lo, hi = entry * prev * X[:, :, 2], entry * prev * X[:, :, 1]
    long = target > entry
    hit_s = (lo <= stop) if long else (hi >= stop)
    hit_t = (hi >= target) if long else (lo <= target)
    big = nb + 1
    fs = np.where(hit_s.any(1), hit_s.argmax(1), big)
    ft = np.where(hit_t.any(1), hit_t.argmax(1), big)
    stop_first = (fs <= ft) & (fs < big)                # same bar -> stop (the pack's conservative rule)
    tgt_first = (ft < fs)
    risk = abs(entry - stop)
    r_t = abs(target - entry) / risk
    endp = entry * cl[:, -1]
    R = np.where(tgt_first, r_t, np.where(stop_first, -1.0, ((endp - entry) if long else (entry - endp)) / risk))
    return dict(p_target=float(tgt_first.mean()), p_stop=float(stop_first.mean()),
                p_neither=float(1 - tgt_first.mean() - stop_first.mean()), avg_R=float(np.nanmean(R)))


def lean(mc, r_target):
    """Pack verdict arithmetic: share of decided replays that hit the target, minus breakeven 1/(1+R)."""
    dec = mc["p_target"] + mc["p_stop"]
    if dec <= 0:
        return 0.0
    return mc["p_target"] / dec - 1 / (1 + r_target)
