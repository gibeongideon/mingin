#!/usr/bin/env python3
"""Telegram trade events for the three Switch order-placers — the ONLY bot messages on the phone.

User request 2026-11-06: "Telegram should send only tradable, traded and closed", plus a weekly
P/L per bot. One read-only watcher replaces each bot's own chatter (their wrappers now export
NOTIFY_NO_TELEGRAM=1, so lock/trail/digest messages go to email only).

EVENTS (diff of the account between runs, magic-filtered):
  TRADABLE  a new pending order (e.g. trail-runner's buy-stop at the prior-day high)
  TRADED    a new position, or a position whose volume changed (book rebalances)
  CLOSED    a position that disappeared — exit price and realised P&L from the deal history
WEEKLY (--weekly, Saturday timer): realised P&L, trades, wins per bot over the last 7 days of
  server time, plus each bot's open floating P&L and the account equity.

Read-only: never sends an order, never calls shutdown() (bridge 18815 is shared), yields to any
peer holding its bridge lock. First run records the current state silently (no flood).

    python scripts/v5_trade_events_notify.py --port 18815
    python scripts/v5_trade_events_notify.py --port 18815 --weekly
"""
from __future__ import annotations

import argparse
import fcntl
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
STATE = ROOT / "data" / "v5_runs" / "trade_events_state.json"
BOTS = {360595: "Book (XAU+BTC champion)", 360601: "ZigZag (no lock)", 360600: "Trail-runner",
        360613: "ZigZag-C (limit + lock)", 360614: "PDH day-trade (prior-day-high stop, flat 16:40 NY)",
        360615: "PDH day-trade FTMO (prior-day-high stop, flat 16:40 NY)",
        360626: "Scalp (ML direction detector, long, TP 2A / SL 4A)",
        360638: "Scalp BASKET (XAUEUR BRENT EURUSD USDCAD EURJPY GBPJPY, M5)",
        360639: "PYRAMID contest (experimental, 5% risk + adds)"}
ORDER_TYPES = {2: "BUY LIMIT", 3: "SELL LIMIT", 4: "BUY STOP", 5: "SELL STOP",
               6: "BUY STOP LIMIT", 7: "SELL STOP LIMIT"}
PEERS_BY_PORT = {
    18815: ("/tmp/xau-btc-switch.lock", "/tmp/zigzag-trail-switch.lock", "/tmp/zigzag-trail-switch-c.lock",
            "/tmp/zigzag-trail-watch.lock", "/tmp/trail-runner.lock", "/tmp/xau-advisor.lock",
            "/tmp/pdh-switch.lock"),
    18814: ("/tmp/zigzag-trail-ftmo-b.lock", "/tmp/zigzag-trail-ftmo-v.lock",
            "/tmp/zigzag-trail-watch.lock"),
    18817: ("/tmp/xau-darwinex.lock", "/tmp/zigzag-trail-darwinex.lock",
            "/tmp/zigzag-trail-watch.lock", "/tmp/trail-runner-darwinex.lock"),
}
LABEL = "Switch"
BRIDGE_PEERS = PEERS_BY_PORT[18815]
# ZigZag probability alerts (user 2026-11-09): WATCH at P >= 0.55, SIGNAL at the config threshold
# (0.60, where the bot itself places the order). Read from the bot's own state file, once per H1 bar.
ZZ_STATE_BY_PORT = {18815: "zigzag_trail_switch_state.json", 18817: "zigzag_trail_darwinex_state.json",
                    18814: "zigzag_trail_ftmo_b_state.json", 18821: "zigzag_switch2_b_state.json",
                    18823: "zigzag_switch4_b_state.json"}
ZZ_WATCH = 0.55
# PER-ARM STATE (§3eu A/B). The ZigZag signal is shared, but arm V applies a downside-vol SIZE
# DIAL on top of it, and that decision is only visible in the arm's own state file. Without this
# the phone shows two near-identical TRADED messages whose only difference is a lot size the
# reader has to divide by hand to interpret.
ARM_STATE = {360613: "zigzag_trail_ftmo_v_state.json", 360628: "zigzag_switch2_v_state.json"}


