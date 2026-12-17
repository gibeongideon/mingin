#!/usr/bin/env python3
"""Round 5 (PREREG ROUND 5 in data/v5_runs/reversal15/PREREG.md): big-move FX reversals (F) and session fades (S),
priced at the REAL Switch raw AND classic (prop-like) per-slot spread, then the portfolio step vs BOOK+NAS+REV_B.

Memory-light (one instrument in memory at a time, float32 day x slot arrays) because it runs on the VPS:
    python scripts/rev16_lab.py fx          -> round5_F_report.txt, round5_F_cells.csv, round5_F_daily.csv
    python scripts/rev16_lab.py sessions    -> round5_S_report.txt, round5_S_cells.csv, round5_S_daily.csv
    python scripts/rev16_lab.py portfolio   -> round5_portfolio.txt
Needs data/rev15_switch/{raw,classic}/ + meta.json from scripts/rev16_pull_switch.py.
"""
from __future__ import annotations

import gc
import json
import sys
import warnings
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.evaluation.controls import paired_t, reality_check  # noqa: E402

warnings.filterwarnings("ignore")
PANEL = ROOT / "data" / "oanda_hf" / "5"
SW = ROOT / "data" / "rev15_switch"
OUT = ROOT / "data" / "v5_runs" / "reversal15"
NY = ZoneInfo("America/New_York")
PRE_END, P1_END = pd.Timestamp("2024-01-01"), pd.Timestamp("2019-01-01")
FX = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD", "EURJPY", "GBPJPY", "EURGBP", "AUDJPY"]
# round-3 fallback (16:00 raw cost) for instruments without a Switch symbol
COST16 = {"XAUUSD": 0.55, "XAGUSD": 6.8, "XAUEUR": 1.4, "EURUSD": 0.6, "GBPUSD": 0.6, "USDJPY": 0.6, "AUDUSD": 0.6,
          "USDCAD": 0.7, "USDCHF": 0.7, "NZDUSD": 0.6, "EURJPY": 1.0, "GBPJPY": 1.2, "EURGBP": 0.85, "AUDJPY": 1.2,
          "BTCUSD": 2.8, "SPX500USD": 0.55, "US30USD": 0.3, "NAS100USD": 0.3, "US2000USD": 1.1, "UK100GBP": 4.6,
          "DE30EUR": 2.3, "JP225USD": 11.4, "AU200AUD": 2.3, "WTICOUSD": 2.4, "BCOUSD": 8.8}
SYMS = list(COST16)
L: list[str] = []


def out(s=""):
    print(s, flush=True); L.append(s)


def hm(m):
    m %= 1440
    return f"{m // 60:02d}:{m % 60:02d}"


