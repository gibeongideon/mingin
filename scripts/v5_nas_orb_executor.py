#!/usr/bin/env python3
"""NAS100 ORB EXECUTOR: the one survivor of the day-trader-skill study (V5_FINDINGS §3fd, Family A).

THE RULE: cell OR60_atr1_EOD_v0, identical to scripts/dts_engine.py::one_session, mode "live".
  * SESSION  New York 09:30-16:00 on M5 bars. Server = NY + 7h all year (memory mt5-server-clock),
             so the session is 16:30-23:00 server and bar k is stamped 16:30 + 5k minutes.
  * RANGE    the high of bars 0..11 (09:30-10:30 NY, the first 60 minutes), on BID bars.
  * ENTRY    the first COMPLETED bar k in 12..71 (closes 10:35..15:30 NY) whose close is strictly
             above the range high. Long only. Buy at market on the next run. A trigger found more
             than ONE bar late (the bot was down) is recorded as "missed" and not chased.
  * STOP     entry - 1.0 x ATR(14 session M5 bars up to and including the trigger bar; the
             session's first bar uses high-low). Attached to the order, so it lives on the server.
             If that distance is below 5bp of price the day is skipped (exit.py MIN_RISK_PCT).
  * EXIT     no target; flat at 15:55 NY = 22:55 server (the close of bar 76).
  * SIZE     0.30% of BALANCE risked on the stop. At sd 2.28R and 55% of days firing, that is
             about 8% annual vol, which matches the 9% book on this account, so book + sleeve is
             the equal-risk combination scored in data/v5_runs/dts/combine (Sharpe 1.47 -> 1.89).
  * SKIP     the US holiday early closes in v5_pdh_executor.HOLIDAYS (15:55 would be after the close).
  * KILL     no new entries once the cumulative R drawdown reaches -60R (the worst since 2010 was -44R).

Backtest (OANDA M5, Switch USTEC 0.64bp): discovery net SR +0.85, family p 0.005; holdout
2025-11-14..2026-11-13: 136 trades, mean +0.097R, net SR +0.35. This is a FORWARD TEST, not a proven edge.

SAFETY: refuses anything but a DEMO, HEDGING account and a FULL symbol; a dry run (no --execute)
writes nothing; every time is on the SERVER clock (the tick), never the host's; never calls
shutdown() on the shared bridge; one decision per session day, kept in a state file.

    python scripts/v5_nas_orb_executor.py --port 18822 --symbol USTECs              # dry run
    python scripts/v5_nas_orb_executor.py --port 18822 --symbol USTECs --execute    # trade the demo
    python scripts/v5_nas_orb_executor.py --tag switch3 --report                    # read the log
"""
from __future__ import annotations

import argparse
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from v5_pdh_executor import DONE, HOLIDAYS, Files, connect, market_moving, tick_age_s, ts  # noqa: E402

MAGIC = 360632
COMMENT = "v5-nas-orb"
OPEN_SRV = (16, 30)            # 09:30 New York
N_OR = 12                      # 60-minute range = 12 M5 bars
FIRST, LAST_ENTRY, EXIT_BAR = 12, 71, 76
STOP_ATR = 1.0
MIN_RISK_FRAC = 0.0005
RISK_FRAC = 0.003
MAX_NOTIONAL_X = 5.0           # notional cap, x balance
HARD_MAX_LOTS = 60.0
KILL_DD_R = 60.0

FIELDS = ["utc", "srv", "event", "day", "or_high", "trigger_bar", "price", "sl", "lots", "atr",
          "risk_usd", "pnl", "R", "spread", "ticket", "retcode", "note"]


# ============================================================ pure logic (unit-tested)
def session_open(srv_now: pd.Timestamp) -> pd.Timestamp:
    return srv_now.normalize() + pd.Timedelta(hours=OPEN_SRV[0], minutes=OPEN_SRV[1])


def exit_ts(srv_now: pd.Timestamp) -> pd.Timestamp:
    return session_open(srv_now) + pd.Timedelta(minutes=5 * (EXIT_BAR + 1))      # 22:55 server


