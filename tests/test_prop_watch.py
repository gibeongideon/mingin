"""Prop-compliance watch (information only): NEAR at 80% of a limit, WOULD-HAVE-BREACHED at the
limit (5% daily from the day anchor, 10% overall from the initial balance), each at most once per
server day, and nothing in it can touch a trade (it only returns messages)."""
from datetime import datetime, timezone

from src.v5 import challenge_guards as cg
from src.v5.prop_watch import check, new_state, weekly_line

cg.set_reset_tz("utc+3")
T0 = datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc)    # 11:00 UTC+3
T1 = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)   # same server day
T2 = datetime(2026, 12, 3, 21, 1, tzinfo=timezone.utc)   # 00:01 UTC+3, next day


def heads(alerts):
    return [h for h, _ in alerts]


def test_quiet_inside_limits():
    s = new_state(10_000, 10_000, 10_000, T0)
    s, a = check(s, 10_000, 9_700, T0, "Switch")          # -3%: below the 4% warning
    assert a == []


def test_near_then_breach_daily_once_each_per_day():
    s = new_state(10_000, 10_000, 10_000, T0)
    s, a = check(s, 10_000, 9_580, T0, "Switch")          # -4.2% of the day
    assert heads(a) == ["⚠️ PROP CHECK · Switch near the daily 5.00% limit"]
    s, a = check(s, 10_000, 9_570, T1, "Switch")          # still near: not repeated
    assert a == []
    s, a = check(s, 10_000, 9_490, T1, "Switch")          # -5.1%: would have breached
    assert heads(a) == ["🚨 PROP CHECK · Switch WOULD HAVE BREACHED daily 5.00%"]
    assert "no trade was touched" in a[0][1]
    s, a = check(s, 10_000, 9_400, T1, "Switch")          # deeper, same day: no repeat
    assert a == []


def test_day_anchor_rolls_at_server_midnight():
    s = new_state(10_000, 10_000, 10_000, T0)
    s, _ = check(s, 10_000, 9_490, T0, "A")               # breached today
    s, a = check(s, 9_490, 9_490, T2, "A")                # new day: anchor = 9,490, DD 0
    assert a == []
    assert s["day_anchor"] == 9_490


def test_overall_uses_the_initial_balance():
    s = new_state(10_000, 9_200, 9_200, T0)               # already down 8% overall
    s, a = check(s, 9_200, 9_200, T0, "B")
    assert heads(a) == ["⚠️ PROP CHECK · B near the overall 10.00% limit"]
    s, a = check(s, 9_200, 8_950, T2, "B")                # -10.5% overall
    assert "🚨 PROP CHECK · B WOULD HAVE BREACHED overall 10.00%" in heads(a)


def test_weekly_line_reports_the_worst_day():
    s = new_state(10_000, 10_000, 10_000, T0)
    s, _ = check(s, 10_000, 9_600, T0, "C")
    assert weekly_line(s) == "Prop check (5% day / 10% overall): worst day 2026-12-03 4.00% — within limits"
    s, _ = check(s, 10_000, 9_400, T1, "C")
    assert weekly_line(s).endswith("6.00% — would have BREACHED")