# ------------------------------------------------------------------ data
def _matrix(t_ny: pd.Series, d: pd.DataFrame) -> dict:
    day = t_ny.dt.normalize()
    d0 = day.min()
    di = ((day - d0).dt.days).values
    si = ((t_ny.dt.hour * 60 + t_ny.dt.minute) // 5).values
    nd = int(di.max()) + 1
    M = {}
    for k in ("open", "high", "low", "close"):
        a = np.full((nd, 288), np.nan, dtype=np.float32)
        a[di, si] = d[k].values.astype(np.float32)
        M[k] = a
    M["days"] = pd.date_range(d0, periods=nd, freq="D")
    return M


def load_oanda(sym: str) -> dict:
    """numpy-only loader (the pandas tz path peaked at ~475 MB per instrument; the VPS job is capped)."""
    import pyarrow.parquet as pq
    f = pq.ParquetFile(PANEL / f"{sym}.parquet", pre_buffer=False)
    col = lambda k: f.read(columns=[k], use_threads=False).column(0).to_numpy()  # noqa: E731  one column at a time
    t = col("time").astype(np.int64)
    px = {k: col(k).astype(np.float32) for k in ("open", "high", "low", "close")}
    ok = (px["high"] > 0) & (px["low"] > 0)
    t = t[ok]; px = {k: v[ok] for k, v in px.items()}
    hrs, inv = np.unique(t // 3600, return_inverse=True)
    off = (pd.DatetimeIndex(hrs * 3600 * 10**9, tz="UTC").tz_convert(NY).tz_localize(None).asi8 // 10**9
           - hrs * 3600)                                         # NY offset (s) for each unique UTC hour
    ny = t + off[inv]
    del inv, t
    dn = ny // 86400
    d0 = int(dn.min())
    di = (dn - d0).astype(np.int64); si = ((ny % 86400) // 300).astype(np.int64)
    nd = int(di.max()) + 1
    M = {}
    for k, v in px.items():
        a = np.full((nd, 288), np.nan, dtype=np.float32)
        a[di, si] = v
        M[k] = a
    M["days"] = pd.date_range(pd.Timestamp(d0 * 86400, unit="s"), periods=nd, freq="D")
    return M


def load_switch(acct: str, sym: str):
    f = SW / acct / f"{sym}_M5.parquet"
    if not f.exists():
        return None, None
    d = pd.read_parquet(f)
    ny = pd.to_datetime(d.time, unit="s") - pd.Timedelta(hours=7)          # server = NY+7 (verified)
    slot = ((ny.dt.hour * 60 + ny.dt.minute) // 5).values
    sp = pd.Series(d.spread.values * d.point.values / d.close.values * 1e4).groupby(slot).median()
    return _matrix(ny, d), sp


def win(D: dict, t0: int, t1: int):
    """o/h/l/c of [t0, t1) minutes of day; t0 < 0 reaches into the PREVIOUS calendar day."""
    a, b = t0 // 5, t1 // 5
    def cols(k):
        x = D[k]
        if a >= 0:
            return x[:, a:b]
        prev = np.vstack([np.full((1, 288), np.nan, np.float32), x[:-1]])
        return np.hstack([prev[:, 288 + a:], x[:, :b]])
    o, c = cols("open")[:, 0], cols("close")[:, -1]
    with np.errstate(all="ignore"):
        h, l = np.nanmax(cols("high"), axis=1), np.nanmin(cols("low"), axis=1)
    return o, h, l, c


def table(D: dict, sig, trade) -> pd.DataFrame:
    o, h, l, c = win(D, *sig)
    to, _, _, tc = win(D, *trade)
    t = pd.DataFrame({"o": o, "h": h, "l": l, "c": c, "to": to, "tc": tc}, index=D["days"]).astype("float64")
    t = t[t.index.dayofweek < 5]
    t["rng"] = t.h - t.l
    t["s"] = t.c / t.o - 1
    t["body"] = (t.c - t.o).abs() / t.rng
    t["T"] = (t.tc / t.to - 1) * 1e4
    ok = t[["o", "c", "to", "tc"]].notna().all(axis=1) & (t.rng > 0)
    rb = (t.rng / t.o * 1e4)[ok]
    t["atr_bp"] = rb.rolling(20, min_periods=10).mean().shift(1).reindex(t.index)
    t["z"] = t.s * 1e4 / t.atr_bp
    t["pos"] = np.where(t.body >= 0.10, -np.sign(t.s), 0.0)
    t.loc[~(ok & t.atr_bp.notna()), "pos"] = np.nan
    t["pnl"] = t.pos * t["T"]
    return t[["z", "pos", "pnl"]]


def st(p: pd.Series) -> dict:
    x = p.dropna(); x = x[x != 0]
    n = len(x)
    if n < 10:
        return dict(n=n, bp=np.nan, t=np.nan)
    return dict(n=n, bp=float(x.mean()), t=float(x.mean() / x.std() * np.sqrt(n)))


pre = lambda x: x[x.index < PRE_END]        # noqa: E731
mid = lambda x: x[(x.index >= P1_END) & (x.index < PRE_END)]  # noqa: E731
post = lambda x: x[x.index >= PRE_END]      # noqa: E731


# ------------------------------------------------------------------ costs
class Costs:
    def __init__(self):
        self.meta = json.loads((SW / "meta.json").read_text())
        self.sp, self.px = {}, {}
        for acct in ("raw", "classic"):
            for sym in self.meta[acct]["symbols"]:
                d = pd.read_parquet(SW / acct / f"{sym}_M5.parquet", columns=["time", "spread", "point", "close"])
                ny = pd.to_datetime(d.time, unit="s") - pd.Timedelta(hours=7)
                slot = ((ny.dt.hour * 60 + ny.dt.minute) // 5).values
                self.sp[(acct, sym)] = pd.Series(d.spread.values * d.point.values / d.close.values * 1e4).groupby(slot).median()
                self.px[sym] = float(d.close.median())
        # Switch raw charges the WHOLE round-trip commission on the ENTRY deal ($3.5 per 0.5 lot on XAUUSD,
        # exits $0; verified 2026-12-16), so the per-deal median in meta.json mixes entries and exits. Use the
        # entry-deal rate: $7 per lot round trip.
        self.com_rt = 7.0
        self.com_flag = "measured $7/lot round trip (entry-deal rate)"

    def notional_usd(self, sym: str) -> float:
        """USD notional of 1 lot. Switch reports gold's base currency as USD, so price metals/BTC explicitly."""
        c = self.meta["raw"]["symbols"][sym]["contract"]
        if sym.startswith("XAU"):
            return c * self.px["XAUUSD"]
        if sym in ("XAGUSD", "BTCUSD"):
            return c * self.px[sym]
        base = sym[:3]
        return c if base == "USD" else c * self.px[base + "USD"]

    def commission_bp(self, sym: str) -> float:
        if sym in FX or sym.startswith("XA") or sym == "BTCUSD":
            return self.com_rt / self.notional_usd(sym) * 1e4
        return 0.0                                                # Switch raw indices/oil: commission-free (flagged)

    def cost(self, acct: str, sym: str, t_in: int, t_out: int) -> tuple[float, bool]:
        """round-trip bp = half-spread in + half-spread out (+ commission on raw). bool = real (not fallback)."""
        sp = self.sp.get((acct, sym))
        if sp is None:
            return (COST16[sym] if acct == "raw" else np.nan), False
        s_in, s_out = sp.get((t_in % 1440) // 5, np.nan), sp.get(((t_out - 5) % 1440) // 5, np.nan)
        c = (s_in + s_out) / 2 + (self.commission_bp(sym) if acct == "raw" else 0.0)
        return float(c), True


def family_null(G: dict, two_sided: bool, seed: int):
    A = pre(pd.DataFrame(G)).fillna(0.0)
    A = A[(A != 0).any(axis=1)]
    A = A.loc[:, A.std() > 0]                                     # cells that never traded pre-2024 have no t
    X = np.hstack([A.values, -A.values]) if two_sided else A.values
    t_obs, mx = reality_check(X, n=1000, blk=5, seed=seed)
    return float(np.quantile(mx, 0.95)), float(np.nanmax(t_obs)), mx


def daily_basket(G: dict, keys: list, cost: dict, sign: dict) -> pd.Series:
    """equal-risk daily NET bp (sign-adjusted), each cell scaled by its pre-2024 std."""
    cols = []
    for k in keys:
        p = G[k].fillna(0.0) * sign[k]
        p = p - np.where(p != 0, cost[k], 0.0)
        cols.append(p / pre(p).std())
    return pd.concat(cols, axis=1).fillna(0.0).mean(axis=1) if cols else pd.Series(dtype=float)


def cluster_pick(G: dict, cands: list, tpre: dict) -> list:
    keep = []
    for k in sorted(cands, key=lambda k: -abs(tpre[k])):
        if all(abs(pre(pd.concat([G[k], G[j]], axis=1).fillna(0)).corr().iloc[0, 1]) <= 0.3 for j in keep):
            keep.append(k)
    return keep


# ------------------------------------------------------------------ F: big-move FX
def run_fx():
    C = Costs()
    out("=" * 110 + "\nROUND 5 F: big-move filter on the round-3 FX reversal cells")
    out(f"  raw commission: {C.com_flag}; bp: " + ", ".join(f"{k} {C.commission_bp(k):.2f}" for k in FX + ["XAUUSD"] if k in C.meta["raw"]["symbols"]))
    r3 = pd.read_csv(OUT / "round3_cells.csv")
    r3 = r3[r3.sig & r3.sym.isin(FX) & (r3.side == "REVERSAL")]
    G, rows, rf = {}, [], {}
    rng = np.random.default_rng(20261216)
    for sym in sorted(r3.sym.unique()):
        D = load_oanda(sym)
        S, _ = load_switch("raw", sym)
        for anchor in r3[r3.sym == sym].anchor:
            a = int(anchor[:2]) * 60 + int(anchor[3:])
            sig, tr = (a - 60, a), (a, a + 30)
            t = table(D, sig, tr)
            ts = table(S, sig, tr) if S is not None else None
            tp = pre(t)
            az = tp.z.abs()[tp.pnl.notna() & (tp.pnl != 0)]
            cr, real = C.cost("raw", sym, *tr)
            cc, _ = C.cost("classic", sym, *tr)
            base_pool = pre(t.pnl).dropna(); base_pool = base_pool[base_pool != 0].values
            for q in (0.0, 0.5, 0.75, 0.9):
                thr = float(az.quantile(q)) if q else 0.0
                key = f"{sym}@{anchor}|top{int(round((1 - q) * 100))}%"
                p = t.pnl.where(t.z.abs() >= thr, 0.0).where(t.pnl.notna())
                G[key] = p
                a_, m_, b_ = st(pre(p)), st(mid(p)), st(post(p))
                pct = np.nan
                if q:
                    sims = np.array([rng.choice(base_pool, a_["n"], replace=False).mean() for _ in range(2000)])
                    pct = float((sims < a_["bp"]).mean())
                sw = np.nan
                if ts is not None:
                    ps = ts.pnl.where(ts.z.abs() >= thr, 0.0).dropna(); ps = ps[ps != 0]
                    sw = float(ps.mean() - cr) if len(ps) >= 5 else np.nan
                rows.append(dict(cell=key, sym=sym, anchor=anchor, q=q, n_pre=a_["n"], bp_pre=a_["bp"], t_pre=a_["t"],
                                 t_1923=m_["t"], rf_pct=pct, n_24=b_["n"], bp_24=b_["bp"], t_24=b_["t"],
                                 cost_raw=cr, cost_cls=cc, real_cost=real, net_24_raw=b_["bp"] - cr,
                                 net_24_cls=b_["bp"] - cc, sw_net_raw=sw))
        del D, S; gc.collect()
    R = pd.DataFrame(rows)
    thr95, best, mx = family_null(G, two_sided=False, seed=20261216)
    R["PASS"] = ((R.t_pre > thr95) & (R.t_1923 > 0) & ((R.q == 0) | (R.rf_pct >= 0.95)) & (R.net_24_raw > 0)
                 & (R.t_24 >= 1.65) & (R.sw_net_raw.fillna(-1) >= 0))
    R["PROP_READY"] = R.PASS & (R.net_24_cls > 0)
    out(f"  family: {len(R)} cells, pre-2024 null 95% max-t {thr95:.2f}, best t {best:.2f}, p {(mx >= best).mean():.3f}")
    out(R.sort_values(["sym", "anchor", "q"]).to_string(index=False, float_format=lambda v: f"{v:+.2f}"))
    out(f"\n  PASS: {R[R.PASS].cell.tolist()}\n  PROP_READY (classic cost): {R[R.PROP_READY].cell.tolist()}")
    out("\n  Does the filter lift NET bp? mean over cells (2024+): " + "  ".join(
        f"top{int(round((1 - q) * 100))}%: raw {g.net_24_raw.mean():+.2f} cls {g.net_24_cls.mean():+.2f}" for q, g in R.groupby("q")))
    # basket: best passing filter per cell, decorrelated
    P = R[R.PASS]
    best_per = P.sort_values("t_pre", ascending=False).drop_duplicates(["sym", "anchor"])
    keys = cluster_pick(G, best_per.cell.tolist(), dict(zip(R.cell, R.t_pre)))
    out(f"  basket F (pre-2024 selection rule; passes use 2024+, so the basket's 2024+ is biased): {keys}")
    sign = {k: 1.0 for k in keys}
    cr = dict(zip(R.cell, R.cost_raw)); cc = dict(zip(R.cell, R.cost_cls))
    D = pd.DataFrame({"F_raw": daily_basket(G, keys, cr, sign), "F_cls": daily_basket(G, keys, cc, sign)})
    D.to_csv(OUT / "round5_F_daily.csv")
    R.to_csv(OUT / "round5_F_cells.csv", index=False)
    (OUT / "round5_F_report.txt").write_text("\n".join(L) + "\n")


# ------------------------------------------------------------------ S: session fades
S_CELLS = [("S1", (-300, 180), (180, 210)), ("S1", (-300, 180), (180, 240)),
           ("S2", (180, 480), (480, 510)), ("S2", (180, 480), (480, 540)),
           ("S3", (180, 570), (570, 600)),
           ("S4", (570, 900), (900, 930)), ("S4", (570, 900), (900, 960)),
           ("S5", (480, 960), (960, 990))]


def month_end_days(idx: pd.DatetimeIndex, traded: pd.Series) -> pd.Series:
    d = traded[traded].index
    last = pd.Series(d, index=d).groupby([d.year, d.month]).max()
    return pd.Series(idx.isin(last.values), index=idx)


def run_sessions():
    C = Costs()
    out("=" * 110 + "\nROUND 5 S: session fades (two-sided)")
    G, rows, Gm, mrows, SWT = {}, [], {}, [], {}
    for sym in SYMS:
        D = load_oanda(sym)
        S, _ = load_switch("raw", sym)
        for fam, sig, tr in S_CELLS:
            key = f"{sym}|{fam}|{hm(sig[0])}-{hm(sig[1])}|{hm(tr[0])}-{hm(tr[1])}"
            t = table(D, sig, tr)
            G[key] = t.pnl
            a_, m_, b_ = st(pre(t.pnl)), st(mid(t.pnl)), st(post(t.pnl))
            side = 1.0 if (a_["t"] or 0) >= 0 else -1.0
            cr, real = C.cost("raw", sym, *tr); cc, _ = C.cost("classic", sym, *tr)
            sw = np.nan
            if S is not None:
                ps = (table(S, sig, tr).pnl * side).dropna(); ps = ps[ps != 0]
                sw = float(ps.mean() - cr) if len(ps) >= 5 else np.nan
            rows.append(dict(cell=key, sym=sym, fam=fam, n_pre=a_["n"], bp_pre=a_["bp"], t_pre=a_["t"], t_1923=m_["t"],
                             bp_24=b_["bp"], t_24=b_["t"], side="REV" if side > 0 else "CONT", cost_raw=cr, cost_cls=cc,
                             real_cost=real, net_24_raw=side * b_["bp"] - cr, net_24_cls=side * b_["bp"] - cc, sw_net_raw=sw))
        if sym in FX + ["XAUUSD", "XAUEUR"]:
            t = table(D, (600, 660), (660, 690))
            me = month_end_days(t.index, t.pnl.notna())
            key = f"{sym}|S6|month-end 10:00-11:00|11:00-11:30"
            Gm[key] = t.pnl.where(me, 0.0).where(t.pnl.notna())
            a_, m_, b_ = st(pre(Gm[key])), st(mid(Gm[key])), st(post(Gm[key]))
            allday = st(pre(t.pnl))
            cr, _ = C.cost("raw", sym, 660, 690); cc, _ = C.cost("classic", sym, 660, 690)
            side = 1.0 if (a_["t"] or 0) >= 0 else -1.0
            mrows.append(dict(cell=key, n_pre=a_["n"], bp_pre=a_["bp"], t_pre=a_["t"], t_1923=m_["t"], n_24=b_["n"],
                              bp_24=b_["bp"], t_24=b_["t"], allday_bp_pre=allday["bp"], allday_t_pre=allday["t"],
                              cost_raw=cr, net_24_raw=side * b_["bp"] - cr, net_24_cls=side * b_["bp"] - cc))
        del D, S; gc.collect()
    R = pd.DataFrame(rows)
    thr95, best, mx = family_null(G, two_sided=True, seed=20261217)
    sgn = np.sign(R.t_pre)
    R["PASS"] = ((R.t_pre.abs() > thr95) & (np.sign(R.t_1923) == sgn) & (np.sign(R.t_24) * sgn * R.t_24.abs() >= 1.65)
                 & (R.net_24_raw > 0) & (R.sw_net_raw.fillna(0) >= 0))
    R["PROP_READY"] = R.PASS & (R.net_24_cls > 0)
    out(f"  family S1-S5: {len(R)} cells, pre-2024 null 95% max-|t| {thr95:.2f}, best {best:.2f}, p {(mx >= best).mean():.3f}")
    out(f"  significant pre-2024: {int((R.t_pre.abs() > thr95).sum())} "
        f"(REV {int((R.t_pre > thr95).sum())}, CONT {int((R.t_pre < -thr95).sum())})")
    out(R.sort_values("t_pre", key=abs, ascending=False).head(60).to_string(index=False, float_format=lambda v: f"{v:+.2f}"))
    out(f"\n  PASS: {R[R.PASS].cell.tolist()}\n  PROP_READY (classic cost): {R[R.PROP_READY].cell.tolist()}")
    M = pd.DataFrame(mrows)
    m95, mb, mmx = family_null(Gm, two_sided=True, seed=20261218)
    M["PASS"] = ((M.t_pre.abs() > m95) & (np.sign(M.t_1923) == np.sign(M.t_pre)) & (M.net_24_raw > 0))
    out(f"\n  S6 month-end fix: 13 cells, null 95% {m95:.2f}, best {mb:.2f}, p {(mmx >= mb).mean():.3f}")
    out(M.to_string(index=False, float_format=lambda v: f"{v:+.2f}"))
    # descriptive: Friday / month-end splits on the top-5 pre cells, UTC placebo for passing cells
    out("\n  DESCRIPTIVE (no selection): top-5 pre-2024 |t| cells")
    for _, r in R.reindex(R.t_pre.abs().sort_values(ascending=False).index).head(5).iterrows():
        p = pre(G[r.cell]).dropna(); s = np.sign(r.t_pre)
        fri = p.index.dayofweek == 4
        me = month_end_days(p.index, p != 0).values
        out(f"   {r.cell}: Fri {st(p[fri] * s)['bp']:+.2f}bp (t {st(p[fri] * s)['t']:+.1f}) vs other {st(p[~fri] * s)['bp']:+.2f} | "
            f"month-end {st(p[me] * s)['bp']:+.2f} (n {st(p[me])['n']}) vs other {st(p[~me] * s)['bp']:+.2f}")
    for _, r in R[R.PASS].iterrows():
        sym, fam, sg, tr = r.cell.split("|")
        f = lambda x: int(x[:2]) * 60 + int(x[3:])  # noqa: E731
        s0, s1 = (f(x) for x in sg.split("-")); t0, t1 = (f(x) for x in tr.split("-"))
        if s0 > s1:
            s0 -= 1440
        D = load_oanda(sym)
        tp = table(D, (s0 - 60, s1 - 60), (t0 - 60, t1 - 60))
        tp = tp[[not pd.Timestamp(d).tz_localize(NY).dst() for d in tp.index]]
        out(f"   UTC placebo {r.cell} (winter, 1h earlier): {st(pre(tp.pnl) * np.sign(r.t_pre))['bp']:+.2f}bp t {st(pre(tp.pnl) * np.sign(r.t_pre))['t']:+.1f}")
        del D; gc.collect()
    keys = cluster_pick(G, R[R.PASS].cell.tolist(), dict(zip(R.cell, R.t_pre)))
    sign = {k: float(np.sign(t)) for k, t in zip(R.cell, R.t_pre)}
    out(f"  basket S: {keys}")
    D = pd.DataFrame({"S_raw": daily_basket(G, keys, dict(zip(R.cell, R.cost_raw)), sign),
                      "S_cls": daily_basket(G, keys, dict(zip(R.cell, R.cost_cls)), sign)})
    D.to_csv(OUT / "round5_S_daily.csv")
    R.to_csv(OUT / "round5_S_cells.csv", index=False); M.to_csv(OUT / "round5_S6_cells.csv", index=False)
    (OUT / "round5_S_report.txt").write_text("\n".join(L) + "\n")


# ------------------------------------------------------------------ portfolio
def run_portfolio():
    import scripts.rev15_panel as panel
    out("=" * 110 + "\nROUND 5 PORTFOLIO: survivors vs BOOK+NAS+REV_B (one account for external funding)")
    D = pd.read_csv(OUT / "round3_daily.csv", index_col=0, parse_dates=True)[["BOOK", "NAS", "REV_B", "REV_B_GOAT"]]
    for f in ("round5_F_daily.csv", "round5_S_daily.csv"):
        if (OUT / f).exists():
            x = pd.read_csv(OUT / f, index_col=0, parse_dates=True)
            if len(x.columns) and x.abs().sum().sum() > 0:
                D = D.join(x, how="left")
    D = D.fillna(0.0)
    add = [c for c in D.columns if c[:2] in ("F_", "S_")]
    if not add:
        out("  no survivors in F or S: nothing to combine.")
        (OUT / "round5_portfolio.txt").write_text("\n".join(L) + "\n"); return
    out("  correlation:\n" + D.corr().round(3).to_string())
    sr = lambda s: s.mean() / s.std() * np.sqrt(252)  # noqa: E731
    eqr = lambda cols: (D[cols] / D[cols].std()).mean(axis=1)  # noqa: E731
    base = eqr(["BOOK", "NAS", "REV_B"])
    combos = {"BOOK+NAS+REV_B": ["BOOK", "NAS", "REV_B"]}
    for c in add:
        combos[f"BOOK+NAS+REV_B+{c}"] = ["BOOK", "NAS", "REV_B", c]
    for tag in ("raw", "cls"):
        cs = [c for c in add if c.endswith(tag)]
        if len(cs) > 1:
            combos[f"BOOK+NAS+REV_B+{'+'.join(cs)}"] = ["BOOK", "NAS", "REV_B"] + cs
    for k, cols in combos.items():
        s = eqr(cols); pt, _ = paired_t(s, base)
        out(f"  {k:<44} Sharpe {sr(s):+.2f} | 2024+ {sr(s[s.index >= '2024-01-01']):+.2f} | vs BOOK+NAS+REV_B paired t {pt:+.2f}")
    best = max(combos, key=lambda k: sr(eqr(combos[k])))
    out(f"\n  100K account (10K max DD, 5K daily) for BOOK+NAS+REV_B and the best: {best}")
    panel.L = L
    panel.acct(base, "BOOK+NAS+REV_B")
    if best != "BOOK+NAS+REV_B":
        panel.acct(eqr(combos[best]), best)
    (OUT / "round5_portfolio.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    {"fx": run_fx, "sessions": run_sessions, "portfolio": run_portfolio}[sys.argv[1]]()
