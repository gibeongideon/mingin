"""§3fs competition PYRAMID bot (experimental, branch competition-gamble, 2026-12-15).

NOT a validated edge: §3fs found it is leverage on gold's drift (random entries match). It
exists for a contest-style account: most months lose a little, ~1 in 7 makes >= +50%.

Rule (identical to the 'PYR r5% same step1.5 N4' cell of scripts/v5_competition_gamble.py):
  ENTRY   the ZigZag bot on the same account fires (its state file: fires=True, circuit breaker
          included) on a NEW H1 bar, and no pyramid is open -> BUY lots so that 3 x ATR(H1) = RISK
          of equity. SL = entry - 3 ATR, no TP.
  ADD     each time bid >= last fill + 1.5 ATR (ATR frozen at entry), BUY the SAME lots, up to 4
          adds (5 legs).
  TRAIL   every leg's SL = max(current SL, peak - 3 x ATR(H1 now)); peak = highest bid seen.
  TIME    close everything 240 h after the first fill.
Margin guard: never let total notional exceed 20 x equity.

Read-only unless --execute. Never calls mt5.shutdown() (shared bridge).
"""
from __future__ import annotations

import argparse
import fcntl
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_zigzag_signal import atr  # noqa: E402

TRAIL, STEP, MAX_ADDS, HOLD_H, MAX_LEV = 3.0, 1.5, 4, 240, 20.0


