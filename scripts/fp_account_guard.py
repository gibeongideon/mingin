#!/usr/bin/env python3
"""Account-level guard for the FundingPips 2-Step 100K challenge (login 21636283), LOCAL bridge 18812 (desktop terminal ~/.mt5, dedicated to this account from 2026-12-25).

The book executor's own guard flattens ONLY the book's magic, so on a shared account it cannot stop the
NAS ORB or ZigZag. This guard watches ACCOUNT equity every minute and, for all bot magics at once:

  day_lock  equity <= day anchor x (1 - 3.5%)      close all bot positions, block bots until the next server day
  halt      equity <= initial x (1 - 8%)           close all bot positions, block bots permanently
  complete  equity >= phase start x (1 + target)   close all bot positions, block bots (await the next phase)

Firm lines: 5% daily (from the higher of the day's opening balance and equity), 10% static max loss, 8%/5%
targets. The guard sits 1.5pp inside each loss line. The day anchor is max(balance, equity) at the first pass
after server midnight (server = New York + 7h), the same rule the firm uses.

  --check      exit 0 = trade allowed; 1 = blocked by a flag; 3 = WRONG ACCOUNT logged in; 4 = bridge down /
               terminal not logged in or not connected. Wrappers run this first and skip their bot on any
               non-zero code; deploy/local/fpc-guard.sh restarts the terminal after 3 minutes of code 4.
  --enforce    evaluate the lines and act (needs --execute to send closes; otherwise prints what it would do).

Positions with magic 0 (hand trades) are never touched.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NY = ZoneInfo("America/New_York")


def server_day(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return (now.astimezone(NY).replace(tzinfo=None) + timedelta(hours=7)).strftime("%Y-%m-%d")


def load(p: Path) -> dict:
    return json.loads(p.read_text()) if p.exists() else {}


def save(p: Path, st: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(p)


def alert(subj: str, body: str) -> None:
    try:
        from scripts.v5_notify import notify
        notify(subj, body, short=f"{subj}\n{body}")
    except Exception as e:  # noqa: BLE001
        print(f"  notify failed: {e}")


def fill_for(info) -> int:
    fm = int(getattr(info, "filling_mode", 0) or 0)
    return 1 if fm & 2 else (0 if fm & 1 else 2)          # IOC, else FOK, else RETURN


def close_all(mt5, magics: set[int], send: bool) -> list[str]:
    out = []
    for p in mt5.positions_get() or []:
        if int(p.magic) not in magics:
            continue
        tk = mt5.symbol_info_tick(p.symbol)
        info = mt5.symbol_info(p.symbol)
        buy = p.type == 0
        req = dict(action=1, symbol=p.symbol, volume=float(p.volume), type=1 if buy else 0,
                   position=int(p.ticket), price=float(tk.bid if buy else tk.ask), deviation=50,
                   magic=int(p.magic), comment="fpc-guard", type_time=0, type_filling=fill_for(info))
        if send:
            r = mt5.order_send(req)
            out.append(f"close {p.symbol} {p.volume} #{p.ticket} magic {p.magic}: "
                       f"{getattr(r, 'retcode', None)} {getattr(r, 'comment', '')}")
        else:
            out.append(f"WOULD close {p.symbol} {p.volume} #{p.ticket} magic {p.magic}")
    for o in mt5.orders_get() or []:
        if int(o.magic) in magics:
            if send:
                r = mt5.order_send(dict(action=8, order=int(o.ticket)))
                out.append(f"cancel order #{o.ticket}: {getattr(r, 'retcode', None)}")
            else:
                out.append(f"WOULD cancel order #{o.ticket}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18812)
    ap.add_argument("--login", type=int, default=21636283)
    ap.add_argument("--state", default=str(ROOT / "data/v5_runs/fpc_guard_state.json"))
    ap.add_argument("--magics", default="360660,360661,360662")
    ap.add_argument("--initial", type=float, default=100_000.0)
    ap.add_argument("--daily", type=float, default=0.035)
    ap.add_argument("--halt", type=float, default=0.08)
    ap.add_argument("--target", type=float, default=0.08, help="phase target (Phase 1 8%%, Phase 2 5%%)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--enforce", action="store_true")
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args()

    from mt5linux import MetaTrader5
    try:
        mt5 = MetaTrader5(host="127.0.0.1", port=a.port)
        ok = mt5.initialize()
    except Exception as e:  # noqa: BLE001  (rpyc bridge not listening raises, it does not return False)
        print(f"GUARD: bridge {a.port} unreachable: {e!r} -> no trading"); return 4
    if not ok:
        print(f"GUARD: bridge {a.port} init failed {mt5.last_error()} -> no trading"); return 4
    ai = mt5.account_info()
    ti = mt5.terminal_info()
    if ai is None:
        print("GUARD: terminal not logged in -> no trading"); return 4
    if int(ai.login) != a.login:
        print(f"GUARD: WRONG ACCOUNT on {a.port}: {ai.login} != {a.login} -> no trading"); return 3
    if ti is None or not ti.connected:
        print("GUARD: terminal not connected -> no trading"); return 4

    sp = Path(a.state)
    st = load(sp)
    if st.get("login") not in (None, a.login):
        print(f"GUARD: state file belongs to {st.get('login')} -> refusing"); return 3
    st.setdefault("login", a.login)
    st.setdefault("initial", a.initial)
    st.setdefault("phase_start", a.initial)
    st.setdefault("target", a.target)
    bal, eq = float(ai.balance), float(ai.equity)
    today = server_day()
    if st.get("day") != today:
        st.update(day=today, day_anchor=max(bal, eq))
        if st.get("flag") == "day_lock":
            st["flag"] = None
    daily_line = st["day_anchor"] * (1 - a.daily)
    halt_line = st["initial"] * (1 - a.halt)
    target_line = st["phase_start"] * (1 + st["target"])
    st.update(last_run=datetime.now(timezone.utc).isoformat(timespec="seconds"), balance=bal, equity=eq)
    print(f"GUARD {ai.login} bal {bal:,.2f} eq {eq:,.2f} | day {today} anchor {st['day_anchor']:,.2f} "
          f"line {daily_line:,.2f} | halt {halt_line:,.2f} | target {target_line:,.2f} | flag {st.get('flag')}")

    if a.enforce:
        trip = None
        if eq <= halt_line:
            trip = "halt"
        elif st.get("flag") in ("halt", "complete"):
            trip = None
        elif eq >= target_line:
            trip = "complete"
        elif eq <= daily_line:
            trip = "day_lock"
        magics = {int(x) for x in a.magics.split(",")}
        if trip and st.get("flag") != trip:
            st["flag"] = trip
            st["flag_at"] = st["last_run"]
            print(f"*** GUARD TRIP: {trip} ***")
        if st.get("flag"):
            acts = close_all(mt5, magics, a.execute)
            for x in acts:
                print("  " + x)
            if trip and a.execute:
                alert(f"FundingPips {ai.login}: guard {trip.upper()}",
                      f"equity {eq:,.2f} (daily line {daily_line:,.2f}, halt {halt_line:,.2f}, "
                      f"target {target_line:,.2f}). Bots blocked.\n" + "\n".join(acts))
        if a.execute:
            save(sp, st)
    elif not sp.exists():
        save(sp, st)

    if st.get("flag"):
        print(f"GUARD: blocked ({st['flag']})"); return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
