#!/usr/bin/env python3
"""Account-level guard for the FundingPips 2-Step 100K challenge (login 21636283), LOCAL bridge 18812 (desktop terminal ~/.mt5, dedicated to this account from 2026-12-25).

The book executor's own guard flattens ONLY the book's magic, so on a shared account it cannot stop the
NAS ORB or ZigZag. This guard watches the ACCOUNT every minute and, for all bot magics at once:

  day_lock  equity <= day anchor x (1 - 3.5%)               close all bot positions, block bots until EVERY
                                                            candidate daily reset has passed
  halt      min(balance, equity) <= initial x (1 - 8%)      close all bot positions, block bots permanently
  complete  equity >= phase start x (1 + target)            close all bot positions, block bots (next phase)

Firm rules (FundingPips 2-Step Standard, 5% option): daily loss 5% of the HIGHER of the day's starting balance
and equity, reset 00:00 "platform time"; max loss 10% static, "equity or balance cannot drop to $90K or below".
The guard sits 1.5pp inside each line.

*** RESET TIME IS AMBIGUOUS, SO THE GUARD IS STRICT FOR ALL CANDIDATES (2026-12-25). *** Sources disagree on
"platform time": 00:00 UTC+3, MT5 server midnight (New York + 7h = 17:00 NY), and the dashboard countdown read
like 00:00 UTC. The guard records max(balance, equity) at the start of the day on EACH of those three clocks and
uses the HIGHEST anchor, so its line is never looser than the firm's whichever clock the firm really uses.

  --check      exit 0 = trade allowed; 1 = blocked by a flag; 2 = inside a high-impact USD news window
               (--news-min, default 10 min either side; FundingPips "does not support trading news on purpose");
               3 = WRONG ACCOUNT logged in; 4 = bridge down / terminal not logged in or not connected.
               Wrappers run this first and skip their bot on any non-zero code; deploy/local/fpc-guard.sh restarts
               the terminal after 3 minutes of code 4. The news window never blocks --enforce (the guard's closes).
  --enforce    evaluate the lines and act (needs --execute to send closes; otherwise prints what it would do).
               Also the 30-day INACTIVITY watch: FundingPips breaches an account with no completed trade for 30
               days, without warning; Telegram alert from 21 days without a closing deal.

Positions with magic 0 (hand trades) are never touched.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NY = ZoneInfo("America/New_York")

# candidate daily-reset clocks -> the calendar day each one is in right now
CLOCKS = {
    "server": lambda now: (now.astimezone(NY).replace(tzinfo=None) + timedelta(hours=7)).strftime("%Y-%m-%d"),
    "utc+3": lambda now: (now + timedelta(hours=3)).strftime("%Y-%m-%d"),
    "utc": lambda now: now.strftime("%Y-%m-%d"),
}
INACTIVITY_ALERT_DAYS = 21
INACTIVITY_LIMIT_DAYS = 30


def load(p: Path) -> dict:
    return json.loads(p.read_text()) if p.exists() else {}


def save(p: Path, st: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    tmp.replace(p)


def alert(subj: str, body: str) -> None:
    """Always Telegram: the bot wrappers export NOTIFY_NO_TELEGRAM=1 for their own chatter, but guard events
    (trips, inactivity, news skips) are what the user asked to see on the phone."""
    import os
    os.environ["NOTIFY_NO_TELEGRAM"] = "0"
    try:
        from scripts.v5_notify import notify
        notify(subj, body, short=f"{subj}\n{body}")
    except Exception as e:  # noqa: BLE001
        print(f"  notify failed: {e}")


NEWS_ALERTS = ROOT / "data/v5_runs/fpc_news_alerts.json"


def news_skip_alert(who: str, v: dict, minutes: int) -> None:
    """One Telegram message per (news event, bot): NAS runs every 5 min and would otherwise repeat it 4 times."""
    key = f"{v['event_time']}|{v['event']}|{who}"
    try:
        seen = json.loads(NEWS_ALERTS.read_text()) if NEWS_ALERTS.exists() else {}
    except Exception:  # noqa: BLE001
        seen = {}
    if key in seen:
        return
    cutoff = time.time() - 3 * 86400
    seen = {k: t for k, t in seen.items() if t > cutoff}
    seen[key] = time.time()
    save(NEWS_ALERTS, seen)
    try:
        ev_ny = datetime.strptime(v["event_time"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc).astimezone(NY)
        when = ev_ny.strftime("%H:%M New York")
    except Exception:  # noqa: BLE001
        when = v["event_time"]
    alert(f"FundingPips 21636283: {who} skipped for news",
          f"{v['event']} at {when} ({v['event_time']}). No new trades or bot exits within {minutes} min either "
          f"side; the bot resumes on its next run after the window. Open positions keep their broker-side SL/TP.")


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


def roll_anchors(st: dict, bal: float, eq: float, now: datetime) -> None:
    """One anchor per candidate reset clock; a clock entering a new day re-anchors at max(balance, equity)."""
    anchors = st.get("anchors")
    if not anchors:                                   # first run / migration from the single-anchor version
        seed = max(float(st.get("day_anchor", 0.0)), bal, eq)
        st["anchors"] = {c: {"day": f(now), "anchor": seed} for c, f in CLOCKS.items()}
        return
    for c, f in CLOCKS.items():
        d = f(now)
        if anchors.get(c, {}).get("day") != d:
            anchors[c] = {"day": d, "anchor": max(bal, eq)}


def lock_expired(st: dict, now: datetime) -> bool:
    """A day lock ends only once EVERY candidate clock has moved past the day it was set on."""
    lk = st.get("lock_days") or {}
    return all(f(now) != lk.get(c) for c, f in CLOCKS.items())


def news_window(minutes: int) -> dict:
    from src.v5.news_filter import NewsFilter
    nf = NewsFilter(dict(enabled=True, currencies=["USD"], impact="High", before_min=minutes, after_min=minutes,
                         major_before_min=minutes, major_after_min=minutes, refresh_minutes=60,
                         cache_file="data/news_cache_fpc.json"), root=ROOT)
    return nf.check()


def server_offset_s(now: datetime) -> float:
    """Broker stamps = New York + 7h, so server epoch - UTC epoch = 7h + NY's UTC offset (2h winter, 3h summer)."""
    return (7 * 3600) + now.astimezone(NY).utcoffset().total_seconds()