def fill_type(m, si):
    fm = int(si.filling_mode)
    return m.ORDER_FILLING_FOK if fm & 1 else m.ORDER_FILLING_IOC if fm & 2 else m.ORDER_FILLING_RETURN


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18815)
    ap.add_argument("--symbol", default="XAUUSDs")
    ap.add_argument("--magic", type=int, default=360639)
    ap.add_argument("--risk", type=float, default=0.05)
    ap.add_argument("--zz-state", default="data/v5_runs/zigzag_trail_switch_state.json")
    ap.add_argument("--state", default="data/v5_runs/pyramid_switch_state.json")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--signal-from-other-account", action="store_true",
                    help="follow a ZigZag state file written on ANOTHER account (same gold signal, H1 bars)")
    ap.add_argument("--lock", default="/tmp/pyramid-switch.lock")
    ap.add_argument("--enter-now", action="store_true", help="no signal: open a new pyramid whenever flat")
    ap.add_argument("--target-pct", type=float, default=0.0, help="flatten + halt at this %% over initial balance")
    ap.add_argument("--daily-stop-pct", type=float, default=0.0, help="flatten + halt for the day at this %% loss vs day-start equity")
    ap.add_argument("--initial-balance", type=float, default=0.0)
    a = ap.parse_args()

    lock = open(a.lock, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("previous run still going"); return 0

    sp = ROOT / a.state
    st = json.loads(sp.read_text()) if sp.exists() else {}
    zz = ({"fires": True, "last_bar": None, "computed_utc": datetime.now(timezone.utc).isoformat(), "prob": float("nan")}
          if a.enter_now else json.loads((ROOT / a.zz_state).read_text()))
    now = datetime.now(timezone.utc)

    from mt5linux import MetaTrader5  # noqa: PLC0415
    m = MetaTrader5(host="localhost", port=a.port)
    if not m.initialize():
        print("initialize failed", m.last_error()); return 1
    m.symbol_select(a.symbol, True)
    ai, si, tk = m.account_info(), m.symbol_info(a.symbol), m.symbol_info_tick(a.symbol)
    if ai is None or si is None or tk is None or float(tk.bid) <= 0:
        print("no account/symbol/tick (market closed?)"); return 0
    if not a.signal_from_other_account and int(ai.login) != int(zz.get("login", ai.login)):
        print(f"ZigZag state is for {zz.get('login')}, bridge is {ai.login} -> refuse"); return 1
    r = m.copy_rates_from_pos(a.symbol, m.TIMEFRAME_H1, 0, 300)
    g = pd.DataFrame(r)
    lag_h = (float(tk.time) - float(g.time.iloc[-1])) / 3600 if len(g) else 1e9
    if lag_h > 3:
        print(f"STALE H1 history: last bar {lag_h:.1f} h behind the tick -> skip"); return 0
    A_now = float(atr(g.rename(columns=str)).iloc[-2])          # last CLOSED H1 bar
    bid, ask, dg = float(tk.bid), float(tk.ask), int(si.digits)
    contract = float(si.trade_contract_size)
    pos = [p for p in (m.positions_get(symbol=a.symbol) or []) if int(p.magic) == a.magic]
    print(f"{now:%F %T}Z {a.symbol} bid {bid} ATR(H1) {A_now:.2f} | ZZ P {zz.get('prob', float('nan')):.2f} "
          f"fires {zz.get('fires')} bar {zz.get('last_bar')} | open legs {len(pos)}")

    # ---- prop guards (target lock, daily stop). Server day = NY+7; day anchor kept in state.
    eq_now = float(ai.equity)
    day = (now - pd.Timedelta(hours=5) + pd.Timedelta(hours=7)).strftime("%F")
    if st.get("day") != day:
        st["day"], st["day_start_eq"], st["day_halt"] = day, eq_now, False
    halt_reason = None
    if st.get("target_hit"):
        halt_reason = "TARGET already hit: halted"
    elif a.target_pct and a.initial_balance and eq_now >= a.initial_balance * (1 + a.target_pct / 100):
        st["target_hit"] = True; halt_reason = f"TARGET +{a.target_pct}% reached (equity {eq_now:,.2f})"
    elif st.get("day_halt"):
        halt_reason = "daily stop already hit today"
    elif a.daily_stop_pct and eq_now <= float(st["day_start_eq"]) * (1 - a.daily_stop_pct / 100):
        st["day_halt"] = True; halt_reason = f"DAILY STOP -{a.daily_stop_pct}% (equity {eq_now:,.2f} vs {st['day_start_eq']:,.2f})"
    print(f"  equity {eq_now:,.2f} day-start {float(st['day_start_eq']):,.2f}" + (f" | {halt_reason}" if halt_reason else ""))

    def deal(kind, lots, sl=0.0, position=None, comment="pyr"):
        req = dict(action=m.TRADE_ACTION_DEAL, symbol=a.symbol, volume=float(lots),
                   type=m.ORDER_TYPE_BUY if kind == "buy" else m.ORDER_TYPE_SELL,
                   price=ask if kind == "buy" else bid, sl=float(sl), tp=0.0, deviation=50,
                   magic=a.magic, comment=comment, type_filling=fill_type(m, si))
        if position:
            req["position"] = int(position)
        if not a.execute:
            print(f"  (dry) {kind} {lots} {comment} sl {sl}"); return True
        res = m.order_send(req)
        rc = int(getattr(res, "retcode", 0) or 0)
        print(f"  {kind} {lots} {comment} sl {sl} -> retcode {rc} price {getattr(res, 'price', None)}")
        return rc in (10008, 10009)

    def save():
        if a.execute:
            sp.write_text(json.dumps(st, indent=1, default=str))

    if halt_reason:
        for p in pos:
            deal("sell", float(p.volume), position=p.ticket, comment="pyr-guard")
        st["open"] = False
        save(); return 0

    if not pos:
        if st.get("open"):
            print(f"  pyramid closed (stop/trail) after {st.get('adds', 0)} adds")
            st["open"] = False
        bar = str(zz.get("last_bar"))
        fresh = (now - datetime.fromisoformat(zz["computed_utc"])).total_seconds() < 3 * 3600
        if zz.get("fires") and fresh and (a.enter_now or bar != st.get("last_fired_bar")):
            st["last_fired_bar"] = bar
            risk = TRAIL * A_now
            lots = a.risk * float(ai.equity) / (risk * contract)
            step = float(si.volume_step or 0.01)
            lots = round(int(lots / step) * step, 2)
            if lots >= float(si.volume_min):
                sl = round(ask - risk, dg)
                if deal("buy", lots, sl, comment="pyr-entry"):
                    st.update(open=True, lots=lots, A=A_now, last_fill=ask, peak=bid, adds=0,
                              opened_utc=now.isoformat())
            else:
                print(f"  size {lots} below minimum -> skip")
        save()
        return 0

    # ---- manage the open pyramid
    st.setdefault("A", A_now); st.setdefault("lots", float(pos[0].volume))
    st.setdefault("last_fill", max(float(p.price_open) for p in pos)); st.setdefault("adds", len(pos) - 1)
    st.setdefault("opened_utc", datetime.fromtimestamp(min(int(p.time) for p in pos) - 7 * 3600, timezone.utc).isoformat())
    st["open"] = True
    st["peak"] = max(float(st.get("peak", bid)), bid)
    age_h = (now - datetime.fromisoformat(st["opened_utc"])).total_seconds() / 3600
    if age_h >= HOLD_H:
        print(f"  time exit after {age_h:.0f} h")
        for p in pos:
            deal("sell", float(p.volume), position=p.ticket, comment="pyr-time")
        st["open"] = False; save(); return 0
    # add
    notional = sum(float(p.volume) for p in pos) * contract * bid
    if (st["adds"] < MAX_ADDS and bid >= float(st["last_fill"]) + STEP * float(st["A"])
            and notional + st["lots"] * contract * ask <= MAX_LEV * float(ai.equity)):
        sl_now = max(float(p.sl) for p in pos)
        if deal("buy", st["lots"], sl_now, comment=f"pyr-add{st['adds'] + 1}"):
            st["adds"] += 1; st["last_fill"] = ask
            pos = [p for p in (m.positions_get(symbol=a.symbol) or []) if int(p.magic) == a.magic]
    # trail all legs to one stop
    new_sl = round(st["peak"] - TRAIL * A_now, dg)
    min_gap = float(si.trade_stops_level or 0) * float(si.point)
    for p in pos:
        if new_sl > float(p.sl) + float(si.point) and new_sl < bid - min_gap:
            req = dict(action=m.TRADE_ACTION_SLTP, symbol=a.symbol, position=int(p.ticket), sl=float(new_sl),
                       tp=0.0, magic=a.magic)
            if a.execute:
                res = m.order_send(req)
                print(f"  trail #{p.ticket} SL {p.sl} -> {new_sl} (retcode {getattr(res, 'retcode', None)})")
            else:
                print(f"  (dry) trail #{p.ticket} SL {p.sl} -> {new_sl}")
    print(f"  legs {len(pos)} adds {st['adds']} peak {st['peak']:.2f} next add at "
          f"{float(st['last_fill']) + STEP * float(st['A']):.2f} age {age_h:.1f} h")
    save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
