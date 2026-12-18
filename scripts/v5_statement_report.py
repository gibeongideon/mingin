#!/usr/bin/env python3
"""Weekly MT5 ACCOUNT STATEMENT image (statement-analyzer style) -> Telegram (user 2026-12-18).

Reads the account's full deal history + open positions through the bridge in ONE server-side call
(never mt5.shutdown(): bridges are shared), computes the statement metrics, renders a dark PNG and
sends it as a Telegram photo with a short caption. Read-only: sends no orders.

Metrics (closed trades = every OUT deal; entry commission is pro-rated onto its exits):
  net profit, gross win/loss, return on initial deposit, equity return incl. open P&L, profit factor,
  daily Sharpe (calendar days, x sqrt(252)), max drawdown of the closed-trade balance curve,
  recovery factor, win rate, expectancy, payoff, avg win/loss, max win/loss streaks, long/short split,
  per-strategy (magic) split, open positions, week-on-week equity change (state file), and a
  500-run Monte Carlo (trade P&L resampled with replacement).

    python scripts/v5_statement_report.py --port 18822 --tag switch3 --title "Switch Book" --send
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".pylib_report"))
sys.path.insert(0, str(ROOT / "scripts"))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
plt.rcParams["text.parse_math"] = False   # "$" in money strings is not mathtext
from matplotlib.patches import FancyBboxPatch  # noqa: E402

NAMES = {360629: "Book XAU+BTC", 360632: "NAS100 ORB", 360645: "Gold reversal 16:00 NY", 0: "Manual"}
BG, CARD, EDGE, TXT, MUTED = "#15171c", "#1d2026", "#2c3038", "#e8eaed", "#8a919c"
GREEN, RED, BLUE, AMBER = "#22c55e", "#ef4444", "#6d7cff", "#f5b041"

SERVER_CODE = '''
def _statement_json():
    import MetaTrader5 as M, datetime as dt, json
    d = M.history_deals_get(dt.datetime(2000, 1, 1), dt.datetime.now() + dt.timedelta(days=2)) or ()
    p = M.positions_get() or ()
    a = M.account_info()
    return json.dumps(dict(deals=[x._asdict() for x in d], positions=[x._asdict() for x in p],
                           account=a._asdict() if a else None))
'''


def pull(port: int) -> dict:
    from mt5linux import MetaTrader5  # noqa: PLC0415
    m = MetaTrader5(host="localhost", port=port)
    if not m.initialize():
        raise SystemExit(f"initialize failed {m.last_error()}")
    conn = m._MetaTrader5__conn
    conn.execute(SERVER_CODE)
    return json.loads(conn.eval("_statement_json()"))


def trades_from(deals: list[dict]) -> tuple[pd.DataFrame, float, float]:
    D = pd.DataFrame(deals)
    dep = D[D.type == 2]
    initial = float(dep.profit.iloc[0]) if len(dep) else 0.0
    other_cash = float(dep.profit.iloc[1:].sum()) if len(dep) > 1 else 0.0
    T = D[D.type.isin([0, 1])].copy()
    ent = T[T.entry == 0].groupby("position_id").agg(e_type=("type", "first"), e_vol=("volume", "sum"),
                                                      e_comm=("commission", "sum"), e_fee=("fee", "sum"),
                                                      e_price=("price", "first"), e_time=("time", "first"))
    out = T[T.entry.isin([1, 2, 3])].join(ent, on="position_id")
    share = (out.volume / out.e_vol).fillna(1.0).clip(upper=1.0)
    out["net"] = out.profit + out.swap + out.commission + out.fee + (out.e_comm.fillna(0) + out.e_fee.fillna(0)) * share
    out["side"] = np.where(out.e_type == 0, "LONG", "SHORT")
    out["t"] = pd.to_datetime(out.time, unit="s")           # server time
    out["strategy"] = out.magic.map(lambda k: NAMES.get(int(k), f"magic {int(k)}"))
    return out.sort_values("time").reset_index(drop=True), initial, other_cash


def streaks(x: np.ndarray) -> tuple[int, int, float, float]:
    bw = bl = cw = cl = 0
    sw = sl = csw = csl = 0.0
    for v in x:
        if v > 0:
            cw, csw, cl, csl = cw + 1, csw + v, 0, 0.0
        else:
            cl, csl, cw, csw = cl + 1, csl + v, 0, 0.0
        if cw > bw:
            bw, sw = cw, csw
        if cl > bl:
            bl, sl = cl, csl
    return bw, bl, sw, sl


def metrics(tr: pd.DataFrame, initial: float, acct: dict) -> dict:
    x = tr.net.to_numpy()
    win, loss = x[x > 0], x[x <= 0]
    bal = initial + np.cumsum(x)
    peak = np.maximum.accumulate(np.r_[initial, bal])[1:]
    dd_usd = (bal - peak).min() if len(bal) else 0.0
    dd_pct = ((bal - peak) / peak).min() if len(bal) else 0.0
    start = pd.to_datetime(acct["first_time"], unit="s").normalize()
    days = pd.date_range(start, pd.Timestamp(acct["server_now"]).normalize(), freq="D")
    daily = tr.groupby(tr.t.dt.normalize()).net.sum().reindex(days, fill_value=0.0) / initial
    sharpe = daily.mean() / daily.std() * np.sqrt(252) if daily.std() > 0 else float("nan")
    bw, bl, sw, sl = streaks(x)
    gw, gl = win.sum(), loss.sum()
    return dict(n=len(x), net=x.sum(), gross_w=gw, gross_l=gl, ret=x.sum() / initial if initial else 0.0,
                pf=gw / -gl if gl < 0 else float("inf") if gw > 0 else float("nan"), sharpe=sharpe,
                dd_usd=dd_usd, dd_pct=dd_pct, rf=x.sum() / -dd_usd if dd_usd < 0 else float("nan"),
                wr=len(win) / len(x) if len(x) else 0.0, nw=len(win), nl=len(loss),
                exp=x.mean() if len(x) else 0.0, avg_w=win.mean() if len(win) else 0.0,
                avg_l=loss.mean() if len(loss) else 0.0,
                payoff=(win.mean() / -loss.mean()) if len(win) and len(loss) else float("nan"),
                bw=bw, bl=bl, sw=sw, sl=sl, days=len(days), bal=bal)


def monte_carlo(x: np.ndarray, initial: float, runs: int = 500, seed: int = 7) -> dict:
    if len(x) == 0:
        return {}
    rng = np.random.default_rng(seed)
    S = rng.choice(x, size=(runs, len(x)), replace=True)
    eq = initial + np.cumsum(S, axis=1)
    pk = np.maximum.accumulate(np.c_[np.full(runs, initial), eq], axis=1)[:, 1:]
    dd = ((eq - pk) / pk).min(axis=1)
    fin = S.sum(axis=1)
    return dict(p5=np.percentile(fin, 5), p50=np.median(fin), p95=np.percentile(fin, 95),
                ploss=(fin < 0).mean(), dd50=np.median(dd), dd95=np.percentile(dd, 5))


def money(v: float, sign: bool = True) -> str:
    s = f"${abs(v):,.2f}"
    return (("+" if v >= 0 else "-") + s) if sign else (("-" if v < 0 else "") + s)


def card(fig, x, y, w, h, label, value, sub, color=TXT):
    ax = fig.add_axes([x, y, w, h]); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.01, 0.03), 0.98, 0.94, boxstyle="round,pad=0,rounding_size=0.06",
                                fc=CARD, ec=EDGE, lw=1.2, transform=ax.transAxes))
    ax.text(0.07, 0.78, label, color=MUTED, fontsize=10, family="monospace", transform=ax.transAxes)
    ax.text(0.07, 0.43, value, color=color, fontsize=21, weight="bold", transform=ax.transAxes)
    ax.text(0.07, 0.15, sub, color=MUTED, fontsize=9.5, family="monospace", transform=ax.transAxes)


def render(tr, M, mc, acct, pos, title, week, path):
    fig = plt.figure(figsize=(13, 17.5), dpi=110, facecolor=BG)
    W = 0.92; X0 = 0.04
    # header
    ax = fig.add_axes([X0, 0.925, W, 0.06]); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 0.02), 1, 0.96, boxstyle="round,pad=0,rounding_size=0.05",
                                fc=CARD, ec=EDGE, lw=1.2, transform=ax.transAxes))
    ax.text(0.02, 0.58, " MT5 ACCOUNT STATEMENT ", color=BLUE, fontsize=10, family="monospace", weight="bold",
            transform=ax.transAxes, bbox=dict(fc=BG, ec=BLUE, boxstyle="round,pad=0.3"))
    ax.text(0.25, 0.60, f"{title}  ·  {acct['mask']}", color=TXT, fontsize=15, weight="bold", transform=ax.transAxes)
    ax.text(0.25, 0.22, f"{acct['start']} → {acct['now']}  ·  {M['n']} closed trades  ·  {acct['currency']}  ·  "
            f"{acct['broker']}", color=MUTED, fontsize=10.5, family="monospace", transform=ax.transAxes)
    # cards
    cw, ch, gap = (W - 3 * 0.012) / 4, 0.085, 0.012
    y1, y2 = 0.83, 0.735
    g = lambda v: GREEN if v >= 0 else RED  # noqa: E731
    pf = "∞" if M["pf"] == float("inf") else f"{M['pf']:.2f}"
    sh = "n/a" if not np.isfinite(M["sharpe"]) else f"{M['sharpe']:.2f}"
    rf = "n/a" if not np.isfinite(M["rf"]) else f"{M['rf']:.2f}"
    cards1 = [("NET PROFIT (CLOSED)", money(M["net"]), f"Gross: {money(M['gross_w'])} / {money(M['gross_l'])}", g(M["net"])),
              ("TOTAL RETURN (EQUITY)", f"{acct['eq_ret']:+.2%}", f"Equity: {money(acct['equity'], False)}", g(acct["eq_ret"])),
              ("PROFIT FACTOR", pf, f"Sharpe: {sh}  ({M['days']}d)", GREEN if M["pf"] >= 1 else RED),
              ("MAX DRAWDOWN (CLOSED)", f"{M['dd_pct']:.2%}", f"{money(M['dd_usd'], False)} · RF {rf}", TXT)]
    payoff = "n/a" if not np.isfinite(M["payoff"]) else f"{M['payoff']:.2f}R"
    cards2 = [("WIN RATE", f"{M['wr']:.1%}", f"{M['nw']}W / {M['nl']}L", GREEN if M["wr"] >= 0.5 else AMBER),
              ("EXPECTANCY / TRADE", money(M["exp"]), f"Payoff: {payoff}", g(M["exp"])),
              ("AVG WIN", money(M["avg_w"], False), f"Avg loss: {money(M['avg_l'], False)}", TXT),
              ("MAX STREAKS", f"{M['bw']}W / {M['bl']}L", f"{money(M['sw'])} / {money(M['sl'])}", TXT)]
    for i, c in enumerate(cards1):
        card(fig, X0 + i * (cw + gap), y1, cw, ch, *c)
    for i, c in enumerate(cards2):
        card(fig, X0 + i * (cw + gap), y2, cw, ch, *c)
    # long / short
    for i, side in enumerate(("LONG", "SHORT")):
        s = tr[tr.side == side]
        ax = fig.add_axes([X0 + i * (W / 2 + 0.006), 0.685, W / 2 - 0.006, 0.04]); ax.axis("off")
        ax.add_patch(FancyBboxPatch((0, 0.05), 1, 0.9, boxstyle="round,pad=0,rounding_size=0.12",
                                    fc=CARD, ec=EDGE, lw=1.2, transform=ax.transAxes))
        col = GREEN if side == "LONG" else RED
        ax.text(0.03, 0.40, f" {side} ({'BUY' if side == 'LONG' else 'SELL'}) ", color=col, fontsize=10, weight="bold",
                family="monospace", transform=ax.transAxes, bbox=dict(fc=BG, ec=col, boxstyle="round,pad=0.25"))
        wr = (s.net > 0).mean() if len(s) else 0.0
        ax.text(0.28, 0.40, f"{len(s)} trades · {wr:.1%} WR", color=TXT, fontsize=11.5, family="monospace", transform=ax.transAxes)
        ax.text(0.97, 0.40, money(s.net.sum()), color=g(s.net.sum()), fontsize=13, weight="bold", ha="right",
                transform=ax.transAxes)
    # balance curve + underwater
    ax = fig.add_axes([X0 + 0.04, 0.47, W - 0.06, 0.18], facecolor=CARD)
    bal = np.r_[acct["initial"], M["bal"]] if M["n"] else np.array([acct["initial"]])
    tt = [pd.Timestamp(acct["start"])] + list(tr.t) if M["n"] else [pd.Timestamp(acct["start"])]
    ax.step(tt, bal, where="post", color=BLUE, lw=2.2, label="Closed-trade balance")
    ax.scatter([pd.Timestamp(acct["now"])], [acct["equity"]], color=AMBER, s=60, zorder=5, label="Equity now (incl. open)")
    ax.axhline(acct["initial"], color=MUTED, lw=0.8, ls="--")
    ax.set_title("Balance Curve & Drawdown", color=TXT, loc="left", fontsize=13, weight="bold", pad=10)
    ax.legend(facecolor=CARD, edgecolor=EDGE, labelcolor=TXT, fontsize=9, loc="upper left")
    ax2 = fig.add_axes([X0 + 0.04, 0.405, W - 0.06, 0.06], facecolor=CARD, sharex=ax)
    pk = np.maximum.accumulate(bal)
    ax2.fill_between(tt, (bal - pk) / pk * 100, 0, step="post", color=RED, alpha=0.45)
    ax2.set_ylabel("DD %", color=MUTED, fontsize=9)
    for a in (ax, ax2):
        a.tick_params(colors=MUTED, labelsize=9)
        for sp in a.spines.values():
            sp.set_color(EDGE)
        a.grid(color=EDGE, lw=0.6)
    plt.setp(ax.get_xticklabels(), visible=False)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    # tables: strategies, open positions, monte carlo, week
    ax = fig.add_axes([X0, 0.13, W, 0.245]); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0,rounding_size=0.02",
                                fc=CARD, ec=EDGE, lw=1.2, transform=ax.transAxes))
    y = 0.94
    ax.text(0.025, y, "By strategy", color=TXT, fontsize=13, weight="bold", transform=ax.transAxes); y -= 0.085
    ax.text(0.025, y, f"{'strategy':32s}{'trades':>8s}{'win%':>8s}{'closed P/L':>14s}{'open P/L':>13s}",
            color=MUTED, fontsize=10.5, family="monospace", transform=ax.transAxes); y -= 0.065
    mags = sorted(set(tr.magic.astype(int)) | {int(p["magic"]) for p in pos})
    for mg in mags:
        s = tr[tr.magic == mg]
        op = sum(float(p["profit"]) + float(p["swap"]) for p in pos if int(p["magic"]) == mg)
        line = (f"{NAMES.get(mg, f'magic {mg}')[:31]:32s}{len(s):8d}{((s.net > 0).mean() if len(s) else 0):8.0%}"
                f"{money(s.net.sum()):>14s}{money(op):>13s}")
        ax.text(0.025, y, line, color=TXT, fontsize=10.5, family="monospace", transform=ax.transAxes); y -= 0.06
    y -= 0.03
    ax.text(0.025, y, f"Open positions ({len(pos)})", color=TXT, fontsize=13, weight="bold", transform=ax.transAxes); y -= 0.08
    for p in sorted(pos, key=lambda p: p["time"])[:8]:
        side = "BUY " if int(p["type"]) == 0 else "SELL"
        line = (f"{p['symbol']:10s}{side} {p['volume']:6.2f} @ {p['price_open']:>10,.2f}  "
                f"since {datetime.fromtimestamp(int(p['time']), timezone.utc):%Y-%m-%d}  "
                f"{money(float(p['profit']) + float(p['swap'])):>12s}")
        ax.text(0.025, y, line, color=TXT, fontsize=10.5, family="monospace", transform=ax.transAxes); y -= 0.058
    # right column: week + monte carlo
    yr = 0.94
    ax.text(0.62, yr, "This week", color=TXT, fontsize=13, weight="bold", transform=ax.transAxes); yr -= 0.085
    for k, v in week:
        ax.text(0.62, yr, f"{k:18s}{v:>16s}", color=TXT, fontsize=10.5, family="monospace", transform=ax.transAxes); yr -= 0.06
    yr -= 0.04
    ax.text(0.62, yr, "Monte Carlo (500 runs)", color=TXT, fontsize=13, weight="bold", transform=ax.transAxes); yr -= 0.085
    if mc:
        rows = [("final P/L p5", money(mc["p5"])), ("final P/L median", money(mc["p50"])),
                ("final P/L p95", money(mc["p95"])), ("P(net loss)", f"{mc['ploss']:.0%}"),
                ("max DD median", f"{mc['dd50']:.2%}"), ("max DD worst 5%", f"{mc['dd95']:.2%}")]
        for k, v in rows:
            ax.text(0.62, yr, f"{k:18s}{v:>16s}", color=TXT, fontsize=10.5, family="monospace", transform=ax.transAxes); yr -= 0.06
        if M["n"] < 30:
            ax.text(0.62, yr - 0.01, f"only {M['n']} trades: indicative, not significant", color=AMBER, fontsize=9.5,
                    family="monospace", transform=ax.transAxes)
    ax.text(0.025, 0.025, f"Generated {acct['gen']} · closed trades = exit deals incl. swap/commission · "
            f"Sharpe on daily closed P/L · {acct['type_note']}", color=MUTED, fontsize=8.5, transform=ax.transAxes)
    fig.savefig(path, facecolor=BG, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)


def tg_photo(path: Path, caption: str) -> tuple[int, str]:
    from v5_notify import env  # noqa: PLC0415
    e = env()
    tok, chat = e.get("TELEGRAM_TOKEN"), e.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        return 0, "no TELEGRAM_TOKEN/CHAT_ID"
    b = uuid.uuid4().hex
    body = io.BytesIO()
    for k, v in (("chat_id", chat), ("caption", caption[:1000])):
        body.write(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    body.write(f"--{b}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{path.name}\"\r\n"
               f"Content-Type: image/png\r\n\r\n".encode())
    body.write(path.read_bytes())
    body.write(f"\r\n--{b}--\r\n".encode())
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body.getvalue(),
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode()[:200]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()[:300]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18822)
    ap.add_argument("--tag", default="switch3")
    ap.add_argument("--title", default="Switch Book · XAU+BTC trend + NAS100 ORB")
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()

    data = pull(a.port)
    A = data["account"]
    tr, initial, other_cash = trades_from(data["deals"])
    pos = data["positions"]
    srv_now = max([int(d["time"]) for d in data["deals"]] + [int(p["time_update"]) for p in pos] +
                  [int((datetime.now(timezone.utc) + timedelta(hours=2)).timestamp())])
    first = min(int(d["time"]) for d in data["deals"])
    acct = dict(first_time=first, server_now=datetime.fromtimestamp(srv_now, timezone.utc).replace(tzinfo=None),
                initial=initial, equity=float(A["equity"]), currency=A["currency"],
                eq_ret=(float(A["equity"]) - initial - other_cash) / initial if initial else 0.0,
                mask="****" + str(A["login"])[-4:], broker=A["company"].split(" ")[0] + " · MT5",
                start=f"{datetime.fromtimestamp(first, timezone.utc):%Y-%m-%d}",
                now=f"{datetime.fromtimestamp(srv_now, timezone.utc):%Y-%m-%d}",
                gen=f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC",
                type_note="demo account" if int(A["trade_mode"]) == 0 else "live account")
    M = metrics(tr, initial, acct)
    mc = monte_carlo(tr.net.to_numpy(), initial)

    sp = ROOT / f"data/v5_runs/statement_{a.tag}_state.json"
    st = json.loads(sp.read_text()) if sp.exists() else {}
    prev_eq = st.get("equity")
    wk_from = (datetime.now(timezone.utc) - timedelta(days=7)).timestamp()
    wk = tr[tr.time >= wk_from]
    week = [("closed trades", str(len(wk))), ("closed P/L", money(wk.net.sum())),
            ("equity now", money(acct["equity"], False)),
            ("equity vs last wk", money(acct["equity"] - prev_eq) if prev_eq else "first report"),
            ("open P/L", money(float(A["equity"]) - float(A["balance"])))]

    out = ROOT / f"data/v5_runs/statement_{a.tag}_{datetime.now(timezone.utc):%Y%m%d}.png"
    render(tr, M, mc, acct, pos, a.title, week, out)
    print(f"wrote {out}  trades {M['n']} net {M['net']:+.2f} equity {acct['equity']:,.2f}")
    if a.send:
        pf_s = "∞" if M["pf"] == float("inf") else f"{M['pf']:.2f}"
        cap = (f"📊 #Report\n📊 Weekly statement · {a.title} {acct['mask']}\n"
               f"Equity {money(acct['equity'], False)} ({acct['eq_ret']:+.2%} since {acct['start']}) · "
               f"closed {money(M['net'])} on {M['n']} trades · PF {pf_s}"
               f" · max DD {M['dd_pct']:.2%}\nThis week: {len(wk)} closed, {money(wk.net.sum())}")
        code, resp = tg_photo(out, cap)
        print("telegram", code, resp[:120])
        if 200 <= code < 300:
            st.update(equity=acct["equity"], sent_utc=datetime.now(timezone.utc).isoformat())
            sp.write_text(json.dumps(st, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
