#!/usr/bin/env python3
"""Family A of the day-trader-skill study (data/v5_runs/dts/PREREG.md): 192 ORB cells per source, DISCOVERY only.

Grid  OR {5,15,30,60} x stop {or_mid, or_low, atr1, atr2} x target {1R,2R,3R,EOD} x volume {0,1.5,2}, long-only.
Sources  stocks (Switch CFD M5, pack book: 3 entries/day in trigger order, 1% risk, >= $5)
         SPX500 / NAS100 / US30 / US2000 (OANDA M5, 1 trade/day, 1% risk) and the 4-index equal-weight book.
Extras   both-directions arm on the default cell; "stocks in play" (top-20 relative volume / top-20 gap) on the
         default cell.
Stats    per cell: daily net Sharpe (Switch CFD cost; real-share too for stocks), both halves, 2x cost, EV/trade vs
         the intraday-drift baseline (random-slot long to 15:55 in the same R units).
         Family: signed max-stat, stationary bootstrap of GROSS daily returns (block 5, 1,000, seed 19); the
         observed statistic is the NET studentised mean (cost applied deterministically).

    .venv/bin/python scripts/dts_family_a.py
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402
from scripts.v5_intraday_m1 import reality_check  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "dts" / "family_a"
CACHE = ROOT / "data" / "v5_runs" / "dts" / "cache"
CENSUS = ROOT / "data" / "v5_runs" / "symbol_census" / "switch_census.csv"
HOLD_STOCKS, HOLD_OANDA = pd.Timestamp("2025-11-06"), pd.Timestamp("2025-11-14")
# Switch census spread in BASIS POINTS of price (US500s 1.94, USTECs 0.64, US30s 0.49, US2000s 4.68), applied as
# entry x bp: a fixed point spread from 2026 would overcharge 2003 (SPX ~900) four-fold. Addendum 1, PREREG.md.
IDX = {"SPX500USD": 1.94, "NAS100USD": 0.64, "US30USD": 0.49, "US2000USD": 4.68}
GRID = list(itertools.product((5, 15, 30, 60), (("or_mid", 0.0), ("or_low", 0.0), ("atr", 1.0), ("atr", 2.0)),
                              (1.0, 2.0, 3.0, np.inf), (0.0, 1.5, 2.0)))
RISK = 0.01


def cell_rule(c, long=True, cents=True):
    orm, (st, sp), tr, vx = c
    return E.Rule(or_minutes=orm, stop_rule=st, stop_param=sp, target_r=tr, min_volume_x=vx, long=long, cents=cents)


def label(c):
    orm, (st, sp), tr, vx = c
    return f"OR{orm}_{st}{sp:g}_{'EOD' if np.isinf(tr) else f'{tr:g}R'}_v{vx:g}"


# ------------------------------------------------------------------ data
def stocks():
    f = CACHE / "stocks.npz"
    if f.exists():
        z = np.load(f, allow_pickle=True)
        return {k: z[k] for k in z.files}
    cen = pd.read_csv(CENSUS).set_index("name")
    Ss, dates, sym, pclose, rank, relv, gap = [], [], [], [], [], [], []
    for j, p in enumerate(sorted((ROOT / "data" / "us_m5").glob("*.csv.gz"))):
        s = p.name[:-7]
        point = 10.0 ** -int(cen.loc[s, "digits"]) if s in cen.index else 0.001
        try:
            days, S = E.load_switch_us(s, point)
        except Exception as exc:  # noqa: BLE001
            print("skip", s, exc); continue
        if len(days) < 60:
            continue
        c_last = S[:, -1, E.C]
        tv = np.nansum(S[:, :, E.V], 1)
        pc = np.r_[np.nan, c_last[:-1]]
        dv = np.r_[np.nan, (S[:, :, E.C].mean(1) * tv)[:-1]]
        tvp = pd.Series(tv)
        rv = (tvp.shift(1) / tvp.shift(1).rolling(20).mean()).to_numpy()
        Ss.append(S); dates.append(days); sym += [j] * len(days)
        pclose.append(pc); rank.append(dv); relv.append(rv); gap.append(np.abs(S[:, 0, E.O] / pc - 1))
    z = dict(S=np.concatenate(Ss), dates=np.concatenate(dates).astype("datetime64[ns]"), sym=np.array(sym),
             pclose=np.concatenate(pclose), rank=np.concatenate(rank), relv=np.concatenate(relv),
             gap=np.concatenate(gap))
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(f, **z)
    return z


def oanda(sym):
    f = CACHE / f"{sym}.npz"
    if f.exists():
        z = np.load(f, allow_pickle=True)
        return z["days"], z["S"]
    days, S = E.load_oanda_m5(sym)
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(f, days=np.asarray(days).astype("datetime64[ns]"), S=S)
    return np.asarray(days).astype("datetime64[ns]"), S


def drift_table(S):
    """m[k] = mean over sessions of close(15:55)/close(slot k) - 1: what a random long from slot k earns."""
    c = S[:, :, E.C]
    return np.nanmean(c[:, [E.SLOT_1555_END]] / c - 1, axis=0)


# ------------------------------------------------------------------ books
def stock_book(z, res, mask, days, cost_mult=1.0, max_per_day=3):
    f, sl, en, rk, R, _ = res
    ok = f & mask & (z["pclose"] >= 5)
    idx = np.flatnonzero(ok)
    S = z["S"]
    tf = pd.DataFrame(dict(date=z["dates"][idx], slot=sl[idx], rank=np.nan_to_num(z["rank"][idx]), R=R[idx],
                           c_cfd=S[idx, sl[idx], E.SP] / rk[idx], c_real=0.02 / rk[idx],
                           drift=E_drift_stock(z, idx, sl, en, rk)))
    tf = tf.sort_values(["date", "slot", "rank"], ascending=[True, True, False])
    tf = tf.groupby("date", group_keys=False).head(max_per_day)
    g = tf.groupby("date")
    gross = (g.R.sum() * RISK).reindex(days).fillna(0.0)
    cfd = (g.c_cfd.sum() * RISK).reindex(days).fillna(0.0) * cost_mult
    real = (g.c_real.sum() * RISK).reindex(days).fillna(0.0) * cost_mult
    return gross, cfd, real, tf


_DRIFT = {}


def E_drift_stock(z, idx, sl, en, rk):
    if "stocks" not in _DRIFT:
        _DRIFT["stocks"] = drift_table(z["S"])
    m = _DRIFT["stocks"]
    return m[sl[idx]] / (rk[idx] / en[idx])


def index_book(days, S, res, spread, long=True):
    f, sl, en, rk, R, _ = res
    m = drift_table(S) * (1 if long else -1)
    idx = np.flatnonzero(f)
    tf = pd.DataFrame(dict(date=days[idx], slot=sl[idx], R=R[idx], c_cfd=en[idx] * spread / 1e4 / rk[idx],
                           drift=m[sl[idx]] / (rk[idx] / en[idx])))
    di = pd.DatetimeIndex(days)
    gross = (tf.set_index("date").R * RISK).reindex(di).fillna(0.0)
    cfd = (tf.set_index("date").c_cfd * RISK).reindex(di).fillna(0.0)
    return gross, cfd, tf


def sharpe(x):
    x = np.asarray(x, float)
    return x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan


def summarize(name, gross, cost, tf, real=None):
    net, net2 = gross - cost, gross - 2 * cost
    h = len(net) // 2
    d = dict(cell=name, trades=len(tf), ev_gross=tf.R.mean(), ev_net=(tf.R - tf.c_cfd).mean() if len(tf) else np.nan,
             drift_R=tf.drift.mean() if len(tf) else np.nan, SR_gross=sharpe(gross), SR_net=sharpe(net),
             SR_2x=sharpe(net2), h1=sharpe(net[:h]), h2=sharpe(net[h:]))
    if real is not None:
        d["SR_real"] = sharpe(gross - real)
        d["SR_real_2x"] = sharpe(gross - 2 * real)
        d["h1_real"], d["h2_real"] = sharpe((gross - real)[:h]), sharpe((gross - real)[h:])
    return d


def family_test(G: pd.DataFrame, C: pd.DataFrame, tag: str, lines: list):
    A, K = G.to_numpy(), C.to_numpy()
    t_obs_g, mx = reality_check(A, n=1000, blk=5, seed=19)
    T = len(A)
    t_net = np.sqrt(T) * (A - K).mean(0) / A.std(0)
    best = int(np.nanargmax(t_net))
    p = float((mx >= t_net[best]).mean())
    pg = float((mx >= t_obs_g.max()).mean())
    lines.append(f"  [{tag}] family max-stat: best NET cell {G.columns[best]} t {t_net[best]:+.2f} -> p {p:.3f}; "
                 f"best GROSS t {t_obs_g.max():+.2f} ({G.columns[int(np.argmax(t_obs_g))]}) -> p {pg:.3f}  "
                 f"(null 95% {np.quantile(mx, 0.95):.2f})")
    return p, G.columns[best]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = [f"FAMILY A (pre-registered, DISCOVERY ONLY): {len(GRID)} ORB cells per source"]
    rows = []

    # ---------------- stocks
    skip_stocks = "--indices-only" in sys.argv
    z = stocks() if not skip_stocks else None
    if skip_stocks:
        return indices_part(lines, rows, dflt=(15, ("or_mid", 0.0), 1.0, 0.0), tag="_idx")
    disc = z["dates"] < np.datetime64(HOLD_STOCKS)
    days = pd.DatetimeIndex(np.unique(z["dates"][disc]))
    lines.append(f"\nSTOCKS {len(np.unique(z['sym']))} names, {days[0]:%Y-%m-%d} -> {days[-1]:%Y-%m-%d} "
                 f"({len(days)} days), pack book 3/day")
    G, Cc, Cr = {}, {}, {}
    for c in GRID:
        res = E.run_fast(z["S"], cell_rule(c))
        g, cc, cr, tf = stock_book(z, res, disc, days)
        G[label(c)], Cc[label(c)], Cr[label(c)] = g, cc, cr
        rows.append(dict(source="stocks", **summarize(label(c), g, cc, tf, real=cr)))
    G, Cc, Cr = pd.DataFrame(G), pd.DataFrame(Cc), pd.DataFrame(Cr)
    pa, ba = family_test(G, Cc, "stocks, Switch CFD cost", lines)
    pr, br = family_test(G, Cr, "stocks, real-share cost", lines)
    # extras on the default cell
    dflt = (15, ("or_mid", 0.0), 1.0, 0.0)
    for nm, mask in (("SIP top20 relvol", None), ("SIP top20 gap", None)):
        key = "relv" if "relvol" in nm else "gap"
        df = pd.DataFrame(dict(date=z["dates"], v=np.nan_to_num(z[key], nan=-1)))
        rk_ = df.groupby("date").v.rank(ascending=False, method="first").to_numpy()
        m = disc & (rk_ <= 20)
        g, cc, cr, tf = stock_book(z, E.run_fast(z["S"], cell_rule(dflt)), m, days)
        rows.append(dict(source="stocks-extra", **summarize(f"{label(dflt)} {nm}", g, cc, tf, real=cr)))
    res_s = E.run_fast(z["S"], cell_rule(dflt, long=False))
    g2, cc2, cr2, tf2 = stock_book(z, res_s, disc, days)
    g1, cc1, cr1, tf1 = stock_book(z, E.run_fast(z["S"], cell_rule(dflt)), disc, days)
    rows.append(dict(source="stocks-extra", **summarize(f"{label(dflt)} SHORT", g2, cc2, tf2, real=cr2)))
    rows.append(dict(source="stocks-extra", **summarize(f"{label(dflt)} BOTH", (g1 + g2) / 2, (cc1 + cc2) / 2,
                                                         pd.concat([tf1, tf2]), real=(cr1 + cr2) / 2)))
    return indices_part(lines, rows, dflt, tag="")


def indices_part(lines, rows, dflt, tag=""):
    books_g, books_c = {}, {}
    for sym, spread in IDX.items():
        dd, S = oanda(sym)
        dm = dd < np.datetime64(HOLD_OANDA)
        dd, S = dd[dm], S[dm]
        lines.append(f"\n{sym}: {len(dd)} discovery sessions {pd.Timestamp(dd[0]):%Y-%m-%d} -> {pd.Timestamp(dd[-1]):%Y-%m-%d}")
        G, C = {}, {}
        for c in GRID:
            g, cc, tf = index_book(dd, S, E.run_fast(S, cell_rule(c, cents=False)), spread)
            G[label(c)], C[label(c)] = g, cc
            rows.append(dict(source=sym, **summarize(label(c), g, cc, tf)))
            books_g.setdefault(label(c), []).append(g)
            books_c.setdefault(label(c), []).append(cc)
        family_test(pd.DataFrame(G), pd.DataFrame(C), sym, lines)
        gs, cs, tfs = index_book(dd, S, E.run_fast(S, cell_rule(dflt, long=False, cents=False)), spread, long=False)
        rows.append(dict(source=sym + "-extra", **summarize(f"{label(dflt)} SHORT", gs, cs, tfs)))
    BG = pd.DataFrame({k: pd.concat(v, axis=1).fillna(0.0).mean(1) for k, v in books_g.items()})
    BC = pd.DataFrame({k: pd.concat(v, axis=1).fillna(0.0).mean(1) for k, v in books_c.items()})
    lines.append("\n4-INDEX EQUAL-WEIGHT BOOK")
    pb, bb = family_test(BG, BC, "4-index book", lines)
    for k in BG:
        rows.append(dict(source="index-book", **summarize(k, BG[k], BC[k], pd.DataFrame(dict(R=[np.nan], c_cfd=[0],
                                                                                         drift=[np.nan])))))
    R = pd.DataFrame(rows)
    R.to_csv(OUT / f"cells{tag}.csv", index=False)
    lines.append("\nTOP 8 by NET Sharpe per source (discovery):")
    for src, g in R.groupby("source"):
        top = g.sort_values("SR_net", ascending=False).head(8 if "extra" not in src else 4)
        lines.append(f" {src}")
        for _, r in top.iterrows():
            extra = f" real {r.SR_real:+.2f} (2x {r.SR_real_2x:+.2f})" if "SR_real" in r and pd.notna(r.get("SR_real")) else ""
            lines.append(f"   {r.cell:<34} n {r.trades:>5}  EV {r.ev_gross:+.3f}R (drift {r.drift_R:+.3f})  "
                         f"SR gross {r.SR_gross:+.2f} net {r.SR_net:+.2f} 2x {r.SR_2x:+.2f}  H1 {r.h1:+.2f} H2 {r.h2:+.2f}{extra}")
    lines.append(f"\nBEST 4-index-book cell by discovery net Sharpe (Family E input, frozen): {bb}")
    txt = "\n".join(lines)
    print(txt)
    (OUT / f"report{tag}.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
