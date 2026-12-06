"""Prop-firm compliance WATCH for accounts that have no breach rules (user 2026-12-03).

"Let me have notification on the account compliance. Use 5 max DD daily and 10 overall ...
don't stop the trades, this doesn't have breach rules, you just say it could have been
breached if it was a prop firm."

So this is information only: it never closes, blocks or sizes anything. For each account it
measures what a prop firm would measure and says when a limit WOULD have been broken:

  daily    equity below the day anchor by >= DAILY (5%)   anchor = max(balance, equity) at the
                                                          first check of the server day
  overall  equity below the initial balance by >= OVERALL (10%)

The day roll and both limit tests are the challenge bots' own (`challenge_guards`), so a
"would have breached" here means exactly what the live guards would have done.

Two levels, each at most once per server day so the phone is not flooded:
  NEAR     at WARN (80%) of a limit  -> 4% daily / 8% overall
  BREACH   at the limit              -> 5% daily / 10% overall

Equity is sampled when the watcher runs (its timer), so a dip that recovers between two runs
is not seen; the message says "at check time".
"""
from __future__ import annotations

from datetime import datetime

from src.v5 import challenge_guards as cg

DAILY = 0.05
OVERALL = 0.10
WARN = 0.80


def pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def new_state(initial_balance: float, balance: float, equity: float, now_utc: datetime) -> dict:
    return dict(initial_balance=float(initial_balance), day_anchor=float(max(balance, equity)),
                day_anchor_date=cg.platform_date(now_utc), sent={}, worst_daily={})


def check(state: dict, balance: float, equity: float, now_utc: datetime, label: str,
          daily: float = DAILY, overall: float = OVERALL, warn: float = WARN
          ) -> tuple[dict, list[tuple[str, str]]]:
    """One look at the account. Returns (new state, [(headline, body), ...] to send)."""
    state = cg.roll_day(dict(state), balance, equity, now_utc)
    today = state["day_anchor_date"]
    sent = {k: v for k, v in state.get("sent", {}).items() if v == today}   # once per day
    anchor, initial = state["day_anchor"], state["initial_balance"]
    day_dd = max(0.0, (anchor - equity) / anchor) if anchor > 0 else 0.0
    all_dd = max(0.0, (initial - equity) / initial) if initial > 0 else 0.0
    worst = dict(state.get("worst_daily", {}))
    worst[today] = max(worst.get(today, 0.0), day_dd)
    worst = dict(sorted(worst.items())[-14:])                               # two weeks kept

    alerts: list[tuple[str, str]] = []

    def emit(key: str, head: str, lines: list[str]) -> None:
        if key in sent:
            return
        sent[key] = today
        alerts.append((head, "\n".join(lines + [
            f"Equity ${equity:,.2f} · balance ${balance:,.2f} (at check time)",
            "Information only: no trade was touched — this account has no breach rules.",
        ])))

    for name, dd, limit, ref, ref_name, hit in (
        ("daily", day_dd, daily, anchor, "today's start", cg.daily_guard_hit(state, equity, frac=daily)),
        ("overall", all_dd, overall, initial, "initial balance", cg.overall_halt_hit(state, equity, frac=overall)),
    ):
        if hit:
            emit(f"{name}-breach", f"🚨 PROP CHECK · {label} WOULD HAVE BREACHED {name} {pct(limit)}",
                 [f"{name.capitalize()} drawdown {pct(dd)} from {ref_name} ${ref:,.2f} "
                  f"(limit {pct(limit)} = ${ref * (1 - limit):,.2f})."])
        elif dd >= limit * warn - 1e-9:                          # 10% x 0.8 is 0.0800...02 in floats
            emit(f"{name}-near", f"⚠️ PROP CHECK · {label} near the {name} {pct(limit)} limit",
                 [f"{name.capitalize()} drawdown {pct(dd)} of {pct(limit)} allowed, from {ref_name} "
                  f"${ref:,.2f} — a prop firm would breach at ${ref * (1 - limit):,.2f}."])

    state.update(sent=sent, worst_daily=worst)
    return state, alerts


def weekly_line(state: dict, daily: float = DAILY) -> str:
    """For the weekly report: the worst day of the last 7 and whether a prop firm would have passed it."""
    days = list(state.get("worst_daily", {}).items())[-7:]
    if not days:
        return "Prop check: no data yet"
    day, dd = max(days, key=lambda kv: kv[1])
    verdict = "would have BREACHED" if dd >= daily else "within limits"
    return f"Prop check (5% day / 10% overall): worst day {day} {pct(dd)} — {verdict}"
