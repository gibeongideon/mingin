"""§3ft NY-15:00 REVERSAL forward test (2026-12-16), generalised for any NY time slot (oil at the 09:00 NYMEX open:
--sig-hm 08:00 --entry-hm 09:00 --exit-hm 09:30). Research programme: docs/REVERSAL15.md.

RULE (the base cell of scripts/candle_clock.py, unchanged; no new parameter was fitted):
  At NY 16:00 (server 23:00, Switch server = NY+7) read the CLOSED NY 15:00 H1 bar.
    bull bar (close > open, body >= 10% of range) -> SELL;  bear bar -> BUY;  doji -> no trade.
  Exit at NY 16:50 (server 23:50), before the 17:00 NY roll, when spreads blow out.
  Safety stop only: 2 x ATR(H1, 20) from entry, server-side. Lots are set so the stop costs --risk % of equity.
  Skip the day if the spread at entry is above --max-spread-bp.
Expectation (§3ft): pre-2024 +1.8bp gross per trade, 2024-26 holdout +0.6..0.8bp, live raw spread ~0.36bp.
This is a measurement of whether the LIVE fill keeps a positive edge, not a validated sleeve.

Every fill is appended to data/v5_runs/reversal15/trades.csv for the forward audit.
Read-only unless --execute. Never calls mt5.shutdown() (shared bridge).
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "v5_runs" / "reversal15"
SERVER_MINUS_NY = 7


def fill_type(m, si):
    fm = int(si.filling_mode)
    return m.ORDER_FILLING_FOK if fm & 1 else m.ORDER_FILLING_IOC if fm & 2 else m.ORDER_FILLING_RETURN


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18823)
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--magic", type=int, default=360642)
    ap.add_argument("--risk", type=float, default=0.5, help="%% of equity lost if the 2-ATR safety stop is hit")
    ap.add_argument("--lots", type=float, default=None,
                    help="FIXED size (backtest-matched, e.g. 0.86 on 100K); overrides --risk, still capped by --max-risk")
    ap.add_argument("--max-risk", type=float, default=4.0,
                    help="with --lots: cut the size so the 2-ATR stop never costs more than this %% of equity")
    ap.add_argument("--max-spread-bp", type=float, default=1.0)
    ap.add_argument("--entry-min", type=int, default=10, help="entry allowed NY 16:00..16:00+N min")
    ap.add_argument("--exit-hm", default="16:50")
    ap.add_argument("--sig-hm", default="15:00", help="signal window start (NY); it ends at --entry-hm")
    ap.add_argument("--entry-hm", default="16:00", help="entry time (NY, host clock)")
    ap.add_argument("--pre-wait-s", type=float, default=90.0,
                    help="a run starting up to this many seconds before the entry prepares, then sleeps to the exact second")
    ap.add_argument("--comment", default="rev15")
    ap.add_argument("--tag", default="switch4")
    ap.add_argument("--max-stale-s", type=float, default=10.0, help="refuse an ENTRY while the newest tick is older than this")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--as-of-ny", help="DRY-RUN ONLY: pretend NY time is 'YYYY-MM-DD HH:MM' (tests the entry logic)")
    a = ap.parse_args()
    if a.as_of_ny and a.execute:
        sys.exit("--as-of-ny is for dry runs only")

    lock = open(f"/tmp/reversal15-{a.tag}.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("previous run still going"); return 0
    OUT.mkdir(parents=True, exist_ok=True)
    sp = OUT / f"state_{a.tag}.json"
    st = json.loads(sp.read_text()) if sp.exists() else {}

    from mt5linux import MetaTrader5  # noqa: PLC0415
    m = MetaTrader5(host="localhost", port=a.port)
    if not m.initialize():
        print("initialize failed", m.last_error()); return 1
    m.symbol_select(a.symbol, True)
    si, tk, ai = m.symbol_info(a.symbol), m.symbol_info_tick(a.symbol), m.account_info()
    # CLOCK + FRESHNESS (2026-12-16). Broker stamps are UTC+2 in winter / UTC+3 in summer (= NY+7) and were
    # measured within 0.5 s of the NTP host on every bridge. But a busy terminal can show STALE quotes:
    # on 2026-12-16 15:16 UTC the newest gold tick was 135-153 s old. Windows therefore use the HOST clock
    # (America/New_York) and an entry is refused while the newest tick is older than --max-stale-s.
    host_utc = datetime.now(timezone.utc).timestamp()
    raw = int(tk.time_msc) / 1000 - host_utc
    stale_s = -(raw - round(raw / 3600) * 3600)          # whole-hour broker offset removed; + = tick is old
    ny = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    lag_s = stale_s
    if a.as_of_ny:
        ny = datetime.strptime(a.as_of_ny, "%Y-%m-%d %H:%M")
    bid, ask = float(tk.bid), float(tk.ask)
    spr_bp = (ask - bid) / bid * 1e4
    today = ny.date().isoformat()
    pos = [p for p in (m.positions_get(symbol=a.symbol) or []) if int(p.magic) == a.magic]
    print(f"{datetime.now(timezone.utc):%FT%TZ} NY {ny:%Y-%m-%d %H:%M:%S} acct {ai.login} eq {ai.equity:,.2f} "
          f"spread {spr_bp:.2f}bp open {len(pos)} last_day {st.get('last_day')} tick-age {stale_s:+.1f}s")

    def deal(kind, lots, sl=0.0, position=None, comment="rev15"):
        req = dict(action=m.TRADE_ACTION_DEAL, symbol=a.symbol, volume=float(lots),
                   type=m.ORDER_TYPE_BUY if kind == "buy" else m.ORDER_TYPE_SELL,
                   price=ask if kind == "buy" else bid, sl=float(sl), tp=0.0, deviation=30,
                   magic=a.magic, comment=comment, type_filling=fill_type(m, si))
        if position:
            req["position"] = int(position)
        if not a.execute:
            print(f"  (dry) {kind} {lots} sl {sl}"); return None
        res = m.order_send(req)
        rc = int(getattr(res, "retcode", 0) or 0)
        print(f"  {kind} {lots} sl {sl} -> retcode {rc} price {getattr(res, 'price', None)}")
        return float(res.price) if rc in (10008, 10009) else None

    def log_trade(row):
        f = OUT / f"trades_{a.tag}.csv"
        new = not f.exists()
        with f.open("a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)

    hm_ = lambda x: tuple(map(int, x.split(":")))  # noqa: E731
    (eh, em), (nh, nm), (sh, sm) = hm_(a.exit_hm), hm_(a.entry_hm), hm_(a.sig_hm)
    exit_time = ny.replace(hour=eh, minute=em, second=0, microsecond=0)
    entry_time = ny.replace(hour=nh, minute=nm, second=0, microsecond=0)

    # ---- EXIT: at/after the exit time, or any leftover position from an earlier day
    if pos:
        for p in pos:
            opened_ny = datetime.utcfromtimestamp(int(p.time)) - timedelta(hours=SERVER_MINUS_NY)
            if ny >= exit_time or opened_ny.date() < ny.date():
                side = "sell" if int(p.type) == 0 else "buy"
                px = deal(side, float(p.volume), position=p.ticket, comment=f"{a.comment}-exit")
                if px is not None:
                    sgn = 1 if int(p.type) == 0 else -1
                    bp = sgn * (px / float(p.price_open) - 1) * 1e4
                    log_trade(dict(day=st.get("last_day"), side="long" if sgn > 0 else "short", lots=p.volume,
                                   entry=p.price_open, exit=px, net_bp=round(bp, 3), spread_entry_bp=st.get("spread_entry_bp"),
                                   spread_exit_bp=round(spr_bp, 3), profit=round(float(p.profit), 2), exit_ny=f"{ny:%F %T}",
                                   entry_utc=st.get("entry_utc"), entry_delay_s=st.get("entry_delay_s"),
                                   entry_slip_bp=st.get("entry_slip_bp")))
                    print(f"  EXIT {bp:+.2f}bp net of spread, profit {p.profit:+.2f}")
            else:
                print(f"  holding until NY {a.exit_hm} (floating {p.profit:+.2f})")
        return 0

    # ---- ENTRY: exactly at the entry time (a run that starts <= --pre-wait-s early prepares, then sleeps)
    to_entry = (entry_time - ny).total_seconds()
    waiting = (0 < to_entry <= a.pre_wait_s) and not a.as_of_ny
    in_window = 0 <= -to_entry < a.entry_min * 60
    if not (waiting or in_window) or ny.weekday() >= 5:
        print("  outside entry window"); return 0
    if st.get("last_day") == today:
        print("  already traded/decided today"); return 0
    h = pd.DataFrame(m.copy_rates_from_pos(a.symbol, m.TIMEFRAME_H1, 0, 60))
    atr = float((h.high - h.low).iloc[-21:-1].mean())
    m1 = pd.DataFrame(m.copy_rates_from_pos(a.symbol, m.TIMEFRAME_M1, 0, 6000))
    m1["ny"] = pd.to_datetime(m1.time, unit="s") - pd.Timedelta(hours=SERVER_MINUS_NY)
    if waiting:
        import time as _t  # noqa: PLC0415
        left = (entry_time - datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)).total_seconds()
        print(f"  prepared; sleeping {left:.1f}s to NY {a.entry_hm}:00")
        if left > 0:
            _t.sleep(left + 0.05)
        tk = m.symbol_info_tick(a.symbol)
        bid, ask = float(tk.bid), float(tk.ask)
        spr_bp = (ask - bid) / bid * 1e4
        raw = int(tk.time_msc) / 1000 - datetime.now(timezone.utc).timestamp()
        stale_s = -(raw - round(raw / 3600) * 3600)
    if stale_s > a.max_stale_s and not a.as_of_ny:
        print(f"  STALE FEED: newest tick is {stale_s:.0f}s old -> no entry this run (retry next minute)"); return 0
    # SIGNAL: the --sig-hm .. --entry-hm move from M1 bars (server-labelled NY+7) up to the price NOW.
    d0 = pd.Timestamp(ny.date())
    w = m1[(m1.ny >= d0 + pd.Timedelta(hours=sh, minutes=sm)) & (m1.ny < d0 + pd.Timedelta(hours=nh, minutes=nm))]
    st["last_day"] = today
    need = int(0.5 * ((nh * 60 + nm) - (sh * 60 + sm)))
    if len(w) < need:
        print(f"  only {len(w)} M1 bars in the {a.sig_hm}-{a.entry_hm} window (need {need}) -> skip")
        if a.execute:
            sp.write_text(json.dumps(st))
        return 0
    o15 = float(w.open.iloc[0])
    c15 = float(w.close.iloc[-1]) if a.as_of_ny else bid
    h15, l15 = max(float(w.high.max()), c15), min(float(w.low.min()), c15)
    b = pd.Series(dict(open=o15, high=h15, low=l15, close=c15))
    rng = float(b.high - b.low)
    body = abs(float(b.close - b.open)) / rng if rng > 0 else 0
    decision = "doji" if body < 0.10 else ("sell" if b.close > b.open else "buy")
    print(f"  {a.sig_hm}-{a.entry_hm} window ({len(w)} M1 bars, last {w.ny.iloc[-1]:%H:%M} server-NY) O {b.open} H {b.high} "
          f"L {b.low} C {b.close} body {body:.2f} ATR {atr:.4g} -> {decision}")
    if decision == "doji" or spr_bp > a.max_spread_bp:
        print(f"  no trade ({'doji' if decision == 'doji' else f'spread {spr_bp:.2f}bp > {a.max_spread_bp}'})")
        if a.execute:
            sp.write_text(json.dumps(st))
        return 0
    stop_dist = 2 * atr
    cs = float(si.trade_contract_size)
    lots = ai.equity * a.risk / 100 / (stop_dist * cs)
    if a.lots is not None:                                   # fixed backtest size, capped so a stop-out stays < max-risk
        cap = ai.equity * a.max_risk / 100 / (stop_dist * cs)
        lots = min(a.lots, cap)
        print(f"  fixed size {a.lots} lot (stop-out ${a.lots * stop_dist * cs:,.0f} = "
              f"{100 * a.lots * stop_dist * cs / ai.equity:.2f}% of equity; cap {a.max_risk}% -> {cap:.2f} lot)")
    step = float(si.volume_step)
    lots = max(float(si.volume_min), min(float(si.volume_max), np.floor(lots / step) * step))
    lots = round(lots, 2)
    quote = ask if decision == "buy" else bid
    sl = (ask - stop_dist) if decision == "buy" else (bid + stop_dist)
    sl = round(sl, int(si.digits))
    px = deal(decision, lots, sl=sl, comment=a.comment)
    now_utc = datetime.now(timezone.utc)
    st["spread_entry_bp"] = round(spr_bp, 3)
    st["entry_utc"] = f"{now_utc:%F %T.%f}"[:-3]
    st["entry_delay_s"] = round((datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None) - entry_time).total_seconds(), 2)
    if px is not None:
        st["entry_slip_bp"] = round((px / quote - 1) * 1e4 * (1 if decision == "buy" else -1), 3)
    st["bar15"] = dict(o=float(b.open), h=float(b.high), l=float(b.low), c=float(b.close))
    if a.execute:
        sp.write_text(json.dumps(st, indent=1))
    print(f"  ENTRY {decision} {lots} @ {px} sl {sl} | {st['entry_delay_s']:+.2f}s after NY {a.entry_hm}:00")
    return 0

if __name__ == "__main__":
    sys.exit(main())