def session_bars(rows, srv_now: pd.Timestamp) -> np.ndarray:
    """Today's COMPLETED session M5 bars as an (n, 4) OHLC array, bar k at open + 5k minutes.
    Stops at the first gap: a missing bar would shift every slot after it."""
    o = session_open(srv_now)
    by = {int(r[0]): (float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows}
    out = []
    for k in range(EXIT_BAR + 1):
        stamp = o + pd.Timedelta(minutes=5 * k)
        if stamp + pd.Timedelta(minutes=5) > srv_now:
            break
        key = int((stamp - pd.Timestamp(0)).total_seconds())
        if key not in by:
            break
        out.append(by[key])
    return np.array(out, float).reshape(-1, 4)


def session_atr(D: np.ndarray, k: int, n: int = 14) -> float:
    """dts_engine.session_atr: mean true range of the last 14 session bars up to k inclusive."""
    trs = []
    for i in range(max(0, k - n + 1), k + 1):
        hl = D[i, 1] - D[i, 2]
        trs.append(hl if i == 0 else max(hl, abs(D[i, 1] - D[i - 1, 3]), abs(D[i, 2] - D[i - 1, 3])))
    return float(np.mean(trs)) if len(trs) >= 3 else float("nan")


def find_trigger(D: np.ndarray) -> tuple[str, int | None, float, float]:
    """(status, k, or_high, atr). status: wait | none | trigger."""
    if len(D) <= N_OR:
        return "wait", None, (float(D[:, 1].max()) if len(D) else float("nan")), float("nan")
    oh = float(D[:N_OR, 1].max())
    for k in range(FIRST, min(LAST_ENTRY, len(D) - 1) + 1):
        if D[k, 3] > oh:
            return "trigger", k, oh, session_atr(D, k)
    return ("none" if len(D) - 1 >= LAST_ENTRY else "wait"), None, oh, float("nan")


def size_lots(balance: float, stop_dist: float, contract: float, step: float, vmin: float, vmax: float,
              price: float) -> tuple[float, str]:
    if stop_dist <= 0 or contract <= 0 or price <= 0:
        return 0.0, "bad inputs"
    budget = balance * RISK_FRAC
    lots = math.floor(budget / (stop_dist * contract) / step + 1e-9) * step
    cap = min(vmax, HARD_MAX_LOTS, math.floor(MAX_NOTIONAL_X * balance / (price * contract) / step + 1e-9) * step)
    lots = min(lots, cap)
    if lots < vmin:
        if vmin * stop_dist * contract <= 1.5 * budget:
            return round(vmin, 2), "minimum lot"
        return 0.0, f"minimum lot {vmin} would risk {vmin * stop_dist * contract:,.0f} > 1.5 x budget"
    return round(lots, 2), "risk budget"


def kill_status(rows: list[dict]) -> tuple[str | None, float]:
    Rs = [float(r["R"]) for r in rows if r.get("event") == "closed" and r.get("R") not in ("", None)]
    cum = np.concatenate([[0.0], np.cumsum(Rs)])
    dd = float((cum - np.maximum.accumulate(cum)).min())
    return (f"KILL: cumulative-R drawdown {dd:.1f}R reached -{KILL_DD_R:.0f}R" if dd <= -KILL_DD_R else None), dd


class NasFiles(Files):
    def __init__(self, tag: str):
        super().__init__(tag)
        self.log = self.log.with_name(f"nas_orb_{tag}_log.csv")
        self.state = self.state.with_name(f"nas_orb_{tag}_state.json")

    def append(self, row: dict) -> None:
        import csv  # noqa: PLC0415
        self.log.parent.mkdir(parents=True, exist_ok=True)
        new = not self.log.exists()
        with self.log.open("a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            if new:
                w.writeheader()
            w.writerow({k: row.get(k, "") for k in FIELDS})


def alert(subject: str, body: str) -> None:
    try:
        sys.path.insert(0, str(ROOT))
        from scripts.v5_notify import notify  # noqa: PLC0415
        notify(f"[nas-orb] {subject}", body + f"\n\nmagic {MAGIC}. scripts/v5_nas_orb_executor.py", subject)
    except Exception as exc:  # noqa: BLE001
        print(f"  (alert failed: {type(exc).__name__}: {exc})")


def report(rows: list[dict]) -> str:
    L = [f"NAS100 ORB executor: {len(rows)} log rows"]
    if not rows:
        return L[0] + "\n  (no log yet)"
    L.append("  events: " + ", ".join(f"{k} {v}" for k, v in pd.Series([r["event"] for r in rows]).value_counts().items()))
    R = np.array([float(r["R"]) for r in rows if r["event"] == "closed" and r.get("R")])
    if len(R):
        pnl = sum(float(r["pnl"] or 0) for r in rows if r["event"] == "closed")
        L.append(f"  closed {len(R)}: mean {R.mean():+.3f}R (sd {R.std():.2f}), wins {100 * np.mean(R > 0):.0f}%, "
                 f"cum {R.sum():+.1f}R, net ${pnl:+,.2f}   (backtest +0.21R sd 2.28, holdout +0.10R)")
    reason, dd = kill_status(rows)
    L.append(f"  worst R drawdown {dd:.1f}R; {reason or 'kill rule not tripped'}")
    return "\n".join(L)


# ============================================================ one run
class Runner:
    def __init__(self, m, a, files: NasFiles, st: dict, rows: list[dict]):
        self.m, self.a, self.f, self.st, self.rows = m, a, files, st, rows
        self.execute, self.sym = a.execute, a.symbol

    def record(self, **kw) -> None:
        kw.setdefault("utc", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        kw.setdefault("srv", str(self.srv_now))
        kw.setdefault("day", str(self.srv_now.date()))
        print("  >> " + " ".join(f"{k}={v}" for k, v in kw.items() if k not in ("utc", "srv") and v not in (None, "")))
        if self.execute:
            self.f.append(kw)
            self.rows.append({k: str(v) for k, v in kw.items()})

    def send(self, req: dict):
        req = {k: (float(v) if isinstance(v, (np.floating, float)) else int(v) if isinstance(v, np.integer) else v)
               for k, v in req.items()}
        if not self.execute:
            print(f"  (dry) would send {req}")
            return None
        r = self.m.order_send(req)
        if r is None:
            print(f"  order_send returned None: {self.m.last_error()}")
        return r

    def run(self) -> int:
        m, sym = self.m, self.sym
        ai = m.account_info()
        if ai is None:
            print("NOT LOGGED IN")
            return 2
        if int(ai.trade_mode) != 0:
            print(f"REFUSING: account {ai.login} trade_mode {ai.trade_mode} is not DEMO")
            return 1
        if int(ai.margin_mode) != 2:
            print(f"REFUSING: account {ai.login} margin_mode {ai.margin_mode} is not HEDGING")
            return 1
        m.symbol_select(sym, True)
        si, tick = m.symbol_info(sym), m.symbol_info_tick(sym)
        if si is None or tick is None:
            print(f"no symbol/quote for {sym}")
            return 1
        if int(si.trade_mode) != 4:
            print(f"REFUSING: {sym} trade_mode {si.trade_mode} is not FULL")
            return 1
        tick, moving = market_moving(m, sym, tick)
        self.srv_now = ts(tick.time)
        self.age = tick_age_s(tick)
        if not moving or not tick.ask:
            print(f"  {sym} quote static (server {self.srv_now}) -> market closed; nothing to do")
            return 0
        self.si, self.tick = si, tick
        self.fill_type = (m.ORDER_FILLING_FOK if int(si.filling_mode) & 1 else
                          m.ORDER_FILLING_IOC if int(si.filling_mode) & 2 else m.ORDER_FILLING_RETURN)
        day = str(self.srv_now.date())
        positions = [p for p in (m.positions_get(symbol=sym) or []) if int(p.magic) == MAGIC]
        print(f"account {ai.login} @ {ai.server} DEMO hedging  server {self.srv_now}  balance ${ai.balance:,.2f}")
        print(f"  {sym} bid {tick.bid} ask {tick.ask} | magic {MAGIC}: {len(positions)} position(s) | "
              f"state day {self.st.get('day')} decision {self.st.get('decision')}")
        self.reconcile({int(p.ticket) for p in positions})
        for p in positions:
            self.manage_position(p)
        if not positions and self.st.get("day") != day:
            thr = getattr(self.a, "max_stale_s", None)      # None in replays (historical ticks): guard off
            if thr is not None and self.age > float(thr):
                print(f"  STALE FEED: newest tick is {self.age:.0f}s old -> no entry decision this run (retry next run)")
                return 0
            self.decide(day, ai)
        return 0

    def reconcile(self, live: set[int]) -> None:
        """Log the close of any tracked position that is no longer open (stop hit, our exit, or outside)."""
        for t, info in list((self.st.get("tickets") or {}).items()):
            if info.get("done") or int(t) in live:
                continue
            deals = sorted(self.m.history_deals_get(position=int(t)) or [], key=lambda d: d.time_msc)
            outs = [d for d in deals if int(d.entry) in (1, 2, 3)]
            if not outs:
                info["missing_runs"] = info.get("missing_runs", 0) + 1
                if info["missing_runs"] >= 3:
                    info["done"] = True
                continue
            net = sum(float(d.profit) + float(d.swap) + float(getattr(d, "commission", 0.0)) + float(getattr(d, "fee", 0.0))
                      for d in deals)
            cmt = str(getattr(outs[-1], "comment", "") or "")
            why = "stop" if cmt.startswith("[sl") else "exit" if "nas-exit" in cmt else "stale" if "nas-stale" in cmt else "external"
            risk = float(info.get("risk_usd") or 0) or None
            self.record(event="closed", day=info.get("day"), price=round(float(outs[-1].price), 2), pnl=round(net, 2),
                        R=round(net / risk, 4) if risk else "", risk_usd=info.get("risk_usd"), ticket=t,
                        note=f"{why}: {ts(outs[-1].time)} server ({cmt})")
            if why == "external" and self.execute:
                alert("position closed from outside", f"#{t} closed by someone else ({cmt}); net {net:+.2f}")
            info["done"] = True
        cut = str((self.srv_now - pd.Timedelta(days=10)).date())
        tk = self.st.get("tickets") or {}
        for t in [t for t, i in tk.items() if i.get("done") and i.get("day", "") < cut]:
            del tk[t]

    def manage_position(self, p) -> None:
        t = str(int(p.ticket))
        opened = ts(p.time)
        act = "stale" if opened.normalize() < self.srv_now.normalize() else "exit" if self.srv_now >= exit_ts(self.srv_now) else None
        print(f"  POSITION #{t} {p.volume} @ {p.price_open} sl {p.sl} pnl {p.profit:+.2f} opened {opened} -> "
              f"{act or 'hold until 22:55 server'}")
        if not act:
            return
        rc = 0
        for attempt in range(3):
            tk = self.m.symbol_info_tick(self.sym)
            r = self.send(dict(action=self.m.TRADE_ACTION_DEAL, symbol=self.sym, volume=float(p.volume),
                               type=self.m.ORDER_TYPE_SELL, position=int(p.ticket), price=float(tk.bid), deviation=100,
                               magic=MAGIC, comment="nas-exit" if act == "exit" else "nas-stale", type_filling=self.fill_type))
            if r is None and not self.execute:
                return
            rc = int(getattr(r, "retcode", 0) or 0)
            if rc in DONE:
                self.record(event=act, price=float(getattr(r, "price", tk.bid) or tk.bid), ticket=t, retcode=rc,
                            spread=round(float(tk.ask - tk.bid), 2))
                if act == "stale":
                    alert("stale position closed", f"#{t} survived its session and was closed at {tk.bid}.")
                return
            print(f"  exit attempt {attempt + 1} failed: retcode {rc} {getattr(r, 'comment', '')}")
        self.record(event="exit_failed", ticket=t, retcode=rc, note="3 attempts; the next run retries")
        alert("EXIT FAILED", f"#{t} could not be closed (retcode {rc}). Next run retries; check the account.")

    def close_day(self, day: str, decision: str, why: str, **kw) -> None:
        self.record(event=decision, note=why, **kw)
        if self.execute:
            self.st.update(day=day, decision=decision, why=why, at=str(self.srv_now))
            self.f.save(self.st)

    def decide(self, day: str, ai) -> None:
        m, sym = self.m, self.sym
        if day in HOLIDAYS:
            return self.close_day(day, "skip", "US holiday early close / closure")
        if self.srv_now < session_open(self.srv_now) + pd.Timedelta(minutes=5 * (N_OR + 1)):
            print(f"  waiting: range builds 16:30-17:30 server, first possible trigger closes 17:35 (now {self.srv_now.time()})")
            return
        r = m.copy_rates_from_pos(sym, 5, 0, 200)                 # TIMEFRAME_M5 = 5; numpy array, never `r or []`
        D = session_bars([] if r is None else r, self.srv_now)
        status, k, oh, atr = find_trigger(D)
        last = len(D) - 1
        print(f"  session bars complete {len(D)}  OR high {oh}  status {status} k {k}  ATR {atr}")
        if status == "wait":
            if self.srv_now >= exit_ts(self.srv_now):
                return self.close_day(day, "none", f"past 22:55 server with only {len(D)} complete bars", or_high=oh)
            return
        if status == "none":
            return self.close_day(day, "none", "no close above the range by 15:30 NY", or_high=oh)
        if k < last - 1:
            return self.close_day(day, "missed", f"trigger bar {k} closed {last - k} bars ago; not chased",
                                  or_high=oh, trigger_bar=k)
        halted, dd = kill_status(self.rows)
        if halted and getattr(self.a, "no_kill", False):
            print(f"  (kill rule would trip: {halted}; --no-kill -> entering anyway)")
            halted = None
        if halted:
            if self.execute and not self.st.get("kill_alerted"):
                alert("KILL RULE: no new entries", halted)
                self.st["kill_alerted"] = True
            return self.close_day(day, "halt", halted, or_high=oh, trigger_bar=k)
        t2 = m.symbol_info_tick(sym)
        ask = float(t2.ask)
        stop_dist = STOP_ATR * atr
        if not np.isfinite(stop_dist) or stop_dist < MIN_RISK_FRAC * ask:
            return self.close_day(day, "skip", f"stop distance {stop_dist:.1f} < 5bp of price", or_high=oh, trigger_bar=k)
        lots, how = size_lots(float(ai.balance), stop_dist, float(self.si.trade_contract_size), float(self.si.volume_step),
                              float(self.si.volume_min), float(self.si.volume_max), ask)
        if lots <= 0:
            return self.close_day(day, "skip", f"size: {how}", or_high=oh, trigger_bar=k)
        risk_usd = round(lots * float(self.si.trade_contract_size) * stop_dist, 2)
        digits = int(self.si.digits)
        sl = round(ask - stop_dist, digits)
        print(f"  ENTER: bar {k} close {D[k, 3]} > OR high {oh}; buy {lots} lots ({how}) at ~{ask}, sl {sl} "
              f"(1 ATR = {stop_dist:.1f}), risk ${risk_usd:,.2f} = {100 * risk_usd / float(ai.balance):.2f}% of balance")
        r = self.send(dict(action=m.TRADE_ACTION_DEAL, symbol=sym, volume=lots, type=m.ORDER_TYPE_BUY, price=ask,
                           sl=sl, tp=0.0, deviation=50, magic=MAGIC, comment=COMMENT, type_filling=self.fill_type))
        if r is None and not self.execute:
            return
        rc = int(getattr(r, "retcode", 0) or 0)
        ok = rc in DONE
        ticket = int(getattr(r, "order", 0) or 0) if r is not None else 0
        fill = float(getattr(r, "price", ask) or ask) if r is not None else ask
        self.record(event="enter" if ok else "enter_failed", or_high=oh, trigger_bar=k, price=fill, sl=sl, lots=lots,
                    atr=round(atr, 2), risk_usd=risk_usd, spread=round(float(t2.ask - t2.bid), 2), ticket=ticket or "",
                    retcode=rc or "", note="" if ok else str(getattr(r, "comment", "")))
        if ok:
            self.st.setdefault("tickets", {})[str(ticket)] = dict(day=day, price=fill, sl=sl, lots=lots, risk_usd=risk_usd)
            self.st.update(day=day, decision="entered", at=str(self.srv_now))
        else:
            n = (self.st.get("fails") or {}).get(day, 0) + 1
            self.st["fails"] = {day: n}
            if n >= 3:
                self.st.update(day=day, decision="enter_failed")
        self.f.save(self.st)


def main() -> int:
    global MAGIC, RISK_FRAC, MAX_NOTIONAL_X
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=18822)
    ap.add_argument("--symbol", default="USTECs")
    ap.add_argument("--magic", type=int, default=MAGIC)
    ap.add_argument("--tag", default="switch3")
    ap.add_argument("--execute", action="store_true", help="send orders and write state/log")
    ap.add_argument("--no-kill", action="store_true",
                    help="monitoring account: report a tripped kill rule but do NOT block entries (2026-12-09, 40080430)")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--max-stale-s", type=float, default=10.0, help="no entry while the newest tick is older than this")
    ap.add_argument("--risk", type=float, default=RISK_FRAC,
                    help=f"balance fraction risked per trade (default {RISK_FRAC}; FundingPips plan 0.002)")
    ap.add_argument("--max-notional-x", type=float, default=MAX_NOTIONAL_X,
                    help=f"notional cap as x balance (default {MAX_NOTIONAL_X}; FundingPips plan 2.5 for 1:5 index margin)")
    a = ap.parse_args()
    MAGIC, RISK_FRAC, MAX_NOTIONAL_X = a.magic, a.risk, a.max_notional_x
    files = NasFiles(a.tag)
    if a.report:
        print(report(files.rows()))
        return 0
    st, rows = files.load(), files.rows()
    m = connect(a.port)                         # NEVER m.shutdown(): the bridge is shared
    runner = Runner(m, a, files, st, rows)
    try:
        return runner.run()
    finally:
        if a.execute:
            files.save(runner.st)
        else:
            print("  (dry run: nothing sent, no state or log written)")


if __name__ == "__main__":
    raise SystemExit(main())