def inactivity(mt5, st: dict, now: datetime, send: bool) -> None:
    """Hourly: days since the last CLOSING deal on the account (any magic: the firm counts any completed trade)."""
    if time.time() - float(st.get("inact_checked", 0)) < 3600:
        return
    st["inact_checked"] = time.time()
    st.setdefault("first_seen", now.isoformat(timespec="seconds"))
    deals = mt5.history_deals_get(datetime.now() - timedelta(days=45), datetime.now() + timedelta(days=1)) or []
    closes = [int(d.time) for d in deals if int(d.entry) in (1, 3) and int(d.type) in (0, 1)]
    if closes:
        last_utc = max(closes) - server_offset_s(now)
        st["last_close_utc"] = datetime.fromtimestamp(last_utc, timezone.utc).isoformat(timespec="seconds")
    else:
        last_utc = datetime.fromisoformat(st["first_seen"]).timestamp()
    days = (time.time() - last_utc) / 86400
    st["days_since_close"] = round(days, 2)
    print(f"  inactivity: {days:.1f} days since the last completed trade (firm breach at {INACTIVITY_LIMIT_DAYS})")
    today = now.strftime("%Y-%m-%d")
    if days >= INACTIVITY_ALERT_DAYS and st.get("inact_alert_day") != today and send:
        alert(f"FundingPips 21636283: {days:.0f} days without a completed trade",
              f"FundingPips breaches an account after {INACTIVITY_LIMIT_DAYS} days with no completed trade, without "
              f"warning. {INACTIVITY_LIMIT_DAYS - days:.0f} days left. Check why the bots are not trading "
              f"(guard flag: {st.get('flag')}).")
        st["inact_alert_day"] = today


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
    ap.add_argument("--news-min", type=int, default=10, help="--check: block within N min of high-impact USD news (0 = off)")
    ap.add_argument("--who", default="", help="--check: bot name for the Telegram news-skip alert (empty = no alert)")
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
    now = datetime.now(timezone.utc)
    bal, eq = float(ai.balance), float(ai.equity)
    roll_anchors(st, bal, eq, now)
    if st.get("flag") == "day_lock" and lock_expired(st, now):
        print("  day lock expired on every candidate reset clock")
        st["flag"] = None
    anchor = max(v["anchor"] for v in st["anchors"].values())
    daily_line = anchor * (1 - a.daily)
    halt_line = st["initial"] * (1 - a.halt)
    target_line = st["phase_start"] * (1 + st["target"])
    st.update(last_run=now.isoformat(timespec="seconds"), balance=bal, equity=eq)
    st.pop("day", None); st.pop("day_anchor", None)
    anc = " ".join(f"{c}:{v['anchor']:,.0f}" for c, v in st["anchors"].items())
    print(f"GUARD {ai.login} bal {bal:,.2f} eq {eq:,.2f} | anchors {anc} -> line {daily_line:,.2f} | "
          f"halt {halt_line:,.2f} (min bal/eq) | target {target_line:,.2f} | flag {st.get('flag')}")

    if a.enforce:
        trip = None
        if min(bal, eq) <= halt_line:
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
            if trip == "day_lock":
                st["lock_days"] = {c: f(now) for c, f in CLOCKS.items()}
            print(f"*** GUARD TRIP: {trip} ***")
        if st.get("flag"):
            acts = close_all(mt5, magics, a.execute)
            for x in acts:
                print("  " + x)
            if trip and a.execute:
                alert(f"FundingPips {ai.login}: guard {trip.upper()}",
                      f"equity {eq:,.2f} balance {bal:,.2f} (daily line {daily_line:,.2f}, halt {halt_line:,.2f}, "
                      f"target {target_line:,.2f}). Bots blocked.\n" + "\n".join(acts))
        try:
            inactivity(mt5, st, now, a.execute)
        except Exception as e:  # noqa: BLE001  (never let the watch break the guard)
            print(f"  inactivity check failed: {e!r}")
        if a.execute:
            save(sp, st)
    elif not sp.exists():
        save(sp, st)

    if st.get("flag"):
        print(f"GUARD: blocked ({st['flag']})"); return 1
    if a.check and a.news_min > 0:
        try:
            v = news_window(a.news_min)
        except Exception as e:  # noqa: BLE001  fail-open, loudly
            print(f"GUARD: news check failed ({e!r}) -> allowing"); return 0
        if v.get("stale"):
            print("GUARD: WARNING news calendar stale/unavailable -> allowing (fail-open)")
        if v.get("blocked"):
            print(f"GUARD: news window {v['window']} around {v['event']} at {v['event_time']} -> skip")
            if a.who:
                news_skip_alert(a.who, v, a.news_min)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
