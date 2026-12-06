#!/usr/bin/env python3
"""Faithful backtest engine for the day-trader-skill pack (external/day-trader-skill, commit 3d0f4ef).

The pack has ONE trade rule: long-only 15-minute opening-range breakout on 5-minute bars.
  * opening range (OR) = high/low of the first n = or_minutes/5 bars (09:30 ET start);
  * trigger = first CLOSED bar at slot >= n whose close is STRICTLY above the OR high;
    entry.py only accepts a trigger bar that ENDS in [09:45, 15:30] ET; optional volume >= X x OR-bar mean
    (failing bars are skipped, the scan keeps going);
  * entry price = the trigger bar's close;
  * stop (exit.py): or_mid (default) / or_low / pct / atr:K, floored to the cent for a long;
  * target = entry + R x risk (exit.py rounds half-up; the time machine's history_replay uses round());
  * bar by bar: STOP FIRST (low <= stop), then target (high >= target); else flat at 15:55 (exit.py)
    or at the --until close (history_replay, default 16:00);
  * one trade per symbol per day; check.py allows 3 trades/day and $50 risk per trade.

Two configurations of the same loop:
  mode="live"    = entry.py + exit.py + check.py as a trader would run them (window 09:45-15:30, flat 15:55);
  mode="history" = timemachine.py::history_replay verbatim (entry up to `last`, exit at `last` close).
tests/test_dts_engine.py proves mode="history" equals the vendor's own history_replay bar for bar.

Costs are NOT in the pack. We add them per trade in price units, round trip, and report gross beside net:
  R_net = R_gross - cost_rt / risk.

Session arrays: S[d, i, k], d = session, i = 5-minute slot 0..77 (09:30..15:55 bar starts), k = o,h,l,c,v,spread.
Only full 78-bar sessions are used (the pack's own `full_sessions` rule).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "external" / "day-trader-skill"
SESSION_BARS = 78
O, H, L, C, V, SP = range(6)
SLOT_0945_END, SLOT_1530_END = 2, 71       # a bar at slot i ENDS at 09:30 + 5(i+1)
SLOT_1555_END = 76                          # bar 15:50-15:55: flat-by 15:55 = its close
SLOT_1600_END = 77


def cents_away(x: float, long: bool = True) -> float:
    """timemachine.cents_away: round a stop to the cent away from the entry."""
    c = round(x * 100, 4)
    return (math.floor(c) if long else math.ceil(c)) / 100.0


def half_up(x: float) -> float:
    """exit.py target rounding (half-up to the cent)."""
    return math.floor(x * 100 + 0.5 + 1e-9) / 100.0


@dataclass
class Rule:
    or_minutes: int = 15
    stop_rule: str = "or_mid"        # or_mid | or_low | pct | atr
    stop_param: float = 0.0          # pct (percent) or K for atr
    target_r: float = 1.0            # math.inf = no target (EOD only)
    long: bool = True
    min_volume_x: float = 0.0        # 0 = off
    mode: str = "live"               # live | history
    until_slot: int = SLOT_1600_END  # history mode only
    cents: bool = True               # cent rounding (stocks); False for FX/indices/gold/BTC
    extra: dict = field(default_factory=dict)

    def label(self) -> str:
        t = "EOD" if math.isinf(self.target_r) else f"{self.target_r:g}R"
        s = self.stop_rule + (f"{self.stop_param:g}" if self.stop_rule in ("pct", "atr") else "")
        v = f" vol>={self.min_volume_x:g}x" if self.min_volume_x else ""
        return f"OR{self.or_minutes} {s} {t} {'long' if self.long else 'short'}{v}"


def session_atr(D: np.ndarray, k: int, n: int = 14) -> float:
    """exit.py atr_of: mean true range of the last 14 SESSION bars up to and including the entry bar;
    the first bar of the day uses high-low (no overnight gap); fewer than 14 -> all of them (>= 3)."""
    lo = max(0, k - n + 1)
    trs = []
    for i in range(lo, k + 1):
        hl = D[i, H] - D[i, L]
        if i == 0:
            trs.append(hl)
        else:
            pc = D[i - 1, C]
            trs.append(max(hl, abs(D[i, H] - pc), abs(D[i, L] - pc)))
    return float(np.mean(trs)) if len(trs) >= 3 else float("nan")


def one_session(D: np.ndarray, r: Rule):
    """The rule on one 78-bar session. Returns None (no trade) or a dict."""
    n = r.or_minutes // 5
    oh, ol = float(D[:n, H].max()), float(D[:n, L].min())
    long = r.long
    if r.mode == "history":
        first, last_entry, exit_slot = n, r.until_slot, r.until_slot
    else:
        first, last_entry, exit_slot = max(n, SLOT_0945_END), SLOT_1530_END, SLOT_1555_END
    vmean = float(D[:n, V].mean()) if r.min_volume_x else 0.0
    kk = None
    for i in range(first, last_entry + 1):
        if (D[i, C] > oh) if long else (D[i, C] < ol):
            if r.min_volume_x and not (D[i, V] >= r.min_volume_x * vmean):
                continue
            kk = i
            break
    if kk is None:
        return None
    e = round(float(D[kk, C]), 2) if r.cents else float(D[kk, C])
    rnd = (lambda x, lg: cents_away(x, lg)) if r.cents else (lambda x, lg: x)
    if r.stop_rule == "or_mid":
        s = rnd((oh + ol) / 2, long)
    elif r.stop_rule == "or_low":
        s = rnd(ol if long else oh, long)
    elif r.stop_rule == "pct":
        f = r.stop_param / 100.0
        s = rnd(e * (1 - f) if long else e * (1 + f), long)
    elif r.stop_rule == "atr":
        a = session_atr(D, kk)
        if not np.isfinite(a):
            return None
        s = rnd(e - r.stop_param * a if long else e + r.stop_param * a, long)
    else:
        raise ValueError(r.stop_rule)
    risk = (e - s) if long else (s - e)
    if risk <= 0:
        return None
    if r.mode == "live" and risk < 0.0005 * e:      # exit.py MIN_RISK_PCT refusal
        return None
    if math.isinf(r.target_r):
        t = math.inf if long else -math.inf
    elif r.cents:
        raw = e + r.target_r * risk if long else e - r.target_r * risk
        t = round(raw, 2) if r.mode == "history" else half_up(raw)
    else:
        t = e + r.target_r * risk if long else e - r.target_r * risk
    oc, xi = None, exit_slot
    for j in range(kk + 1, exit_slot + 1):
        if (D[j, L] <= s) if long else (D[j, H] >= s):
            oc, xi = "stop", j
            break
        if (D[j, H] >= t) if long else (D[j, L] <= t):
            oc, xi = "target", j
            break
    cl = float(D[exit_slot, C])
    if oc == "target":
        R = ((t - e) if long else (e - t)) / risk
    elif oc == "stop":
        R = -1.0
    else:
        R = ((cl - e) if long else (e - cl)) / risk
    return dict(slot=kk, entry=e, stop=s, target=t, risk=risk, outcome=oc or "close", exit_slot=xi,
                R=R, spread=float(D[kk, SP]) if D.shape[1] > SP else 0.0, or_high=oh, or_low=ol)


def run_sessions(S: np.ndarray, dates, r: Rule) -> list[dict]:
    out = []
    for d in range(len(S)):
        t = one_session(S[d], r)
        if t is not None:
            t["date"] = dates[d]
            out.append(t)
    return out


# ------------------------------------------------------------------------- fast path (grid search)
STOP_CODES = {"or_mid": 0, "or_low": 1, "pct": 2, "atr": 3}


def _kernel_impl(S, n_or, stop_code, stop_param, target_r, vol_x, long_, live, until_slot, cents):
    """numba twin of one_session over all sessions. Returns arrays fired, slot, entry, risk, R, exit_slot."""
    nd = S.shape[0]
    fired = np.zeros(nd, np.bool_)
    slot = np.full(nd, -1, np.int64)
    xslot = np.full(nd, -1, np.int64)
    entry = np.full(nd, np.nan)
    risk = np.full(nd, np.nan)
    Rv = np.full(nd, np.nan)
    if live:
        first, last_entry, exit_slot = max(n_or, 2), 71, 76
    else:
        first, last_entry, exit_slot = n_or, until_slot, until_slot
    for d in range(nd):
        oh = -1e300
        ol = 1e300
        vm = 0.0
        for i in range(n_or):
            if S[d, i, 1] > oh:
                oh = S[d, i, 1]
            if S[d, i, 2] < ol:
                ol = S[d, i, 2]
            vm += S[d, i, 4]
        vm /= n_or
        kk = -1
        for i in range(first, last_entry + 1):
            c = S[d, i, 3]
            if (c > oh) if long_ else (c < ol):
                if vol_x > 0 and not (S[d, i, 4] >= vol_x * vm):
                    continue
                kk = i
                break
        if kk < 0:
            continue
        e = S[d, kk, 3]
        if cents:
            e = np.round(e, 2)
        if stop_code == 0:
            s = (oh + ol) / 2
        elif stop_code == 1:
            s = ol if long_ else oh
        elif stop_code == 2:
            s = e * (1 - stop_param / 100) if long_ else e * (1 + stop_param / 100)
        else:
            lo = max(0, kk - 13)
            acc = 0.0
            cnt = 0
            for i in range(lo, kk + 1):
                hl = S[d, i, 1] - S[d, i, 2]
                if i > 0:
                    pc = S[d, i - 1, 3]
                    hl = max(hl, abs(S[d, i, 1] - pc), abs(S[d, i, 2] - pc))
                acc += hl
                cnt += 1
            if cnt < 3:
                continue
            a = acc / cnt
            s = e - stop_param * a if long_ else e + stop_param * a
        if cents:
            c100 = np.round(s * 100, 4)
            s = (np.floor(c100) if long_ else np.ceil(c100)) / 100.0
        rk = (e - s) if long_ else (s - e)
        if rk <= 0:
            continue
        if live and rk < 0.0005 * e:
            continue
        if np.isinf(target_r):
            t = np.inf if long_ else -np.inf
        else:
            t = e + target_r * rk if long_ else e - target_r * rk
            if cents:
                t = np.floor(t * 100 + 0.5 + 1e-9) / 100.0
        oc = 0
        xi = exit_slot
        for j in range(kk + 1, exit_slot + 1):
            if (S[d, j, 2] <= s) if long_ else (S[d, j, 1] >= s):
                oc = -1
                xi = j
                break
            if (S[d, j, 1] >= t) if long_ else (S[d, j, 2] <= t):
                oc = 1
                xi = j
                break
        if oc == 1:
            r = ((t - e) if long_ else (e - t)) / rk
        elif oc == -1:
            r = -1.0
        else:
            cl = S[d, exit_slot, 3]
            r = ((cl - e) if long_ else (e - cl)) / rk
        fired[d] = True
        slot[d] = kk
        xslot[d] = xi
        entry[d] = e
        risk[d] = rk
        Rv[d] = r
    return fired, slot, entry, risk, Rv, xslot


try:
    from numba import njit as _njit
    kernel = _njit(cache=True)(_kernel_impl)
except ImportError:  # pragma: no cover
    kernel = _kernel_impl


def run_fast(S: np.ndarray, r: Rule):
    """Grid-search path. NOTE: live-mode targets use half-up cents like exit.py (history-mode round() differs
    only on exact half-cent ties); tests/test_dts_engine.py checks it equals one_session."""
    return kernel(np.ascontiguousarray(S, dtype=np.float64), r.or_minutes // 5, STOP_CODES[r.stop_rule],
                  float(r.stop_param), float(r.target_r), float(r.min_volume_x), r.long, r.mode == "live",
                  int(r.until_slot), r.cents)


# ------------------------------------------------------------------------- data builders
def to_sessions(t_et, o, h, l, c, v=None, sp=None, open_min: int = 570):
    """Bars with LOCAL-time stamps (bar START) -> (dates, S) of full 78-bar sessions starting at `open_min`
    (default 570 = 09:30 New York; 480 = 08:00 London for the European-open variant)."""
    import pandas as pd  # noqa: PLC0415
    t = pd.DatetimeIndex(t_et)
    mins = t.hour * 60 + t.minute
    keep = (mins >= open_min) & (mins < open_min + 390) & (mins % 5 == 0)
    t = t[keep]
    cols = [np.asarray(x, float)[keep] for x in (o, h, l, c)]
    cols.append(np.asarray(v, float)[keep] if v is not None else np.zeros(keep.sum()))
    cols.append(np.asarray(sp, float)[keep] if sp is not None else np.zeros(keep.sum()))
    slot = ((t.hour * 60 + t.minute) - open_min) // 5
    day = t.normalize()
    df = pd.DataFrame({"day": day, "slot": np.asarray(slot)})
    cnt = df.groupby("day").slot.nunique()
    full = cnt.index[cnt == SESSION_BARS]
    m = df.day.isin(full).to_numpy()
    # de-duplicate (day, slot)
    key = df[m].assign(i=np.flatnonzero(m)).drop_duplicates(["day", "slot"], keep="last")
    days = np.array(sorted(full))
    di = np.searchsorted(days, key.day.to_numpy())
    S = np.full((len(days), SESSION_BARS, 6), np.nan)
    idx = key.i.to_numpy()
    for k in range(6):
        S[di, key.slot.to_numpy(), k] = cols[k][idx]
    return days, S


def load_switch_us(sym: str, point: float):
    """Switch US-share CFD M5 (data/us_m5/<sym>.csv.gz): server time = New York + 7h, BID bars,
    `sp` = spread in points. Returns (days, S) with spread converted to price units."""
    import pandas as pd  # noqa: PLC0415
    d = pd.read_csv(ROOT / "data" / "us_m5" / f"{sym}.csv.gz")
    t = pd.to_datetime(d.t) - pd.Timedelta(hours=7)
    return to_sessions(t, d.o, d.h, d.l, d.c, d.tv, d.sp * point)


def load_oanda_m5(sym: str, tz: str = "America/New_York", open_min: int = 570):
    """OANDA M5 mid bars (data/oanda_hf/5/<sym>.parquet) -> local sessions (default New York 09:30)."""
    import pandas as pd  # noqa: PLC0415
    d = pd.read_parquet(ROOT / "data" / "oanda_hf" / "5" / f"{sym}.parquet")
    if "time" in d.columns:
        d = d.set_index("time")
    idx = (pd.to_datetime(d.index, unit="s", utc=True) if np.issubdtype(d.index.dtype, np.integer)
           else pd.DatetimeIndex(d.index))
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    t = idx.tz_convert(tz).tz_localize(None)
    cols = {c.lower(): c for c in d.columns}
    g = lambda *names: next(d[cols[n]] for n in names if n in cols)  # noqa: E731
    vol = g("volume", "v") if any(n in cols for n in ("volume", "v")) else None
    return to_sessions(t, g("open", "o"), g("high", "h"), g("low", "l"), g("close", "c"), vol, open_min=open_min)


# ------------------------------------------------------------------------- portfolio
def daily_book(trades: list[dict], cost_fn, max_per_day: int = 3, risk_frac: float = 0.01, rank=None):
    """check.py: at most `max_per_day` entries per day, taken in trigger order (ties by `rank`, higher first).
    Each trade risks `risk_frac` of equity ($50 of $5,000 = 1%). Returns (daily returns Series, trade frame)."""
    import pandas as pd  # noqa: PLC0415
    if not trades:
        return pd.Series(dtype=float), pd.DataFrame()
    tf = pd.DataFrame(trades)
    tf["cost_rt"] = [cost_fn(x) for x in trades]
    tf["R_net"] = tf.R - tf.cost_rt / tf.risk
    tf["rank"] = tf["sym"].map(rank).fillna(0) if rank is not None and "sym" in tf else 0
    tf = tf.sort_values(["date", "slot", "rank"], ascending=[True, True, False])
    if max_per_day:
        tf = tf.groupby("date", group_keys=False).head(max_per_day)
    ret = tf.groupby("date").R_net.sum() * risk_frac
    return ret, tf


def stats(ret, label: str = "", periods: int = 252) -> dict:
    import pandas as pd  # noqa: PLC0415
    r = pd.Series(ret).astype(float)
    if len(r) < 5 or r.std() == 0:
        return dict(label=label, n_days=len(r), sharpe=float("nan"))
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    half = len(r) // 2
    sh = lambda x: x.mean() / x.std() * math.sqrt(periods) if x.std() > 0 else float("nan")  # noqa: E731
    return dict(label=label, n_days=len(r), sharpe=sh(r), h1=sh(r.iloc[:half]), h2=sh(r.iloc[half:]),
                cagr=eq.iloc[-1] ** (periods / len(r)) - 1, maxdd=dd)