def arm_note(magic: int) -> str:
    """One line describing what this arm's own gate did on its last pass. Never raises — a
    notifier that dies on a missing state file takes the whole trade feed down with it."""
    fn = ARM_STATE.get(magic)
    if not fn:
        return ""
    try:
        d = json.loads((ROOT / "data" / "v5_runs" / fn).read_text())
        t = d.get("vol_taper")
        if t is None:
            return ""
        return ("\nsize dial: HALF (x%.2f) — downside vol above its median" % float(t)
                if float(t) < 1.0 else
                "\nsize dial: FULL — downside vol below its median")
    except Exception:                                              # noqa: BLE001
        return ""


def zz_alert(zz: dict | None, last_bar_alerted: str | None) -> tuple[str, str] | None:
    """Pure: (head, body) when the ZigZag state shows a NEW bar with P >= ZZ_WATCH, else None."""
    if not zz or zz.get("prob") is None or zz.get("last_bar") == last_bar_alerted:
        return None
    if zz.get("executed") is False:
        # A DRY run (no --live --execute) also writes this file. 2026-11-09 one did, and the phone
        # got "order placed" for an order that was never sent. Only LIVE passes may alert.
        return None
    p, thr = float(zz["prob"]), float(zz.get("threshold", 0.6))
    if p < ZZ_WATCH:
        return None
    pr = zz.get("prospective") or {}
    px = f"{pr.get('symbol', '')} {pr.get('price', 0):,.2f}"
    if p >= thr:
        sent = [s for s in (zz.get("sent") or []) if "BUY" in str(s) and "10009" in str(s)]   # 10009 = done
        what = (f"skipped: gold trend down (champion {zz.get('trend_fc', 0):.2f} < gate)" if zz.get("trend_gate_blocked") else
                # §3dz circuit breaker: without this branch a blocked fire read "order NOT confirmed".
                (f"skipped: circuit breaker — gold already down {abs(zz.get('cb_move') or 0):,.0f} today "
                 f"(limit {float(zz.get('cb_k') or 0) * float(zz.get('cb_atr') or 0):,.0f}), no buys until tomorrow")
                if zz.get("cb_blocked") else
                "order placed" if sent else
                "no new order: already in a ZigZag trade" if zz.get("open_positions") else
                "order NOT confirmed — check the bot log")
        return f"🎯 ZigZag SIGNAL · P {p:.2f}", f"{px} · threshold {thr:.2f} · {what}\nbar {zz['last_bar']}"
    return (f"👀 ZigZag WATCH · P {p:.2f}",
            f"{px} · buys at {thr:.2f}; close to a signal\nbar {zz['last_bar']}")


def wait_for_peers(max_wait: float = 45.0) -> str | None:
    """Yield to a peer on the bridge, but WAIT for it instead of skipping the run: with the
    every-minute trail watcher on the same bridge, skip-on-busy skipped 2,031 runs in a row
    (2026-11-06..09) and the Switch watcher sent nothing."""
    import time  # noqa: PLC0415
    t0 = time.time()
    while True:
        busy = peers_busy()
        if busy is None or time.time() - t0 > max_wait:
            return busy
        time.sleep(1.5)


def peers_busy() -> str | None:
    """Test-and-release only: holding a peer's lock would make that peer skip its own run."""
    for path in BRIDGE_PEERS:
        try:
            with open(path, "a") as fh:
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(fh, fcntl.LOCK_UN)
                except BlockingIOError:
                    return path
        except OSError:
            continue
    return None


def money(x: float) -> str:
    return f"{'+' if x >= 0 else '-'}${abs(x):,.2f}"


# ---- Telegram cards (user 2026-12-18: "make other alerts look like" the statement card; a win
# closes with a green tick, a loss in red, with a clear message). Email keeps the plain body.
from html import escape as _E  # noqa: E402

RULE = "━━━━━━━━━━━━━━━"


def eat_now() -> str:
    """Wall-clock time in East Africa Time (UTC+3, no DST) when the watcher saw the event.
    The watcher runs every 2 minutes, so this is within ~2 min of the fill on every broker,
    whatever that broker's server clock is (user 2026-12-18: "include the time in EAT")."""
    return f"{datetime.now(timezone.utc) + timedelta(hours=3):%a %d %b %Y · %H:%M} EAT"


def pnl_icon(v: float) -> str:
    return "✅" if v > 0.005 else "❌" if v < -0.005 else "⚪"


def dot(v: float) -> str:
    return "🟢" if v > 0.005 else "🔴" if v < -0.005 else "⚪"


