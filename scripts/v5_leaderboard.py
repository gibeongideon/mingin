"""Bot leaderboard: every bot (magic) on every account, ranked, with a CSV history.

Built 2026-12-15 for the portfolio plan: track each bot live, then promote the best ones to a
single funding account. READ-ONLY: it only reads deal history and positions, never trades, and
never calls mt5.shutdown() (shared bridges).

Per bot (all closed positions since its first trade):
    trades, win %, net $, net % of the account's balance, live Sharpe (daily P/L / balance,
    zero-filled calendar days, x sqrt(365)), max drawdown % of balance, last-7-days net,
    open P/L, and a maturity flag (n < MIN_N trades = too early to rank).

Grouping uses the OPENING deal's magic (a server-side SL/TP close comes back as magic 0; see the
magic-on-close trap in v5_trade_events_notify.weekly). Magic 0 (manual trades) is reported only
as a footnote, never ranked.

Outputs:
    data/v5_runs/leaderboard/history.csv   one row per bot per run (appended)
    data/v5_runs/leaderboard/trades.csv    every closed trade, rewritten each run
    data/v5_runs/leaderboard/latest.txt    the board as sent

Usage:
    python scripts/v5_leaderboard.py                 # print only
    python scripts/v5_leaderboard.py --send          # + Telegram
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "v5_runs" / "leaderboard"
MIN_N = 30
ENTRY_IN, CLOSING = 0, (1, 2, 3)

# port -> account label. 40080430 is the side-by-side monitoring account.
ACCOUNTS = {
    18815: "Switch monitor 40080430",
    18821: "Switch ZigZag 40082926",
    18822: "Switch Book 40082928",
    18823: "Switch Scalp 40082929",
    18817: "Darwinex demo",
    18824: "Pepperstone Razor 61654487",
    18816: "FundingPips trial 40000521513",
}
NAMES = {
    360595: "Book XAU+BTC", 360600: "Trail-runner", 360601: "ZigZag (no lock)",
    360605: "Book XAU", 360606: "ZigZag", 360607: "Trail-runner",
    360613: "ZigZag V", 360614: "PDH day-trade", 360626: "Scalp gold",
    360627: "ZigZag B", 360628: "ZigZag V", 360629: "Book XAU+BTC", 360630: "ZigZag B",
    360631: "Scalp gold", 360632: "NAS100 ORB", 360646: "NAS100 ORB (2929)", 360634: "Scalper", 360636: "ZigZag S", 360649: "ZigZag S (book 1/4)", 360650: "Book (curated 2926)", 360651: "NAS100 ORB (curated 2926)", 360652: "NY-15h reversal B (curated 2926)",
    360637: "Scalp BASKET", 360638: "Scalp BASKET",
    360596: "Swap observe (futures probe)", 360602: "XAU advisor executor", 360610: "ZigZag C",
    360633: "NAS100 ORB", 360635: "Scalp + trail", 360639: "PYRAMID contest (experimental)", 360640: "PYRAMID contest Pepperstone", 360641: "PYRAMID enter-now FP trial", 360642: "NY-15h reversal A (exit 16:50)", 360643: "NY-15h reversal B (exit 16:30)", 360644: "OIL 09:00 open fade (fwd test)", 360645: "NY-15h reversal B on 40082928 (portfolio leg)", 360647: "ZigZag S (FP)", 360648: "NAS100 ORB (FP)",
}


def account_rows(m, port: str, label: str, days: int) -> tuple[list[dict], list[dict], float]:
    now = datetime.now(timezone.utc)
    deals = m.history_deals_get(now - timedelta(days=days), now + timedelta(days=3)) or []
    acct = m.account_info()
    bal = float(acct.balance) if acct else float("nan")
    by_pos, magic_of = {}, {}
    for d in deals:
        pid = int(getattr(d, "position_id", 0) or 0)
        if not pid:
            continue
        by_pos.setdefault(pid, []).append(d)
        if d.entry == ENTRY_IN:
            magic_of.setdefault(pid, int(d.magic))
    trades = []
    for pid, ds in by_pos.items():
        if pid not in magic_of:
            continue
        ds.sort(key=lambda d: d.time)
        closes = [d for d in ds if d.entry in CLOSING]
        if not closes:
            continue
        o, c = ds[0], closes[-1]
        net = sum(float(d.profit) + float(d.swap) + float(d.commission) for d in ds)
        trades.append(dict(account=label, port=port, magic=magic_of[pid], position=pid,
                           symbol=o.symbol, side="BUY" if o.type == 0 else "SELL",
                           volume=float(o.volume),
                           open_time=datetime.fromtimestamp(int(o.time), timezone.utc),
                           close_time=datetime.fromtimestamp(int(c.time), timezone.utc),
                           net=round(net, 2)))
    floating = {}
    for p in m.positions_get() or []:
        floating[int(p.magic)] = floating.get(int(p.magic), 0.0) + float(p.profit) + float(p.swap)
    bots = []
    for mg in sorted({t["magic"] for t in trades} | set(floating)):
        tr = sorted((t for t in trades if t["magic"] == mg), key=lambda t: t["close_time"])
        bots.append(stats(label, mg, tr, bal, floating.get(mg, 0.0), now))
    return bots, trades, bal


def stats(label, mg, tr, bal, fl, now) -> dict:
    n = len(tr)
    net = sum(t["net"] for t in tr)
    wins = sum(1 for t in tr if t["net"] > 0)
    sharpe = dd = float("nan")
    if n >= 2 and bal > 0:
        first = tr[0]["close_time"].date()
        span = (now.date() - first).days + 1
        daily = [0.0] * span
        for t in tr:
            daily[(t["close_time"].date() - first).days] += t["net"] / bal
        mu = sum(daily) / span
        sd = math.sqrt(sum((x - mu) ** 2 for x in daily) / max(span - 1, 1))
        sharpe = mu / sd * math.sqrt(365) if sd > 0 else float("nan")
        eq = peak = dd = 0.0
        for x in daily:
            eq += x
            peak = max(peak, eq)
            dd = min(dd, eq - peak)
        dd *= 100
    wk = sum(t["net"] for t in tr if t["close_time"] >= now - timedelta(days=7))
    return dict(date=now.strftime("%Y-%m-%d"), account=label, magic=mg,
                bot=("MANUAL (not ranked)" if mg == 0 else NAMES.get(mg, f"magic {mg}")),
                trades=n, win_pct=round(100 * wins / n, 1) if n else float("nan"),
                net_usd=round(net, 2), net_pct=round(100 * net / bal, 2) if bal > 0 else float("nan"),
                sharpe=round(sharpe, 2), maxdd_pct=round(dd, 2), week_usd=round(wk, 2),
                open_usd=round(fl, 2), first_trade=(tr[0]["open_time"].strftime("%Y-%m-%d") if tr else ""),
                mature=n >= MIN_N)


def board(bots: list[dict], errors: list[str]) -> tuple[str, str]:
    ranked = [b for b in bots if b["magic"] != 0]
    key = lambda b: (b["mature"], b["sharpe"] if b["sharpe"] == b["sharpe"] else -99)  # noqa: E731
    ranked.sort(key=key, reverse=True)
    L = [f"Ranked by live Sharpe; bots with < {MIN_N} trades are listed after, too early to judge.",
         "Sharpe = daily P/L ÷ balance, annualised. Net % = of that account's balance.", ""]
    for i, b in enumerate(ranked, 1):
        tag = "" if b["mature"] else " (early)"
        sh = "n/a" if b["sharpe"] != b["sharpe"] else f"{b['sharpe']:+.2f}"
        L.append(f"{i}. {b['bot']}{tag} · {b['account']}\n"
                 f"   SR {sh} · {b['trades']} tr · win {b['win_pct']:.0f}% · net {b['net_usd']:+,.2f}"
                 f" ({b['net_pct']:+.2f}%) · DD {b['maxdd_pct']:.2f}% · 7d {b['week_usd']:+,.2f}"
                 f" · open {b['open_usd']:+,.2f}")
    man = [b for b in bots if b["magic"] == 0]
    for b in man:
        L.append(f"(manual trades on {b['account']}: {b['trades']} closed, net {b['net_usd']:+,.2f})")
    for e in errors:
        L.append(f"⚠ {e}")
    L.append(f"\nPromotion rule: KEEP in /forward-audit + ≥{MIN_N} trades + adds to the book's Sharpe.")
    return f"🏆 BOT LEADERBOARD · {datetime.now(timezone.utc):%a %d %b %Y}", "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--days", type=int, default=400)
    ap.add_argument("--ports", default=",".join(map(str, ACCOUNTS)))
    a = ap.parse_args()
    from mt5linux import MetaTrader5  # noqa: PLC0415
    bots, trades, errors = [], [], []
    for port in [int(p) for p in a.ports.split(",")]:
        label = ACCOUNTS.get(port, f"bridge {port}")
        try:
            m = MetaTrader5(host="localhost", port=port)
            if not m.initialize():
                raise RuntimeError(f"initialize failed {m.last_error()}")
            b, t, _ = account_rows(m, port, label, a.days)
            bots += b
            trades += t
        except Exception as e:                                    # noqa: BLE001
            errors.append(f"{label}: unreadable ({str(e)[:80]})")
    OUT.mkdir(parents=True, exist_ok=True)
    hist = OUT / "history.csv"
    cols = list(bots[0]) if bots else []
    if bots:
        new = not hist.exists()
        with hist.open("a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            if new:
                w.writeheader()
            w.writerows(bots)
    if trades:
        with (OUT / "trades.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(trades[0]))
            w.writeheader()
            w.writerows(sorted(trades, key=lambda t: t["close_time"]))
    subj, body = board(bots, errors)
    (OUT / "latest.txt").write_text(subj + "\n" + body + "\n")
    print(subj)
    print(body)
    if a.send:
        from scripts.v5_notify import notify  # noqa: PLC0415
        print("sent" if notify(subj, body, short=body) else "SEND FAILED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
