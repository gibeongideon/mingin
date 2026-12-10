#!/usr/bin/env python3
"""THE DESK: one read-only view of what every live strategy holds and wants right now (gold first, then the book).

Runs ON THE VPS. It never sends an order and never calls shutdown() on a bridge. Sources:
  * accounts: account_info + positions/orders per magic on each live bridge (magic 0 = YOURS, report only)
  * strategy intent: the LAST run block of each bot's own log (what it decided on its latest pass) and the
    advisor's state file. Reading the logs reflects exactly what ran and adds no load on the bridges.
  * flags: stale logs (no run for 3x the bot's interval on a weekday), tracebacks in the last block, a
    manual position on a bot account, forward-audit KILL/KEEP verdicts.

    python scripts/desk.py --scope xau          # gold strategies + accounts
    python scripts/desk.py --scope book         # book, NAS ORB + accounts
    python scripts/desk.py --scope all --send   # the daily Telegram brief (short form)
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "v5_runs"

ACCOUNTS = {18815: "Switch 40080430", 18821: "Switch 40082926", 18822: "Switch 40082928",
            18823: "Switch 40082929", 18817: "Darwinex"}
MAGICS = {0: "MANUAL (yours)", 360595: "Book", 360614: "PDH gold", 360601: "ZigZag A", 360613: "ZigZag C",
          360626: "Scalper", 360627: "ZigZag B", 360628: "ZigZag V", 360629: "Book (pure)", 360630: "ZigZag B",
          360631: "Scalper", 360632: "NAS100 ORB", 360633: "NAS100 ORB (monitor)", 360634: "Scalper", 360635: "Scalper TRAIL 3A", 360605: "Book (Darwinex)", 360606: "ZigZag (Darwinex)",
          360607: "Trail-runner (Darwinex)", 360610: "ZigZag C (Darwinex)"}
# label, log file, expected minutes between runs, scope, patterns worth showing from the last block
BOTS = [
    ("Book 360595 (Switch)", "xau-btc-switch.log", 240, "both", [r"guards:", r"^\s+(BTC|XAUCHAMP)\s", r"PLAN:"]),
    ("Book 360629 (Switch3)", "xau-btc-switch3.log", 240, "both", [r"guards:", r"^\s+(BTC|XAUCHAMP)\s", r"PLAN:"]),
    ("PDH gold 360614", "pdh-switch.log", 5, "xau", [r"prior-day high", r"RESTING|DECISION|POSITION|>>"]),
    ("Scalper 360626", "scalp-switch.log", 1, "xau", [r"p\(prev\)"]),
    ("Scalper 360631", "scalp-switch4.log", 1, "xau", [r"p\(prev\)"]),
    ("Scalper 360634", "scalp-switch2.log", 1, "xau", [r"p\(prev\)"]),
    ("Scalper TRAIL 360635", "scalp-switch-trail.log", 1, "xau", [r"p\(prev\)", r"trail #"]),
    ("ZigZag A 360601", "zigzag-trail-switch.log", 60, "xau", [r"P\(bottom\)", r"open under", r"ACTION"]),
    ("ZigZag C 360613", "zigzag-trail-switch-c.log", 60, "xau", [r"P\(bottom\)", r"open under", r"ACTION"]),
    ("ZigZag B 360627", "zigzag-switch2-b.log", 60, "xau", [r"P\(bottom\)", r"open under", r"ACTION"]),
    ("ZigZag V 360628", "zigzag-switch2-v.log", 60, "xau", [r"P\(bottom\)", r"open under", r"ACTION"]),
    ("ZigZag B 360630", "zigzag-switch4-b.log", 60, "xau", [r"P\(bottom\)", r"open under", r"ACTION"]),
    ("NAS100 ORB 360632", "nas-orb-switch3.log", 5, "book", [r"session bars", r"POSITION", r"ENTER", r">>", r"waiting"]),
    ("NAS100 ORB 360633", "nas-orb-switch.log", 5, "book", [r"session bars", r"POSITION", r"ENTER", r">>", r"waiting"]),
]


def last_block(path: Path) -> tuple[datetime | None, list[str]]:
    """The last '===== <iso time> =====' run block of a bot log."""
    if not path.exists():
        return None, []
    with path.open("rb") as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - 60000))
        text = fh.read().decode(errors="ignore")
    parts = re.split(r"^===== (\S+)[^\n]*$", text, flags=re.M)
    if len(parts) < 3:
        return None, text.splitlines()[-15:]
    try:
        ts = datetime.fromisoformat(parts[-2].replace("Z", "+00:00"))
    except ValueError:
        ts = None
    return ts, parts[-1].strip("\n").splitlines()


def market_hours(now: datetime) -> bool:
    """Weekday and not Friday after 21:00 UTC / Sunday before the open: when a stale log means something."""
    return now.weekday() < 5 and not (now.weekday() == 4 and now.hour >= 21)


def bot_section(scope: str, now: datetime) -> tuple[list[str], list[str], list[str]]:
    full, short, flags = [], [], []
    for label, log, every, sc, pats in BOTS:
        if scope != "all" and sc not in (scope, "both"):
            continue
        ts, body = last_block(RUNS / log)
        age = (now - ts).total_seconds() / 60 if ts else float("inf")
        keep = [ln.strip() for ln in body if any(re.search(p, ln) for p in pats)]
        full.append(f"  {label}  (last run {age:.0f} min ago)")
        full += [f"      {k[:150]}" for k in keep[:6]] or ["      (nothing matched in the last block)"]
        if age > 3 * every + 10 and market_hours(now):
            flags.append(f"STALE: {label} last ran {age:.0f} min ago (expected every {every} min)")
        if any("Traceback" in ln or "ERROR" in ln for ln in body):
            flags.append(f"ERROR in the last run of {label} ({log})")
        short.append(f"{label}: " + (keep[0][:90] if keep else "-"))
    return full, short, flags


def advisor_line() -> str:
    try:
        d = json.loads((RUNS / "xau_advisor_state.json").read_text())
        st = d.get("state", {})
        return (f"XAU advisor {st.get('name')} p {float(st.get('p', float('nan'))):.2f} since {str(st.get('since', ''))[:10]}, "
                f"bias {d.get('bias', {}).get('side')}, health {d.get('health')}")
    except Exception as exc:  # noqa: BLE001
        return f"XAU advisor state unreadable ({type(exc).__name__})"


def connect(port: int):
    from mt5linux import MetaTrader5  # noqa: PLC0415
    for i in range(3):
        m = MetaTrader5(host="localhost", port=port)
        if m.initialize():
            return m
        time.sleep(2 + 2 * i)
    return None


def accounts_section() -> tuple[list[str], list[str], list[str]]:
    full, short, flags = [], [], []
    for port, name in ACCOUNTS.items():
        m = connect(port)                      # NEVER m.shutdown(): every bridge is shared
        if m is None:
            flags.append(f"BRIDGE DOWN: {name} port {port}")
            full.append(f"  {name} (port {port}): bridge not answering")
            continue
        ai = m.account_info()
        pos, orders = m.positions_get() or [], m.orders_get() or []
        by: dict[int, list] = {}
        for p in pos:
            by.setdefault(int(p.magic), []).append(p)
        full.append(f"  {name} ({ai.login}, {'demo' if int(ai.trade_mode) == 0 else 'REAL'}): balance ${ai.balance:,.2f} "
                    f"equity ${ai.equity:,.2f} ({ai.equity - ai.balance:+,.2f} floating), {len(pos)} positions, {len(orders)} orders")
        parts = []
        for mg, ps in sorted(by.items()):
            pl = sum(float(p.profit) + float(p.swap) for p in ps)
            syms = ",".join(sorted({p.symbol for p in ps}))
            nm = MAGICS.get(mg, f"magic {mg}")
            full.append(f"      {nm:<24} {len(ps)} pos {sum(float(p.volume) for p in ps):.2f} lots {syms:<16} P/L {pl:+,.2f}")
            parts.append(f"{nm} {pl:+,.0f}")
            if mg == 0:
                flags.append(f"MANUAL position(s) on {name}: {len(ps)} ({syms}); report only, they move the bot guards")
        for o in orders:
            full.append(f"      order: {MAGICS.get(int(o.magic), int(o.magic))} {o.symbol} @ {o.price_open} sl {o.sl}")
        short.append(f"{name}: eq ${ai.equity:,.0f} ({ai.equity - ai.balance:+,.0f}) " + ("; ".join(parts) if parts else "flat"))
    return full, short, flags


def audit_lines() -> list[str]:
    try:
        out = subprocess.run([sys.executable, str(ROOT / "scripts" / "forward_audit.py"), "--short"],
                             capture_output=True, text=True, timeout=240).stdout
        return [ln for ln in out.splitlines() if "->" in ln]
    except Exception as exc:  # noqa: BLE001
        return [f"forward audit failed: {type(exc).__name__}"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--scope", choices=("xau", "book", "all"), default="all")
    ap.add_argument("--send", action="store_true", help="send the short brief via scripts/v5_notify.py")
    ap.add_argument("--no-audit", action="store_true")
    a = ap.parse_args()
    now = datetime.now(timezone.utc)
    acc_full, acc_short, acc_flags = accounts_section()
    bot_full, bot_short, bot_flags = bot_section(a.scope, now)
    adv = advisor_line() if a.scope in ("xau", "all") else ""
    audit = [] if a.no_audit else audit_lines()
    flags = acc_flags + bot_flags + [f"AUDIT {ln}" for ln in audit if "KILL" in ln or "KEEP" in ln]
    full = ([f"DESK ({a.scope}) {now:%Y-%m-%d %H:%M} UTC", "ACCOUNTS"] + acc_full + ["STRATEGIES (latest decision)"]
            + bot_full + ([f"  {adv}"] if adv else []) + ["FORWARD AUDIT"] + [f"  {ln}" for ln in audit]
            + ["FLAGS"] + [f"  ! {f}" for f in (flags or ["none"])])
    print("\n".join(full))
    if a.send:
        short = ([f"Desk {now:%a %d %b %H:%M} UTC"] + acc_short + [""] + bot_short + ([adv] if adv else [])
                 + ([""] + [f"! {f}" for f in flags] if flags else ["no flags"]))
        sys.path.insert(0, str(ROOT))
        from scripts.v5_notify import notify  # noqa: PLC0415
        print(f"sent: {notify(f'[desk] daily brief {now:%Y-%m-%d}', chr(10).join(full), chr(10).join(short)[:3800])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