def card(icon: str, title: str, bot: str, rows: list[str], foot: str) -> str:
    return "\n".join([f"{icon} <b>{title}</b>", RULE, f"🤖 <b>{_E(bot)}</b>", *rows, "",
                      f"🕒 <b>{eat_now()}</b>", f"<i>{_E(foot)}</i>"])


def plain_html(head: str, body: str) -> str:
    return f"<b>{_E(head)}</b>\n{RULE}\n{_E(body)}\n\n🕒 <b>{eat_now()}</b>"


def held(sec: float | None) -> str:
    if sec is None or sec < 0:
        return "?"
    mins = int(sec // 60)
    d, h, mi = mins // 1440, mins % 1440 // 60, mins % 60
    return f"{d}d {h}h" if d else f"{h}h {mi}m" if h else f"{mi}m"


def balance_of(m) -> float:
    try:
        return float(m.account_info().balance)
    except Exception:                                                # noqa: BLE001
        return 0.0


def risk_rows(m, x: dict) -> list[str]:
    """Stop-loss line plus the $ (and % of balance) at risk to it, from tick value/size."""
    if not x.get("sl"):
        return ["Stop loss: <b>none</b>"]
    rows = [f"Stop loss: <b>{x['sl']:,.2f}</b>"]
    try:
        si = m.symbol_info(x["symbol"])
        r = abs(x["price"] - x["sl"]) / float(si.trade_tick_size) * float(si.trade_tick_value) * x["volume"]
        b = balance_of(m)
        locked = (x["type"] % 2 == 0 and x["sl"] >= x["price"]) or (x["type"] % 2 == 1 and x["sl"] <= x["price"])
        rows.append(f"{'Locked profit' if locked else 'Risk to stop'}: <b>${r:,.2f}</b>"
                    + (f" ({r / b:.2%} of balance)" if b > 0 else ""))
    except Exception:                                                # noqa: BLE001
        pass
    return rows


def close_info(m, ticket: str) -> dict:
    deals = m.history_deals_get(position=int(ticket)) or []
    if not deals:
        return {}
    outs = [d for d in deals if int(d.entry) in (1, 2, 3)]          # OUT, INOUT, OUT_BY
    ins = [d for d in deals if int(d.entry) == 0]
    return dict(pnl=sum(float(d.profit) + float(d.swap) + float(d.commission) for d in deals),
                swap=sum(float(d.swap) for d in deals),
                exit_px=float(outs[-1].price) if outs else None,
                secs=(int(outs[-1].time) - int(ins[0].time)) if outs and ins else None,
                reason=int(outs[-1].reason) if outs else None)


EVENT_TAG = {"TRADABLE": "SignalForAction", "TRADED": "SignalForAction", "RESIZED": "SignalForAction",
             "CLOSED": "Results"}
REASONS = {0: "closed by hand (desktop)", 1: "closed by hand (mobile)", 2: "closed by hand (web)",
           3: "closed by the bot", 4: "stop loss hit", 5: "take profit hit", 6: "stop out (margin)"}


def snapshot(m) -> tuple[dict, dict]:
    orders = {str(o.ticket): dict(magic=int(o.magic), symbol=o.symbol, type=int(o.type),
                                  volume=float(o.volume_initial), price=float(o.price_open),
                                  sl=float(o.sl), tp=float(o.tp))
              for o in (m.orders_get() or []) if int(o.magic) in BOTS}
    positions = {str(p.ticket): dict(magic=int(p.magic), symbol=p.symbol, type=int(p.type),
                                     volume=float(p.volume), price=float(p.price_open),
                                     sl=float(p.sl), profit=float(p.profit))
                 for p in (m.positions_get() or []) if int(p.magic) in BOTS}
    return orders, positions


def diff(prev: dict, orders: dict, positions: dict) -> list[tuple[str, str, dict]]:
    """Pure: (kind, ticket, info) for every event between two snapshots."""
    ev = []
    for t, o in orders.items():
        if t not in prev.get("orders", {}):
            ev.append(("TRADABLE", t, o))
    for t, p in positions.items():
        old = prev.get("positions", {}).get(t)
        if old is None:
            ev.append(("TRADED", t, p))
        elif abs(old["volume"] - p["volume"]) > 1e-9:
            ev.append(("RESIZED", t, dict(p, old_volume=old["volume"])))
    for t, p in prev.get("positions", {}).items():
        if t not in positions:
            ev.append(("CLOSED", t, p))
    return ev


MILESTONES = (50.0, 200.0, 300.0)   # user 2026-11-06: ZigZag floating +$50/+200/+300, so SL can be moved by hand
# --milestones overrides per account (FTMO 2026-11-12: +50, +100, then every +100; report only, no lock).
# --no-sl-hint swaps the "you may raise the SL" line for a plain "report only" note.
SL_HINT = True


def milestones(prev: dict, positions: dict) -> list[tuple[str, str, dict]]:
    """Pure: one PROFIT event per ZigZag position per run, for the highest newly-crossed level.
    Levels already hit are carried in positions[t]['hits'] (mutated here) so each fires once."""
    ev = []
    for t, p in positions.items():
        hits = list(prev.get("positions", {}).get(t, {}).get("hits", []))
        new = []
        if "zigzag" in BOTS.get(p["magic"], "").lower():
            new = [lv for lv in MILESTONES if p["profit"] >= lv and lv not in hits]
            hits += new
        p["hits"] = hits
        if new:
            ev.append(("PROFIT", t, dict(p, level=max(new))))
    return ev


def close_details(m, ticket: str) -> tuple[float | None, float | None]:
    deals = m.history_deals_get(position=int(ticket)) or []
    if not deals:
        return None, None
    pnl = sum(float(d.profit) + float(d.swap) + float(d.commission) for d in deals)
    outs = [d for d in deals if int(d.entry) in (1, 2, 3)]          # OUT, INOUT, OUT_BY
    return pnl, (float(outs[-1].price) if outs else None)


def message(m, kind: str, t: str, x: dict) -> tuple[str, str, str]:
    """(head, plain body for email, Telegram HTML card)."""
    # .get, not [] — a CLOSED event is replayed from the PREVIOUS snapshot, so a magic dropped
    # from --bots between runs would otherwise crash the whole feed on its last close.
    bot = BOTS.get(x["magic"], f"magic {x['magic']}")
    side = "BUY" if x["type"] % 2 == 0 else "SELL"
    arrow = "⬆️ BUY" if side == "BUY" else "⬇️ SELL"
    sl = f" · SL {x['sl']:,.2f}" if x.get("sl") else ""
    foot = f"#{t} · {LABEL}"
    sym = f"<b>{_E(x['symbol'])}</b>"
    if kind == "TRADABLE":
        ot = ORDER_TYPES.get(x["type"], str(x["type"]))
        head = f"🟡 TRADABLE · {bot}"
        line = f"{ot} {x['symbol']} {x['volume']} @ {x['price']:,.2f}{sl}"
        html = card("⏳", f"SIGNAL · {_E(ot)} {_E(x['symbol'])}", bot,
                    [f"{_E(ot)} {sym} {x['volume']} lot", f"Triggers at: <b>{x['price']:,.2f}</b>"] + risk_rows(m, x), foot)
    elif kind == "TRADED":
        head = f"🟢 TRADED · {bot}"
        note = arm_note(x["magic"])
        line = f"{side} {x['symbol']} {x['volume']} @ {x['price']:,.2f}{sl}" + note
        html = card("🚀", f"SIGNAL · {side} {_E(x['symbol'])} NOW", bot,
                    [f"{arrow} {sym} {x['volume']} lot @ <b>{x['price']:,.2f}</b>"] + risk_rows(m, x)
                    + ([f"<i>{_E(note.strip())}</i>"] if note else []), foot)
    elif kind == "RESIZED":
        head = f"🔵 TRADED (resized) · {bot}"
        note = arm_note(x["magic"])
        line = f"{side} {x['symbol']} {x['old_volume']} → {x['volume']} (entry {x['price']:,.2f})" + note
        what = "ADDED TO POSITION" if x["volume"] > x["old_volume"] else "POSITION REDUCED"
        html = card("🔄", what, bot,
                    [f"{arrow} {sym}: {x['old_volume']} → <b>{x['volume']}</b> lot",
                     f"Entry: {x['price']:,.2f}"] + risk_rows(m, x)
                    + ([f"<i>{_E(note.strip())}</i>"] if note else []), foot)
    elif kind == "PROFIT":
        head = f"💰 +${x['level']:,.0f} REACHED · {bot}"
        hint = ("You may raise the SL (bot only ever raises it, never lowers)" if SL_HINT
                else "Lock ladder active: +$100→+$50, +$200→+$80, +$300→+$120, then 2.5×ATR trail"
                if "lock" in bot.lower() and "no lock" not in bot.lower()
                else "Report only: no lock; the bot trails the stop 3×ATR behind the high")
        line = (f"{side} {x['symbol']} {x['volume']} @ {x['price']:,.2f} · floating {money(x['profit'])}"
                f" · SL {x['sl']:,.2f}\n" + hint)
        html = card("💰", f"PROFIT MILESTONE +${x['level']:,.0f}", bot,
                    [f"{arrow} {sym} {x['volume']} lot @ {x['price']:,.2f}",
                     f"Floating: <b>{money(x['profit'])}</b> 🟢"] + risk_rows(m, x) + [f"<i>{_E(hint)}</i>"], foot)
    else:
        ci = close_info(m, t)
        pnl, exit_px = ci.get("pnl"), ci.get("exit_px")
        approx = pnl is None
        v = x["profit"] if approx else pnl
        verdict = "WIN" if v > 0.005 else "LOSS" if v < -0.005 else "FLAT"
        head = f"{pnl_icon(v)} CLOSED {verdict} · {bot}"
        ex = f" → {exit_px:,.2f}" if exit_px else ""
        pl = money(pnl) if not approx else f"~{money(x['profit'])} (last seen)"
        line = f"{side} {x['symbol']} {x['volume']} · {x['price']:,.2f}{ex} · P&L {pl}"
        title = {"WIN": "CLOSED IN PROFIT", "LOSS": "CLOSED AT A LOSS", "FLAT": "CLOSED FLAT"}[verdict]
        b = balance_of(m)
        rows = [f"{arrow} {sym} {x['volume']} lot",
                f"Entry {x['price']:,.2f} → Exit <b>{exit_px:,.2f}</b>" if exit_px else f"Entry {x['price']:,.2f}",
                f"Result: <b>{'~' if approx else ''}{money(v)}</b> {dot(v)}" + (f" ({v / b:+.2%} of balance)" if b > 0 else "")]
        if ci.get("swap"):
            rows.append(f"incl. swap {money(ci['swap'])}")
        rows.append(f"Held: {held(ci.get('secs'))}" + (f" · {REASONS[ci['reason']]}" if ci.get("reason") in REASONS else ""))
        html = card(pnl_icon(v), f"{title} · {'~' if approx else ''}{money(v)}", bot, rows, foot)
    return head, f"{line}\n{eat_now()}\n#{t} · {LABEL}", html


AB_ARMS = (360608, 360613)          # §3eu live A/B: full size vs the downside-vol size dial
AB_CONFIG = ROOT / "configs" / "v5_zigzag_trail_ftmo_v.json"


def ab_started() -> datetime | None:
    """The day the A/B began (arm V's deployment). Before it, arm B has trades and arm V cannot,
    so a 'trade counts differ' warning would be a false alarm every run of the first week."""
    try:
        return datetime.fromisoformat(
            str(json.loads(AB_CONFIG.read_text())["deployed_on"])).replace(tzinfo=timezone.utc)
    except Exception:                                                # noqa: BLE001
        return None


def weekly(m) -> tuple[str, str, str]:
    """Realised P/L per bot over the last 7 days.

    *** THE MAGIC-ON-CLOSE TRAP. *** This used to filter deals by `d.magic == magic`, which is
    wrong and silently under-reported every bot here: a deal carries the magic of the ORDER that
    produced it, so a position closed by a server-side SL or TP comes back with **magic 0**. The
    ZigZag exits almost entirely on its trailing stop, so its closes were being dropped and the
    weekly number drifted toward zero. `v5_zigzag_results.closed_trades` exists precisely to
    avoid this — it collects position ids whose OPENING deal carries the magic and then takes
    every deal belonging to those positions.
    """
    from scripts.v5_zigzag_results import closed_trades                  # noqa: PLC0415
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=7)
    acct = m.account_info()
    rows, by_magic = [], {}
    for magic, name in BOTS.items():
        try:
            tr = [t for t in closed_trades(m, magic, days=14)
                  if t["close_time"] >= cutoff]
        except Exception:                                                # noqa: BLE001
            tr = []
        realised = sum(float(t["net"]) for t in tr)
        wins = sum(1 for t in tr if float(t["net"]) > 0)
        floating = sum(float(p.profit) + float(p.swap)
                       for p in (m.positions_get() or []) if int(p.magic) == magic)
        rows.append((name, realised, len(tr), wins, floating))
        by_magic[magic] = (name, realised, len(tr), floating)
    tot = sum(r[1] for r in rows)
    lines = [f"Week to {now:%a %d %b %Y} (last 7 days)"]
    for name, real, n, w, fl in rows:
        lines.append(f"• {name}: realised {money(real)} · {n} closed ({w} won) · open {money(fl)}")
    # Head-to-head, so the A/B is readable without arithmetic on a phone.
    if all(k in by_magic for k in AB_ARMS):
        (nb, rb, cb, fb), (nv, rv, cv, fv) = (by_magic[AB_ARMS[0]], by_magic[AB_ARMS[1]])
        started = ab_started()
        ramping = started is not None and started > cutoff
        warn = ("  ⚠ trade counts differ: a SIZE dial must not change WHICH trades happen"
                if cb != cv and not ramping else "")
        lines.append(f"A/B §3eu — V minus B: realised {money(rv - rb)} · open {money(fv - fb)}"
                     f" · {cb} vs {cv} closed" + warn)
        if ramping:
            lines.append(f"   (A/B started {started:%d %b}; earlier arm-B trades are not paired)")
    lines.append(f"TOTAL realised {money(tot)} · equity ${float(acct.equity):,.2f}")
    h = [f"📊 <b>WEEKLY P/L</b> · {_E(LABEL)}", RULE, f"<i>Week to {now:%a %d %b %Y} (last 7 days)</i>", ""]
    for name, real, n, w, fl in rows:
        h.append(f"{pnl_icon(real) if n else '▫️'} <b>{_E(name)}</b>\n"
                 f"      {n} closed ({w} won) · realised <b>{money(real)}</b> · open {money(fl)}")
    h += [_E(x) for x in lines[1 + len(rows):-1]]
    h += ["", f"{pnl_icon(tot)} <b>TOTAL realised {money(tot)}</b>", f"💼 Equity <b>${float(acct.equity):,.2f}</b>",
          "", f"🕒 <b>{eat_now()}</b>"]
    return f"📊 WEEKLY P/L · {LABEL}", "\n".join(lines), "\n".join(h)


