#!/usr/bin/env python3
"""GOLD SCALP BOT (demo) — the §3fc ML momentary-direction detector, LONG ONLY.
Pre-registered forward test: data/v5_runs/scalp_detector/PREREG.md (+ data/v5_runs/scalp_bot/PREREG.md).

Every minute, on the broker's own M1 feed (closed bars only):
  * A = ATR14 of completed 15-minute bars; features = the research feature set (copied verbatim from
    scripts/v5_scalp_detector.ml_features; tests/test_v5_scalp_executor.py asserts they are identical);
  * p = P(long TP 1A before SL 1A) from the HistGB model trained on OANDA 2009-2025 (train on the VPS:
    `python scripts/v5_scalp_executor.py --train`);
  * FIRE when p crosses above 0.60 (previous closed bar <= 0.60) and no position is open under the magic;
  * market BUY, TP = fill + 2A, SL = fill - 4A, both server-side; close after 240 minutes.
Size: --risk (default 1.0%) of equity at the SL distance, capped at --max-lots and 5x equity notional.
Kill rules (no new entries; open trade keeps its server-side TP/SL and the 240-min exit):
  mean entry slippage vs the signal bar's close > 3bp over the last 40 fills, or cumulative -30R.
Never calls mt5.shutdown() (shared bridge). Dry run unless --execute.

    python scripts/v5_scalp_executor.py --port 18815 --symbol XAUUSDs --magic 360626 --tag switch [--execute]
    python scripts/v5_scalp_executor.py --report --tag switch
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BOT = ROOT / "data" / "v5_runs" / "scalp_bot"
MODEL = BOT / "model.joblib"
TA, TB, HOLD_MIN, P_ON = 2.0, 4.0, 240, 0.60
KILL_SLIP_BP, KILL_SLIP_N, KILL_R = 3.0, 40, -30.0
FIELDS = ["utc", "srv", "event", "ticket", "p", "a", "signal_close", "price", "slip_bp", "sl", "tp", "lots", "pnl", "R", "note"]


# --------------------------------------------------------------------------- features (verbatim)
def atr15(d: pd.DataFrame) -> np.ndarray:
    g = d.resample("15min", label="left", closed="left")
    b = pd.DataFrame(dict(h=g.high.max(), l=g.low.min(), c=g.close.last())).dropna()
    tr = pd.concat([b.h - b.l, (b.h - b.c.shift()).abs(), (b.l - b.c.shift()).abs()], axis=1).max(axis=1)
    a = tr.rolling(14).mean().shift(1)
    return a.reindex(d.index, method="ffill").to_numpy()


def ml_features(d: pd.DataFrame, bm: int, a: np.ndarray) -> np.ndarray:
    c, h, l = d.close, d.high, d.low
    sd1 = c.pct_change().rolling(max(10, 1440 // bm)).std().shift(1)
    F = pd.DataFrame(index=d.index)
    for m in (1, 5, 15, 60):
        k = max(1, m // bm)
        F[f"r{m}"] = (c / c.shift(k) - 1) / (sd1 * np.sqrt(k))
    n60 = max(1, 60 // bm)
    hi, lo = h.rolling(n60).max(), l.rolling(n60).min()
    F["pos60"] = (c - lo) / (hi - lo).replace(0, np.nan)
    key = (d.index + pd.Timedelta(hours=7)).normalize()
    pdh = pd.Series(h.groupby(key).max().shift(1).reindex(key).to_numpy(), index=d.index)
    pdl = pd.Series(l.groupby(key).min().shift(1).reindex(key).to_numpy(), index=d.index)
    F["d_pdh"], F["d_pdl"] = (c - pdh) / a, (c - pdl) / a
    mins = d.index.hour * 60 + d.index.minute
    F["tsin"], F["tcos"] = np.sin(2 * np.pi * mins / 1440), np.cos(2 * np.pi * mins / 1440)
    F["vratio"] = c.pct_change().rolling(max(2, 60 // bm)).std() / sd1
    return F.replace([np.inf, -np.inf], np.nan).to_numpy()


FEAT_NAMES = ["r1", "r5", "r15", "r60", "pos60", "d_pdh", "d_pdl", "tsin", "tcos", "vratio"]
PSI_WARN, PSI_DRIFT = 0.10, 0.20


# --------------------------------------------------------------------------- drift (PSI, ml4t/skills)
def psi(ref: np.ndarray, cur: np.ndarray, n_bins: int = 10) -> float:
    """Population Stability Index of `cur` against `ref` (reference-decile bins, open outer edges)."""
    ref, cur = ref[np.isfinite(ref)], cur[np.isfinite(cur)]
    if len(ref) < 100 or len(cur) < 100:
        return float("nan")
    edges = np.unique(np.percentile(ref, np.linspace(0, 100, n_bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    rp = np.clip(np.histogram(ref, edges)[0] / len(ref), 1e-4, None)
    cp = np.clip(np.histogram(cur, edges)[0] / len(cur), 1e-4, None)
    return float(np.sum((cp - rp) * np.log(cp / rp)))


def drift_table(ref: np.ndarray, cur: np.ndarray, names=FEAT_NAMES) -> tuple[str, int]:
    """Per-feature PSI lines and the number of features at or above PSI_DRIFT."""
    out, bad = [], 0
    for j, n in enumerate(names):
        v = psi(ref[:, j], cur[:, j])
        flag = "DRIFT" if v >= PSI_DRIFT else ("watch" if v >= PSI_WARN else "ok")
        bad += v >= PSI_DRIFT
        out.append(f"  {n:<7} PSI {v:6.3f}  {flag}")
    return "\n".join(out), int(bad)


def drift(a) -> int:
    """Read-only: live feature + prediction distribution of the last N closed M1 bars vs the training set."""
    import joblib  # noqa: PLC0415
    z = np.load(BOT / "train_xy.npz")
    rng = np.random.default_rng(0)
    ref = z["X"].astype(float)
    ref = ref[rng.choice(len(ref), min(200_000, len(ref)), replace=False)]
    m = connect(a.port)
    r = m.copy_rates_from_pos(a.symbol, m.TIMEFRAME_M1, 1, a.drift_bars)
    if r is None or len(r) < 3000:
        print(f"only {0 if r is None else len(r)} M1 bars"); return 1
    d = pd.DataFrame(r)
    d.index = pd.to_datetime(d["time"], unit="s") - pd.Timedelta(hours=7)
    d = d[["open", "high", "low", "close"]].astype(float)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    cur = ml_features(d, 1, atr15(d))
    cur = cur[np.isfinite(cur).all(axis=1)]
    tab, bad = drift_table(ref, cur)
    clf = joblib.load(model_path(a))["clf"]
    pr, pc = clf.predict_proba(ref[np.isfinite(ref).all(axis=1)])[:, 1], clf.predict_proba(cur)[:, 1]
    print(f"scalp drift: {len(cur):,} live M1 bars {d.index[0]:%Y-%m-%d}..{d.index[-1]:%Y-%m-%d} (NY) vs {len(ref):,} training rows")
    print(tab)
    print(f"  p(model) PSI {psi(pr, pc):6.3f} | share p>={P_ON}: live {100 * (pc >= P_ON).mean():.2f}% vs train {100 * (pr >= P_ON).mean():.2f}%")
    print(f"VERDICT: {bad} feature(s) PSI>={PSI_DRIFT} -> " + ("RETRAIN / REVIEW" if bad >= 3 else "watch" if bad else "stable"))
    return 0


# --------------------------------------------------------------------------- model
def model_path(a) -> Path:
    """Gold M1 = the original model; basket (--tf M5) = one model per symbol (§3fq)."""
    return MODEL if getattr(a, "tf", "M1") == "M1" else BOT / f"model_m5_{a.symbol}.joblib"


def train(a=None) -> None:
    import joblib  # noqa: PLC0415
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: PLC0415
    basket = a is not None and a.tf == "M5"
    z = np.load(BOT / (f"train_xy_m5_{a.symbol}.npz" if basket else "train_xy.npz"))
    clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_depth=4, random_state=0)
    clf.fit(z["X"].astype(float), z["y"])
    joblib.dump(dict(clf=clf, meta=dict(rows=int(len(z["y"])), trained_utc=datetime.now(timezone.utc).isoformat(),
                                         source=(f"OANDA {a.symbol} M5 2005-2025-11-13 every 5th row" if basket else
                                                 "OANDA XAUUSD M1 2009-2025 every 5th row") + ", label long TP1A<SL1A")),
                out := (model_path(a) if basket else MODEL))
    print(f"trained on {len(z['y']):,} rows -> {out}")


# --------------------------------------------------------------------------- files / state
class Files:
    def __init__(self, tag: str):
        self.log = BOT / f"scalp_{tag}_log.csv"
        self.state = BOT / f"scalp_{tag}_state.json"

    def rows(self) -> list[dict]:
        if not self.log.exists():
            return []
        with self.log.open(newline="") as fh:
            return list(csv.DictReader(fh))

    def load(self) -> dict:
        try:
            return json.loads(self.state.read_text())
        except Exception:
            return {}

    def save(self, st: dict) -> None:
        tmp = self.state.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=2, default=str))
        tmp.replace(self.state)

    def append(self, row: dict) -> None:
        new = not self.log.exists()
        with self.log.open("a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            if new:
                w.writeheader()
            w.writerow({k: row.get(k, "") for k in FIELDS})


def kill_status(rows: list[dict]) -> str | None:
    fills = [float(r["slip_bp"]) for r in rows if r.get("event") == "fill" and r.get("slip_bp") not in ("", None)]
    if len(fills) >= KILL_SLIP_N and np.mean(fills[-KILL_SLIP_N:]) > KILL_SLIP_BP:
        return f"mean entry slippage {np.mean(fills[-KILL_SLIP_N:]):.2f}bp over the last {KILL_SLIP_N} fills > {KILL_SLIP_BP}bp"
    R = [float(r["R"]) for r in rows if r.get("event") == "closed" and r.get("R") not in ("", None)]
    if R and np.sum(R) <= KILL_R:
        return f"cumulative {np.sum(R):.1f}R <= {KILL_R}R"
    return None


def report(rows: list[dict]) -> str:
    cl = [r for r in rows if r.get("event") == "closed"]
    fl = [float(r["slip_bp"]) for r in rows if r.get("event") == "fill" and r.get("slip_bp") not in ("", None)]
    if not cl:
        return f"scalp bot: {len(fl)} fills, no closed trades yet"
    R = np.array([float(r["R"]) for r in cl])
    pnl = np.array([float(r["pnl"]) for r in cl])
    bp = np.array([float(r.get("note", "").split("bp=")[-1]) if "bp=" in r.get("note", "") else np.nan for r in cl])
    tp = sum(1 for r in cl if "tp" in r.get("note", ""))
    return (f"scalp bot: {len(cl)} closed trades, hit (TP) {tp}/{len(cl)} = {100 * tp / len(cl):.1f}% "
            f"(backtest 43-46%, random 42.5%) | net {np.nanmean(bp):+.2f}bp/trade (backtest long-only +3.83bp) | "
            f"total ${pnl.sum():+,.2f} | {R.sum():+.2f}R | entry slip mean {np.mean(fl) if fl else float('nan'):+.2f}bp over {len(fl)} fills")


# --------------------------------------------------------------------------- live
def connect(port: int):
    from mt5linux import MetaTrader5  # noqa: PLC0415
    last = None
    for i in range(4):
        try:
            m = MetaTrader5(host="localhost", port=port)
            if m.initialize():
                return m
            last = m.last_error()
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(2 + 2 * i)
    raise SystemExit(f"bridge {port} init failed: {last}")


def _in_block(srv_now, spec) -> bool:
    """spec 'HH:MM-HH:MM' in SERVER time (may wrap midnight). 2026-12-18 forward audit: basket fills from server
    23:55 to 01:00 cost a mean 10.2bp vs 1.1bp otherwise; the §3fq backtest charged a flat census spread there."""
    if not spec:
        return False
    a_, b_ = ((int(x[:2]) * 60 + int(x[3:5])) for x in spec.split("-"))
    m = srv_now.hour * 60 + srv_now.minute
    return (a_ <= m < b_) if a_ <= b_ else (m >= a_ or m < b_)


def run(a) -> int:
    import joblib  # noqa: PLC0415
    files = Files(a.tag)
    st, rows = files.load(), files.rows()
    m = connect(a.port)
    ai = m.account_info()
    if ai is None:
        print("NOT LOGGED IN"); return 2
    if int(ai.trade_mode) != 0 and int(ai.login) != int(a.allow_real_login or -1):
        print(f"REFUSING: account {ai.login} trade_mode {ai.trade_mode} is not DEMO"); return 1
    sym = a.symbol
    m.symbol_select(sym, True)
    si, tk = m.symbol_info(sym), m.symbol_info_tick(sym)
    if si is None or tk is None or not tk.ask:
        print(f"no quote for {sym}"); return 1
    t0 = tk.time; time.sleep(3); tk2 = m.symbol_info_tick(sym)
    srv_now = pd.to_datetime(int(tk2.time), unit="s")
    if int(tk2.time) == int(t0) and float(tk2.bid) == float(tk.bid):
        time.sleep(12); tk2 = m.symbol_info_tick(sym)
        if int(tk2.time) == int(t0) and float(tk2.bid) == float(tk.bid):
            if not (a.ignore_closed and not a.execute):
                print(f"{sym} static quote at server {srv_now} -> market closed"); return 0
            print(f"{sym} static quote (market closed) -- continuing because --ignore-closed (dry run only)")
    bm = 5 if a.tf == "M5" else 1
    r = m.copy_rates_from_pos(sym, m.TIMEFRAME_M5 if bm == 5 else m.TIMEFRAME_M1, 1, 5000)   # closed bars only
    if r is None or len(r) < 3000:
        print(f"only {0 if r is None else len(r)} {a.tf} bars"); return 1
    d = pd.DataFrame(r)
    d.index = pd.to_datetime(d["time"], unit="s") - pd.Timedelta(hours=7)      # server NY+7 -> New York
    d = d[["open", "high", "low", "close"]].astype(float)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    lag_min = (srv_now - (d.index[-1] + pd.Timedelta(hours=7))).total_seconds() / 60 - bm
    if bm == 5 and lag_min > 30 and not (a.ignore_closed and not a.execute):
        # 2026-12-14: BRENTs on 40080430 first returned M5 history ending 2026-11-09 (terminal cache not yet synced)
        print(f"{sym} STALE {a.tf} history: last closed bar {d.index[-1]} (NY) is {lag_min:.0f} min behind the server -> skip")
        return 0
    A = atr15(d)
    X = ml_features(d, bm, A)
    bar = str(d.index[-1])
    pos = [p for p in (m.positions_get(symbol=sym) or []) if int(p.magic) == a.magic]
    print(f"account {ai.login} @ {ai.server}  server {srv_now}  equity ${ai.equity:,.2f}  {sym} bid {tk2.bid} ask {tk2.ask} "
          f"spread {tk2.ask - tk2.bid:.{int(si.digits)}f} | last closed {a.tf} {bar} (NY) | A {A[-1]:.{int(si.digits)}f} | open positions {len(pos)}")

    def record(**kw):
        kw.setdefault("utc", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        kw.setdefault("srv", str(srv_now))
        print("  >> " + " ".join(f"{k}={v}" for k, v in kw.items() if k not in ("utc", "srv")))
        if a.execute:
            files.append(kw); rows.append({k: str(v) for k, v in kw.items()})

    # ---- manage the open trade: log the fill once, time exit after 240 minutes
    for p in pos:
        tkt = str(p.ticket)
        info = st.setdefault("tickets", {}).setdefault(tkt, {})
        if not info.get("fill_logged"):
            sc = float(info.get("signal_close", p.price_open))
            record(event="fill", ticket=tkt, price=round(p.price_open, int(si.digits)), signal_close=round(sc, int(si.digits)),
                   slip_bp=round((p.price_open / sc - 1) * 1e4, 2), lots=p.volume, sl=p.sl, tp=p.tp)
            info["fill_logged"] = True
        age = (srv_now - pd.to_datetime(int(p.time), unit="s")).total_seconds() / 60
        k_tr = float(getattr(a, "trail_k", 0.0) or 0.0)
        if k_tr > 0 and age < HOLD_MIN:
            # §3fk trail: stop = max(entry - 4A, peak - k*A), A frozen at entry; peak from CLOSED M1 highs since entry
            A_e = float(info.get("a") or A[-1])
            opened_ny = pd.to_datetime(int(p.time), unit="s") - pd.Timedelta(hours=7)
            since = d[d.index >= opened_ny.floor("min")]
            peak = max(float(p.price_open), float(since.high.max()) if len(since) else float(p.price_open))
            new_sl = round(peak - k_tr * A_e, int(si.digits))
            min_gap = float(si.trade_stops_level or 0) * float(si.point)
            if new_sl > float(p.sl) + float(si.point) and new_sl < float(tk2.bid) - min_gap:
                req = dict(action=m.TRADE_ACTION_SLTP, symbol=sym, position=int(p.ticket), sl=float(new_sl),
                           tp=float(p.tp), magic=a.magic)
                if a.execute:
                    res = m.order_send(req)
                    rc = int(getattr(res, "retcode", 0) or 0)
                    print(f"  trail #{tkt}: peak {peak:.2f} -> SL {p.sl} -> {new_sl} (retcode {rc})")
                    info["last_trail_sl"] = new_sl
                else:
                    print(f"  (dry) would trail #{tkt}: peak {peak:.2f}, SL {p.sl} -> {new_sl}")
            else:
                print(f"  trail #{tkt}: peak {peak:.2f}, SL {p.sl} stays (candidate {new_sl})")
        if age >= HOLD_MIN:
            req = dict(action=m.TRADE_ACTION_DEAL, symbol=sym, volume=float(p.volume), type=m.ORDER_TYPE_SELL,
                       position=int(p.ticket), price=float(tk2.bid), deviation=50, magic=a.magic, comment="scalp-time",
                       type_filling=fill_type(m, si))
            if a.execute:
                res = m.order_send(req)
                print(f"  time exit #{tkt}: retcode {getattr(res, 'retcode', None)}")
            else:
                print(f"  (dry) would time-exit #{tkt} after {age:.0f} min")
    # ---- trades that closed since the last run (TP / SL / time)
    live = {str(p.ticket) for p in pos}
    for tkt, info in list((st.get("tickets") or {}).items()):
        if tkt in live or info.get("closed_logged"):
            continue
        deals = sorted(m.history_deals_get(position=int(tkt)) or [], key=lambda x: x.time_msc)
        outs = [x for x in deals if int(x.entry) == 1]
        if not outs:
            continue
        pnl = float(sum(x.profit + x.commission + x.swap for x in deals))
        ex = outs[-1]
        risk = float(info.get("risk_usd") or 0) or np.nan
        why = "tp" if "tp" in str(ex.comment).lower() else ("sl" if "sl" in str(ex.comment).lower() else str(ex.comment))
        fillp = float(info.get("fill_price") or deals[0].price)
        bp = (float(ex.price) / fillp - 1) * 1e4
        record(event="closed", ticket=tkt, price=round(float(ex.price), int(si.digits)), pnl=round(pnl, 2),
               R=round(pnl / risk, 3) if np.isfinite(risk) else "", note=f"{why} bp={bp:.2f}")
        info["closed_logged"] = True

    # ---- decide on the last closed bar (once per bar)
    if st.get("last_bar") == bar:
        print("  bar already decided"); _save(files, st, a); return 0
    clf = joblib.load(model_path(a))["clf"]
    xs = X[-2:]
    if not np.isfinite(xs).all() or not np.isfinite(A[-1]) or A[-1] <= 0:
        print("  features not finite on the last two bars -> no decision")
        st["last_bar"] = bar; _save(files, st, a); return 0
    p_prev, p_now = clf.predict_proba(xs)[:, 1]
    fire = (p_now > P_ON) and (p_prev <= P_ON)
    st.update(last_bar=bar, last_p=round(float(p_now), 4))
    print(f"  p(prev) {p_prev:.3f}  p(now) {p_now:.3f}  -> {'FIRE LONG' if fire else 'no fire'}")
    halt = st.get("halt") or kill_status(rows)
    if halt and getattr(a, "no_kill", False):
        print(f"  (kill rule would trip: {halt}; --no-kill -> not blocking)")
        halt = None
    if fire and halt:
        print(f"  KILL RULE ACTIVE: {halt} -> no new entries"); st["halt"] = halt
    elif fire and pos:
        print("  already in a trade (one at a time) -> skip")
    elif fire and _in_block(srv_now, getattr(a, "block_server", None)):
        print(f"  ROLLOVER BLOCK: server {srv_now:%H:%M} inside {a.block_server} -> no new entry")
        record(event="blocked", note=f"rollover block {a.block_server} p={p_now:.3f}")
    elif fire:
        Aa = float(A[-1])
        contract = float(si.trade_contract_size)
        risk_usd = float(ai.equity) * a.risk / 100.0
        if bm == 5:   # basket: cross-currency quotes -> value a price move via tick value (account currency)
            lots = risk_usd / (TB * Aa / float(si.trade_tick_size) * float(si.trade_tick_value))
        else:
            lots = risk_usd / (TB * Aa * contract)
        per_lot_ccy = (float(tk2.ask) * float(si.trade_tick_value) / float(si.trade_tick_size) if bm == 5
                       else float(tk2.ask) * contract)          # one lot's notional in ACCOUNT currency
        lots = min(lots, a.max_lots, 5.0 * float(ai.equity) / per_lot_ccy)
        step = float(si.volume_step or 0.01)
        lots = round(np.floor(lots / step) * step, 2)
        if lots < float(si.volume_min):
            print(f"  size {lots} below the minimum lot -> skip")
        else:
            ask = float(m.symbol_info_tick(sym).ask)
            sl, tpx = round(ask - TB * Aa, int(si.digits)), round(ask + TA * Aa, int(si.digits))
            if float(getattr(a, "trail_k", 0.0) or 0.0) > 0:
                tpx = 0.0                                    # §3fk trail arm: no take-profit, the trail exits
            req = dict(action=m.TRADE_ACTION_DEAL, symbol=sym, volume=float(lots), type=m.ORDER_TYPE_BUY, price=ask,
                       sl=float(sl), tp=float(tpx), deviation=30, magic=a.magic, comment="scalp-long",
                       type_filling=fill_type(m, si))
            if a.execute:
                res = m.order_send(req)
                rc = int(getattr(res, "retcode", 0) or 0)
                tkt = str(int(getattr(res, "order", 0) or 0))
                ok = rc in (10008, 10009)
                record(event="enter" if ok else "enter_failed", ticket=tkt, p=round(float(p_now), 3), a=round(Aa, int(si.digits) + 1),
                       signal_close=round(float(d.close.iloc[-1]), int(si.digits)),
                       price=round(float(getattr(res, "price", ask) or ask), int(si.digits)), sl=sl, tp=tpx, lots=lots,
                       note=f"retcode {rc}; risk ${risk_usd:,.0f}")
                if ok:
                    st.setdefault("tickets", {})[tkt] = dict(signal_close=float(d.close.iloc[-1]), risk_usd=risk_usd, a=Aa,
                                                              fill_price=float(getattr(res, "price", ask) or ask))
            else:
                print(f"  (dry) would BUY {lots} {sym} @ {ask} SL {sl} TP {tpx} (risk ${risk_usd:,.0f}, A {Aa:.2f})")
    _save(files, st, a)
    return 0


def fill_type(m, si):
    fm = int(si.filling_mode)
    return m.ORDER_FILLING_FOK if fm & 1 else m.ORDER_FILLING_IOC if fm & 2 else m.ORDER_FILLING_RETURN


def _save(files, st, a):
    if a.execute:
        files.save(st)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18815)
    ap.add_argument("--symbol", default="XAUUSDs")
    ap.add_argument("--magic", type=int, default=360626)
    ap.add_argument("--tag", default="switch")
    ap.add_argument("--risk", type=float, default=1.0, help="percent of equity at the SL distance")
    ap.add_argument("--max-lots", type=float, default=2.0)
    ap.add_argument("--allow-real-login", type=int, default=None)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--ignore-closed", action="store_true", help="DRY RUN ONLY: run the decision path while the market is closed")
    ap.add_argument("--no-kill", action="store_true",
                    help="monitoring account: report a tripped kill rule but do NOT block entries (2026-12-09, 40080430)")
    ap.add_argument("--trail-k", type=float, default=0.0,
                    help="§3fk forward-test arm: no TP, SL trails at peak - K x ATR(entry) (0 = live fixed TP2A/SL4A)")
    ap.add_argument("--block-server", default=None, metavar="HH:MM-HH:MM",
                    help="no NEW entries while server time is inside this window (wraps midnight); exits still run")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--drift", action="store_true", help="read-only PSI drift report: live features vs training set")
    ap.add_argument("--drift-bars", type=int, default=30000)
    ap.add_argument("--tf", choices=["M1", "M5"], default="M1",
                    help="M1 = live gold scalper; M5 = §3fq basket (per-symbol model, tick-value sizing)")
    a = ap.parse_args()
    BOT.mkdir(parents=True, exist_ok=True)
    if a.train:
        train(a); return 0
    if a.report:
        print(report(Files(a.tag).rows())); return 0
    if a.drift:
        return drift(a)
    return run(a)


if __name__ == "__main__":
    raise SystemExit(main())