def initial_balance(m, fallback: float) -> float:
    """The account's starting capital: its deposits less withdrawals (balance deals), as a prop
    firm counts it; the current balance when the history has none."""
    deals = m.history_deals_get(datetime(2000, 1, 1, tzinfo=timezone.utc), datetime.now(timezone.utc)) or ()
    total = sum(float(d.profit) for d in deals if int(d.type) == 2)          # DEAL_TYPE_BALANCE
    return total if total > 0 else fallback


def prop_check(m, a, prev: dict | None) -> dict:
    """Prop-compliance WATCH for this account: Telegram alerts only, never touches a trade."""
    from scripts.v5_notify import notify  # noqa: PLC0415
    from src.v5 import challenge_guards as cg  # noqa: PLC0415
    from src.v5.prop_watch import check, new_state  # noqa: PLC0415
    cg.set_reset_tz(a.reset_tz)
    acct = m.account_info()
    balance, equity, now = float(acct.balance), float(acct.equity), datetime.now(timezone.utc)
    state = prev or new_state(initial_balance(m, balance), balance, equity, now)
    state, alerts = check(state, balance, equity, now, LABEL,
                          daily=a.daily_dd / 100, overall=a.overall_dd / 100)
    for head, body in alerts:
        print(head, "|", body.replace("\n", " | "))
        if not a.dry:
            notify(head, body, f"{head}\n{body}", tag="ActionNeeded")
    return state


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18815)
    ap.add_argument("--weekly", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print, do not send")
    ap.add_argument("--label", default="Switch", help="account name shown in every message")
    ap.add_argument("--bots", default="",
                    help="magic=Name,... e.g. '360605=Book (XAU champion),360606=ZigZag,360607=Trail-runner'")
    ap.add_argument("--milestones", default="",
                    help="comma list of $ levels for ZigZag profit alerts, e.g. '50,100,200,300'")
    ap.add_argument("--no-sl-hint", action="store_true", help="milestone alerts say 'report only, no lock'")
    # prop-compliance WATCH (information only, src/v5/prop_watch.py): user 2026-12-03
    ap.add_argument("--no-prop", action="store_true", help="no prop-compliance alerts for this account")
    ap.add_argument("--daily-dd", type=float, default=5.0, help="prop daily drawdown limit, %% of the day anchor")
    ap.add_argument("--overall-dd", type=float, default=10.0, help="prop overall drawdown limit, %% of initial balance")
    ap.add_argument("--reset-tz", default="ny+7", help="server-day reset: ny+7 (most brokers), ftmo, fp, utc+N")
    a = ap.parse_args()
    global LABEL, BRIDGE_PEERS, STATE, MILESTONES, SL_HINT
    LABEL = a.label
    if a.milestones:
        MILESTONES = tuple(sorted(float(x) for x in a.milestones.split(",") if x.strip()))
    SL_HINT = not a.no_sl_hint
    BRIDGE_PEERS = PEERS_BY_PORT.get(a.port, ())
    if a.bots:
        BOTS.clear()
        for item in a.bots.split(","):
            k, v = item.split("=", 1)
            BOTS[int(k)] = v.strip()
    if a.port != 18815:                    # one state file per account
        STATE = STATE.with_name(f"trade_events_{a.port}_state.json")
    busy = wait_for_peers() if not a.weekly else None
    if busy:
        print(f"peer busy ({busy}); skipping this run")
        return 0
    from mt5linux import MetaTrader5  # noqa: PLC0415
    from scripts.v5_notify import notify  # noqa: PLC0415
    m = MetaTrader5(host="localhost", port=a.port)
    if not m.initialize():
        print("init failed", m.last_error())
        return 1
    # NO m.shutdown() anywhere: bridge 18815 is shared.
    if a.weekly:
        subj, body, html = weekly(m)
        if not a.no_prop and STATE.exists():
            from src.v5.prop_watch import weekly_line  # noqa: PLC0415
            prop = json.loads(STATE.read_text()).get("prop")
            if prop:
                body += "\n" + weekly_line(prop, daily=a.daily_dd / 100)
                html += "\n" + _E(weekly_line(prop, daily=a.daily_dd / 100))
        print(subj + "\n" + body)
        if not a.dry:
            notify(subj, body, f"{subj}\n{body}", html=html, tag="Report")
        return 0
    orders, positions = snapshot(m)
    prev = json.loads(STATE.read_text()) if STATE.exists() else None
    import scripts.v5_notify as VN  # noqa: PLC0415
    msg_ids = dict((prev or {}).get("msg_ids", {}))
    prop = None if a.no_prop else prop_check(m, a, (prev or {}).get("prop"))
    if prev is None:
        print(f"first run: recording {len(orders)} order(s), {len(positions)} position(s) silently")
    else:
        for kind, t, x in diff(prev, orders, positions) + milestones(prev, positions):
            head, body, html = message(m, kind, t, x)
            tag = ("SignalForAction" if SL_HINT else "Results") if kind == "PROFIT" else EVENT_TAG.get(kind, "ActionTaken")
            rep = msg_ids.get(t) if kind in ("CLOSED", "PROFIT", "TRADED", "RESIZED") else None
            print(head, "|", body.replace("\n", " | "), "|", tag, "| reply_to", rep)
            if not a.dry:
                VN.LAST_TG_MSG_ID = None
                notify(head, body, f"{head}\n{body}", html=html, tag=tag, reply_to=rep)
                if kind in ("TRADED", "TRADABLE") and VN.LAST_TG_MSG_ID:
                    msg_ids[t] = VN.LAST_TG_MSG_ID           # results will reply to this signal
    zz_bar = (prev or {}).get("zz_bar")
    zf = ZZ_STATE_BY_PORT.get(a.port)
    if zf and (ROOT / "data" / "v5_runs" / zf).exists():
        zz = json.loads((ROOT / "data" / "v5_runs" / zf).read_text())
        alert = zz_alert(zz, zz_bar)
        if alert:
            head, body = alert
            print(head, "|", body.replace("\n", " | "))
            if not a.dry:
                notify(head, f"{body}\n{LABEL}", f"{head}\n{body}\n{LABEL}",
                       html=plain_html(head, f"{body}\n{LABEL}"), tag="SignalForAction")
        if zz.get("executed") is not False:          # a dry-run state must not consume the bar
            zz_bar = zz.get("last_bar", zz_bar)
    if not a.dry:
        msg_ids = {k: v for k, v in msg_ids.items() if k in orders or k in positions}
        STATE.write_text(json.dumps(dict(orders=orders, positions=positions, zz_bar=zz_bar, msg_ids=msg_ids, prop=prop,
                                         at=datetime.now(timezone.utc).isoformat()), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
