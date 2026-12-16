#!/usr/bin/env python3
"""NY-15:00 reversal research lab, round 1 (families E1-E8 of data/v5_runs/reversal15/PREREG.md).

Base rule (§3ft): fade the NY 15:00-16:00 bar from 16:00, exit at 16:50 (close of the 16:45 M5 bar); a doji
(body < 10% of range) means no trade. All data are OANDA M5 on the NEW YORK clock.

Selection uses 2006-2023 only. The 2024+ result of EVERY cell is printed, because 2024+ was already opened
once for the base rule. The live forward test (magic 360642) is the true holdout.

    python scripts/rev15_lab.py            # all families -> data/v5_runs/reversal15/lab_report.txt
    python scripts/rev15_lab.py --only E5 E8
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.evaluation.controls import family_p, paired_t, random_filter_pctile  # noqa: E402

warnings.filterwarnings("ignore")
PANEL = ROOT / "data" / "oanda_hf" / "5"
OUT = ROOT / "data" / "v5_runs" / "reversal15"
NY = ZoneInfo("America/New_York")
PRE_END, P1_END = pd.Timestamp("2024-01-01"), pd.Timestamp("2019-01-01")
GOAT_XAU, RAW_XAU = 0.9, 0.55
# round-trip bp at NY 16:00-16:50: live Switch raw-account M1 median spread (2026-10..12) + assumed commission
COST = {"XAUUSD": 0.55, "XAGUSD": 6.8, "XAUEUR": 1.4, "EURUSD": 0.6, "GBPUSD": 0.6, "USDJPY": 0.6, "AUDUSD": 0.6,
        "USDCAD": 0.7, "USDCHF": 0.7, "NZDUSD": 0.6, "EURJPY": 1.0, "GBPJPY": 1.2, "EURGBP": 0.85, "AUDJPY": 1.2,
        "BTCUSD": 2.8, "SPX500USD": 0.55, "US30USD": 0.3, "NAS100USD": 0.3, "US2000USD": 1.1, "UK100GBP": 4.6,
        "DE30EUR": 2.3, "JP225USD": 11.4, "AU200AUD": 2.3, "WTICOUSD": 2.4, "BCOUSD": 8.8}
SYMS = list(COST)
GROUPS = {"USD": {"EURUSD": -1, "GBPUSD": -1, "AUDUSD": -1, "NZDUSD": -1, "USDJPY": 1, "USDCAD": 1, "USDCHF": 1},
          "EQ": {"SPX500USD": 1, "NAS100USD": 1, "US30USD": 1, "US2000USD": 1},
          "METALS": {"XAUUSD": 1, "XAGUSD": 1}, "OIL": {"WTICOUSD": 1, "BCOUSD": 1}}
L: list[str] = []


def out(s: str = "") -> None:
    print(s)
    L.append(s)


# ------------------------------------------------------------------ data: (day x 5-min slot) matrices
_cache: dict = {}


def load(sym: str) -> dict:
    if sym in _cache:
        return _cache[sym]
    d = pd.read_parquet(PANEL / f"{sym}.parquet")
    d = d[(d.high > 0) & (d.low > 0)]
    ny = pd.to_datetime(d.time, unit="s", utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    day, slot = ny.dt.normalize(), (ny.dt.hour * 60 + ny.dt.minute) // 5
    M = {}
    for k in ("open", "high", "low", "close"):
        M[k] = pd.DataFrame({"d": day.values, "s": slot.values, "v": d[k].values}).pivot_table(
            index="d", columns="s", values="v", aggfunc="first").reindex(columns=range(288))
    days = M["open"].index
    keep = days.dayofweek < 5
    r = {k: v[keep].values for k, v in M.items()}
    r["days"] = days[keep]
    _cache[sym] = r
    return r


def win(D: dict, t0: int, t1: int):
    """open/high/low/close of the window [t0, t1) minutes-of-day (bar starts t0 .. t1-5)."""
    a, b = t0 // 5, t1 // 5
    o, c = D["open"][:, a], D["close"][:, b - 1]
    h, l = np.nanmax(D["high"][:, a:b], axis=1), np.nanmin(D["low"][:, a:b], axis=1)
    return o, h, l, c


def table(sym: str, sig=(900, 960), trade=(960, 1010)) -> pd.DataFrame:
    D = load(sym)
    o, h, l, c = win(D, *sig)
    to, _, _, tc = win(D, *trade)
    t = pd.DataFrame({"o": o, "h": h, "l": l, "c": c, "to": to, "tc": tc}, index=D["days"])
    t["rng"] = t.h - t.l
    t["s15"] = t.c / t.o - 1
    t["body"] = (t.c - t.o).abs() / t.rng
    t["T"] = (t.tc / t.to - 1) * 1e4
    t["atr_bp"] = (t.rng / t.o * 1e4).rolling(20, min_periods=10).mean().shift(1)
    t["z15"] = t.s15 * 1e4 / t.atr_bp
    t["pos"] = np.where(t.body >= 0.10, -np.sign(t.s15), 0.0)
    ok = t[["o", "c", "to", "tc"]].notna().all(axis=1) & (t.rng > 0) & t.atr_bp.notna()
    t.loc[~ok, "pos"] = np.nan
    t["pnl"] = t.pos * t["T"]
    return t


def stats(pnl: pd.Series, cost: float = 0.0) -> dict:
    x = pnl.dropna()
    tr = x[x != 0]
    n = len(tr)
    if n < 5:
        return dict(n=n, bp=np.nan, net=np.nan, t=np.nan, hit=np.nan, sr=np.nan, srn=np.nan)
    daily = x
    net = daily - np.where(daily != 0, cost, 0)
    return dict(n=n, bp=tr.mean(), net=tr.mean() - cost, t=tr.mean() / tr.std() * np.sqrt(n), hit=(tr > 0).mean(),
                sr=daily.mean() / daily.std() * np.sqrt(252), srn=net.mean() / net.std() * np.sqrt(252))


def fmt(s: dict) -> str:
    return (f"n {s['n']:>5} gross {s['bp']:+6.2f}bp net {s['net']:+6.2f} t {s['t']:+6.2f} hit {s['hit']:.3f} "
            f"SR {s['sr']:+5.2f} netSR {s['srn']:+5.2f}")


def periods(t: pd.DataFrame, col: str = "pnl", cost: float = 0.0) -> str:
    p = t[col]
    return " | ".join(f"{lab}: {fmt(stats(p[m], cost))}" for lab, m in
                      (("2006-18", p.index < P1_END), ("2019-23", (p.index >= P1_END) & (p.index < PRE_END)),
                       ("2024+", p.index >= PRE_END)))


def pre(x):
    return x[x.index < PRE_END]


def post(x):
    return x[x.index >= PRE_END]


# ------------------------------------------------------------------ families
def E1():
    out("=" * 100 + "\nE1 BASE REPLICATION (XAUUSD, fade 15:00 bar, 16:00 -> 16:50)")
    t = table("XAUUSD")
    for lab, c in (("Goat 0.90bp", GOAT_XAU), ("raw 0.55bp", RAW_XAU)):
        out(f"  cost {lab}")
        for per, m in (("2006-18", t.index < P1_END), ("2019-23", (t.index >= P1_END) & (t.index < PRE_END)), ("2024+", t.index >= PRE_END)):
            out(f"    {per}: {fmt(stats(t.pnl[m], c))}")
    out("  by year (gross bp, t):  " + "  ".join(f"{y}:{g.pnl[g.pnl != 0].mean():+.1f}/{stats(g.pnl)['t']:+.1f}"
                                              for y, g in t.groupby(t.index.year)))


def E2():
    out("=" * 100 + "\nE2 TIMING GRID (XAUUSD) - all 20 cells; family p on pre-2024 gross (reality check)")
    sigs = {"14:00-16": (840, 960), "15:00-16": (900, 960), "15:30-16": (930, 960), "15:45-16": (945, 960), "15:00-15:30": (900, 930)}
    trs = {"16:00-16:15": (960, 975), "16:00-16:30": (960, 990), "16:00-16:50": (960, 1010), "16:05-16:50": (965, 1010)}
    G = {}
    for sn, sg in sigs.items():
        for tn, tw in trs.items():
            t = table("XAUUSD", sg, tw)
            G[f"{sn} -> {tn}"] = t.pnl
            out(f"  {sn:>12} -> {tn}: PRE {fmt(stats(pre(t.pnl), RAW_XAU))} || 2024+ {fmt(stats(post(t.pnl), RAW_XAU))}")
    A = pd.DataFrame(G).dropna()
    fp = family_p(pre(A).fillna(0).values)
    out(f"  family (pre-2024 gross): best t {fp['t_gross_max']:.2f}, null95 {fp['null95']:.2f}, p {fp['p_gross']:.3f}")
    pre_best = max(G, key=lambda k: stats(pre(G[k]))["t"])
    out(f"  best pre-2024 cell: {pre_best} -> its 2024+: {fmt(stats(post(G[pre_best]), RAW_XAU))}")


def E3():
    out("=" * 100 + "\nE3 MECHANISM (descriptive; mean gross bp per trade, t)")
    t = table("XAUUSD")
    t = t[t.pnl.notna() & (t.pos != 0)]
    dst = pd.Series([bool(pd.Timestamp(d).tz_localize(NY).dst()) for d in t.index], index=t.index)
    for lab, g in (("summer (EDT)", t[dst]), ("winter (EST)", t[~dst])):
        out(f"  {lab}: PRE {fmt(stats(pre(g.pnl)))} || 2024+ {fmt(stats(post(g.pnl)))}")
    # fixed-UTC alternative: in winter the same UTC hour (19:00-20:00 UTC) is NY 14:00-15:00
    tw = table("XAUUSD", (840, 900), (900, 950))
    tw = tw[[not pd.Timestamp(d).tz_localize(NY).dst() for d in tw.index]]
    out(f"  UTC-anchored alternative in winter (NY 14:00 bar faded 15:00-15:50): PRE {fmt(stats(pre(tw.pnl)))}")
    out("  day of week (PRE): " + "  ".join(f"{d}:{g.pnl.mean():+.2f}/{stats(g.pnl)['t']:+.1f}" for d, g in pre(t).groupby(pre(t).index.dayofweek)))
    q = pd.qcut(pre(t).z15.abs(), 5, labels=False)
    out("  |ret15|/ATR quintile (PRE, gross bp | ATR-units): " + "  ".join(
        f"Q{k + 1}:{g.pnl.mean():+.2f}|{(g.pnl / g.atr_bp).mean():+.3f}" for k, g in pre(t).groupby(q)))
    D = load("XAUUSD")
    o_day = D["open"][:, 0]                       # 00:00 NY open as the day's anchor (Asia/London inside)
    day_ret = pd.Series(D["open"][:, 900 // 5] / o_day - 1, index=D["days"]).reindex(t.index)
    same = np.sign(day_ret) == np.sign(t.s15)
    for lab, m in (("15:00 bar WITH the day's move", same), ("15:00 bar AGAINST the day's move", ~same)):
        out(f"  {lab}: PRE {fmt(stats(pre(t.pnl[m])))} || 2024+ {fmt(stats(post(t.pnl[m])))}")


def E4():
    out("=" * 100 + "\nE4 FILTERS vs a same-count RANDOM drop (PRE score = mean gross bp; 1000 draws)")
    t = table("XAUUSD")
    t = t[t.pnl.notna() & (t.pos != 0)].copy()
    D = load("XAUUSD")
    day_ret = pd.Series(D["open"][:, 900 // 5] / D["open"][:, 0] - 1, index=D["days"]).reindex(t.index)
    clz = (t.c - t.l) / t.rng
    uw, lw = (t.h - t[["o", "c"]].max(axis=1)) / t.rng, (t[["o", "c"]].min(axis=1) - t.l) / t.rng
    atr_pct = t.atr_bp.rolling(250, min_periods=60).rank(pct=True)
    F = {"big bar |z15| > 1": t.z15.abs() > 1.0,
         "high vol (ATR pctile > 0.5)": atr_pct > 0.5,
         "against the day's move": np.sign(day_ret) != np.sign(t.s15),
         "close at extreme (CLZ <1/3 or >2/3)": (clz < 1 / 3) | (clz > 2 / 3),
         "no rejection wick (trend bar)": np.where(t.s15 > 0, uw < 0.2, lw < 0.2).astype(bool)}
    P = pre(t)
    pool = np.arange(len(P))
    for name, m in F.items():
        m = pd.Series(m, index=t.index).fillna(False).astype(bool)
        mp = m[P.index].values
        obs = P.pnl.values[mp].mean()
        rf = random_filter_pctile(lambda idx: P.pnl.values[idx].mean(), pool, int(mp.sum()), obs)
        out(f"  {name:<38} keep {mp.mean():.0%} PRE {obs:+.2f}bp (all {P.pnl.mean():+.2f}) random pctile {rf['pctile']:.0f} "
            f"|| 2024+ kept {post(t.pnl[m]).mean():+.2f} vs all {post(t.pnl).mean():+.2f}")


def E5():
    out("=" * 100 + "\nE5 CROSS-ASSET: same rule on 25 instruments (cost = live raw 16:00 spread + commission)")
    rows, S = [], {}
    for s in SYMS:
        try:
            t = table(s)
        except Exception as e:  # noqa: BLE001
            out(f"  {s}: load failed {e}"); continue
        a, b = stats(pre(t.pnl), COST[s]), stats(post(t.pnl), COST[s])
        u = (t.pnl / t.atr_bp)
        rows.append((s, a["n"], a["bp"], a["t"], pre(u).mean(), b["n"], b["bp"], b["t"], post(u).mean(), COST[s], b["net"]))
        S[s] = t
    df = pd.DataFrame(rows, columns=["sym", "n_pre", "bp_pre", "t_pre", "atr_pre", "n_24", "bp_24", "t_24", "atr_24", "cost", "net_24"])
    out(df.sort_values("t_pre", ascending=False).to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
    sel = df[df.t_pre >= 2].sym.tolist()
    out(f"  selected PRE (t >= 2): {sel}")
    if sel:
        # equal risk: each leg's daily pnl scaled to unit ATR, net of its cost in ATR units
        legs = {s: (S[s].pnl - np.where(S[s].pnl.fillna(0) != 0, COST[s], 0)) / S[s].atr_bp for s in sel}
        B = pd.DataFrame(legs).fillna(0).mean(axis=1)
        g = pd.DataFrame({s: S[s].pnl / S[s].atr_bp for s in sel}).fillna(0).mean(axis=1)
        xg = S["XAUUSD"]
        x = ((xg.pnl - np.where(xg.pnl.fillna(0) != 0, COST["XAUUSD"], 0)) / xg.atr_bp).fillna(0)
        sr = lambda v: v.mean() / v.std() * np.sqrt(252)  # noqa: E731
        out(f"  BASKET ({len(sel)} legs) gross SR PRE {sr(pre(g)):+.2f} 2024+ {sr(post(g)):+.2f} | net SR PRE {sr(pre(B)):+.2f} "
            f"2024+ {sr(post(B)):+.2f} || gold alone net SR PRE {sr(pre(x)):+.2f} 2024+ {sr(post(x)):+.2f}")
        C = pd.DataFrame({s: S[s].pnl / S[s].atr_bp for s in sel}).dropna(how="all")
        out(f"  mean pairwise corr of legs (PRE): {pre(C).corr().values[np.triu_indices(len(sel), 1)].mean():+.3f}")
    return S


def E6():
    out("=" * 100 + "\nE6 SIZING: position = -clip(z15, -2, 2) vs sign (matched-vol paired t, gross)")
    t = table("XAUUSD")
    t = t[t.pnl.notna()]
    lin = -t.z15.clip(-2, 2) * t["T"] * (t.body >= 0.1)
    for lab, f in (("PRE", pre), ("2024+", post)):
        pt, n = paired_t(f(lin), f(t.pnl))
        out(f"  {lab}: linear SR {f(lin).mean() / f(lin).std() * 15.87:+.2f} vs sign SR {f(t.pnl).mean() / f(t.pnl).std() * 15.87:+.2f}, paired t {pt:+.2f} (n {n})")


def features(sym: str) -> pd.DataFrame:
    D = load(sym)
    t = table(sym)
    f = pd.DataFrame(index=t.index)
    f["z15"] = t.z15
    f["body"] = t.body * np.sign(t.s15)
    f["clz"] = (t.c - t.l) / t.rng
    f["uw"] = (t.h - t[["o", "c"]].max(axis=1)) / t.rng
    f["lw"] = (t[["o", "c"]].min(axis=1) - t.l) / t.rng
    for lab, (a, b) in {"z14": (840, 900), "z13": (780, 840), "z1545": (945, 960), "zday": (0, 900)}.items():
        o, _, _, c = win(D, a, b)
        f[lab] = pd.Series((c / o - 1) * 1e4, index=D["days"]).reindex(t.index) / t.atr_bp
    f["rng15"] = t.rng / t.o * 1e4 / t.atr_bp
    f["atr_pct"] = t.atr_bp.rolling(250, min_periods=60).rank(pct=True)
    f["dow"] = t.index.dayofweek
    f["y"] = t["T"] / t.atr_bp                    # target: 16:00-16:50 return in ATR units
    f["Tbp"] = t["T"]
    f["base"] = t.pnl
    return f.replace([np.inf, -np.inf], np.nan).dropna(subset=["z15", "y", "base"])


def E7():
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import LogisticRegression, Ridge
    out("=" * 100 + "\nE7 ML: expanding yearly walk-forward from 2010, position = sign(prediction); vs base on the same days")
    X_cols = ["z15", "body", "clz", "uw", "lw", "z14", "z13", "z1545", "zday", "rng15", "atr_pct", "dow"]
    gold = features("XAUUSD").dropna()
    pooled = pd.concat([features(s).dropna().assign(sym=s) for s in SYMS if s != "BTCUSD"], axis=0)
    models = {"ridge": lambda: Ridge(alpha=10.0),
              "logit": lambda: LogisticRegression(C=0.1, max_iter=500),
              "hgb": lambda: HistGradientBoostingRegressor(max_depth=3, learning_rate=0.03, max_iter=200, min_samples_leaf=200)}
    for train_set, lab in ((gold, "gold-only"), (pooled, "pooled 24")):
        for mn, mk in models.items():
            pnl = pd.Series(np.nan, index=gold.index)
            for y in range(2010, gold.index.year.max() + 1):
                tr = train_set[train_set.index.year < y]
                te = gold[gold.index.year == y]
                if len(te) == 0:
                    continue
                mdl = mk()
                yy = (tr.y > 0).astype(int) if mn == "logit" else tr.y.clip(-5, 5)
                mdl.fit(tr[X_cols].values, yy)
                p = mdl.predict_proba(te[X_cols].values)[:, 1] - 0.5 if mn == "logit" else mdl.predict(te[X_cols].values)
                pnl[te.index] = np.sign(p) * te.Tbp
            base = gold.base[pnl.notna()]
            pnl = pnl.dropna()
            msg = []
            for per, f in (("2010-23", lambda s: s[s.index < PRE_END]), ("2024+", post)):
                pt, _ = paired_t(f(pnl), f(base))
                a, b = stats(f(pnl), RAW_XAU), stats(f(base), RAW_XAU)
                msg.append(f"{per}: ML {a['bp']:+.2f}bp SR {a['sr']:+.2f} vs base {b['bp']:+.2f}bp SR {b['sr']:+.2f} paired t {pt:+.2f}")
            out(f"  {lab:<10} {mn:<5} " + " || ".join(msg))


def E8(S: dict | None = None):
    out("=" * 100 + "\nE8 CROSS-PAIR: A's 15:00 bar (z) -> B's 16:00-16:50 return (ATR units); max-|z| null over the matrix")
    S = S or {s: table(s) for s in SYMS}
    Z = pd.DataFrame({s: S[s].z15 for s in S})
    Y = pd.DataFrame({s: S[s]["T"] / S[s].atr_bp for s in S})
    idx = Z.index.intersection(Y.index)
    Z, Y = Z.loc[idx], Y.loc[idx]

    def corr_z(z, y):
        m = z.notna() & y.notna()
        n = m.sum()
        if n < 200:
            return np.nan, n
        r = np.corrcoef(z[m], y[m])[0, 1]
        return r * np.sqrt(n), n

    syms = list(S)
    Zp, Yp = pre(Z), pre(Y)
    obs = {}
    for a in syms:
        for b in syms:
            if a != b:
                obs[(a, b)] = corr_z(Zp[a], Yp[b])[0]
    rng = np.random.default_rng(2026121608)
    mx = []
    for _ in range(200):
        k = rng.integers(100, len(Yp) - 100)
        Ys = Yp.apply(lambda c: pd.Series(np.roll(c.values, k), index=c.index))
        best = 0
        for a in syms:
            za = Zp[a]
            for b in syms:
                if a != b:
                    v = corr_z(za, Ys[b])[0]
                    if np.isfinite(v):
                        best = max(best, abs(v))
        mx.append(best)
    thr = float(np.quantile(mx, 0.95))
    ser = pd.Series(obs).dropna()
    out(f"  {len(ser)} pairs; null 95% max|z| {thr:.2f}; best |z| {ser.abs().max():.2f}")
    top = ser.reindex(ser.abs().sort_values(ascending=False).index)[:20]
    Zh, Yh = post(Z), post(Y)
    for (a, b), z in top.items():
        zh = corr_z(Zh[a], Yh[b])[0]
        flag = "SURVIVES" if abs(z) > thr and np.sign(zh) == np.sign(z) else ""
        out(f"  {a:>10} 15h -> {b:<10} 16h  PRE z {z:+6.2f}  2024+ z {zh:+6.2f}  {flag}")
    own = {s: corr_z(Zp[s], Yp[s])[0] for s in syms}
    out("  own-instrument reversal z (PRE), for scale: " + "  ".join(f"{s}:{v:+.1f}" for s, v in sorted(own.items(), key=lambda kv: kv[1])[:10]))
    # group factors
    F = {}
    for g, w in GROUPS.items():
        cols = [s for s in w if s in Z]
        F[g] = sum(Z[s] * w[s] for s in cols) / len(cols)
    F = pd.DataFrame(F)
    out("  GROUP factor 15h -> instrument 16h (PRE z | 2024+ z), strongest 12:")
    gz = {(g, b): corr_z(pre(F[g]), Yp[b])[0] for g in F for b in syms}
    gs = pd.Series(gz).dropna()
    for (g, b), z in gs.reindex(gs.abs().sort_values(ascending=False).index)[:12].items():
        out(f"    {g:>6} -> {b:<10} PRE z {z:+6.2f}  2024+ z {corr_z(post(F[g]), Yh[b])[0]:+6.2f}")
    # gold reversal conditioned on groups and on the idiosyncratic part of gold's 15:00 move
    t = S["XAUUSD"]
    g = t[t.pnl.notna() & (t.pos != 0)].join(F)
    for grp in ("USD", "EQ"):
        same = np.sign(g[grp]) == np.sign(g.z15) * (-1 if grp == "USD" else 1)   # gold usually moves against USD
        out(f"  gold reversal when gold's 15h move is {'confirmed' :<9} by {grp}: PRE {pre(g.pnl[same]).mean():+.2f}bp (n {same[g.index < PRE_END].sum()}) "
            f"| unconfirmed {pre(g.pnl[~same]).mean():+.2f}bp || 2024+ {post(g.pnl[same]).mean():+.2f} | {post(g.pnl[~same]).mean():+.2f}")
    gp = pre(g).dropna(subset=["USD", "EQ"])
    Xb = np.column_stack([np.ones(len(gp)), gp.USD, gp.EQ])
    beta = np.linalg.lstsq(Xb, gp.z15.values, rcond=None)[0]
    gg = g.dropna(subset=["USD", "EQ"])
    resid = gg.z15 - (beta[0] + beta[1] * gg.USD + beta[2] * gg.EQ)
    pos_res = -np.sign(resid) * (gg.body >= 0.1)
    pnl_res = pos_res * gg["T"]
    out(f"  idiosyncratic gold move (beta USD {beta[1]:+.2f}, EQ {beta[2]:+.2f}, fitted PRE): fade the RESIDUAL")
    for lab, f in (("PRE", pre), ("2024+", post)):
        pt, _ = paired_t(f(pnl_res), f(gg.pnl))
        out(f"    {lab}: residual-fade {f(pnl_res).mean():+.2f}bp SR {stats(f(pnl_res))['sr']:+.2f} vs raw-fade {f(gg.pnl).mean():+.2f}bp "
            f"SR {stats(f(gg.pnl))['sr']:+.2f}, paired t {pt:+.2f}")


def E9():
    """Candidate variants built from E2-E8 hints. Selected on what PRE showed; 2024+ is the (burned) check."""
    from sklearn.linear_model import Ridge
    out("=" * 100 + "\nE9 CANDIDATES on XAUUSD (paired t vs BASE on the same days; net at raw 0.55 / Goat 0.90)")
    X = {s: table(s) for s in ("XAUUSD", "XAUEUR", "XAGUSD")}
    X30 = {s: table(s, trade=(960, 990)) for s in ("XAUUSD",)}
    g, e, ag = X["XAUUSD"], X["XAUEUR"].reindex(X["XAUUSD"].index), X["XAGUSD"].reindex(X["XAUUSD"].index)
    T50, T30 = g["T"], X30["XAUUSD"]["T"]
    ok = g.pos.notna()
    metals = pd.concat([g.z15, ag.z15], axis=1).mean(axis=1)
    usd = None
    try:
        F = {k: table(k).z15 * w for k, w in GROUPS["USD"].items()}
        usd = pd.DataFrame(F).reindex(g.index).mean(axis=1)
    except Exception:  # noqa: BLE001
        pass
    big = g.z15.abs() > 1.0
    V = {
        "BASE  sign(gold 15h), exit 16:50": g.pnl,
        "exit 16:30": g.pos * T30,
        "signal = XAUEUR 15h (fade), exit 16:50": -np.sign(e.z15) * T50 * (e.body >= 0.1),
        "signal = METALS (XAU+XAG) 15h, exit 16:50": -np.sign(metals) * T50,
        "METALS signal, exit 16:30": -np.sign(metals) * T30,
        "big bar |z15|>1 only, exit 16:50": g.pnl.where(big, 0.0),
        "big bar |z15|>1 only, exit 16:30": (g.pos * T30).where(big, 0.0),
    }
    if usd is not None:
        unconf = np.sign(usd) == np.sign(g.z15)          # gold UP with USD UP = not explained by the dollar
        V["USD-unconfirmed only (gold and USD same sign), exit 16:50"] = g.pnl.where(unconf, 0.0)
        V["USD-unconfirmed only, exit 16:30"] = (g.pos * T30).where(unconf, 0.0)
    # ridge walk-forward (the E7 winner), exit 16:50 and 16:30
    f = features("XAUUSD").dropna()
    cols = ["z15", "body", "clz", "uw", "lw", "z14", "z13", "z1545", "zday", "rng15", "atr_pct", "dow"]
    pr = pd.Series(np.nan, index=f.index)
    coefs = []
    for y in range(2010, f.index.year.max() + 1):
        tr, te = f[f.index.year < y], f[f.index.year == y]
        if len(te):
            mdl = Ridge(alpha=10.0).fit(tr[cols].values, tr.y.clip(-5, 5))
            pr[te.index] = mdl.predict(te[cols].values)
            coefs.append(mdl.coef_)
    out("  ridge mean coefficients: " + "  ".join(f"{c}:{v:+.3f}" for c, v in zip(cols, np.mean(coefs, axis=0))))
    V["RIDGE walk-forward, exit 16:50"] = np.sign(pr).reindex(g.index) * T50
    V["RIDGE walk-forward, exit 16:30"] = np.sign(pr).reindex(g.index) * T30
    base = g.pnl[ok]
    for name, v in V.items():
        v = v.reindex(base.index)
        v = v[v.index.year >= 2010]
        b = base[base.index >= v.index[0]]
        row = []
        for per, fn in (("2010-23", pre), ("2024+", post)):
            pt, _ = paired_t(fn(v).fillna(0), fn(b).fillna(0))
            a = stats(fn(v))
            row.append(f"{per}: n {a['n']:>4} {a['bp']:+5.2f}bp t {a['t']:+5.2f} SR {a['sr']:+5.2f} "
                       f"netSR raw {stats(fn(v), RAW_XAU)['srn']:+5.2f} goat {stats(fn(v), GOAT_XAU)['srn']:+5.2f} vsBASE t {pt:+5.2f}")
        out(f"  {name:<58} " + " || ".join(row))


# ================================================================== ROUND 2 (PREREG round-2 section)
def _usd_factor(index) -> pd.Series:
    F = {k: table(k).z15 * w for k, w in GROUPS["USD"].items()}
    return pd.DataFrame(F).reindex(index).mean(axis=1)


def _compare(name: str, v: pd.Series, ref: pd.Series, ref_name: str) -> None:
    i = v.dropna().index.intersection(ref.dropna().index)
    i = i[i.year >= 2010]
    v, ref = v.reindex(i), ref.reindex(i)
    row = []
    for per, fn in (("2010-23", pre), ("2024+", post)):
        pt, _ = paired_t(fn(v), fn(ref))
        a = stats(fn(v))
        row.append(f"{per}: {a['bp']:+5.2f}bp SR {a['sr']:+5.2f} netSR raw {stats(fn(v), RAW_XAU)['srn']:+5.2f} "
                   f"goat {stats(fn(v), GOAT_XAU)['srn']:+5.2f} vs {ref_name} t {pt:+5.2f}")
    out(f"  {name:<44} " + " || ".join(row))


def _ridge_wf(f: pd.DataFrame, cols: list, alpha: float = 10.0) -> pd.Series:
    from sklearn.linear_model import Ridge
    pr = pd.Series(np.nan, index=f.index)
    for y in range(2010, f.index.year.max() + 1):
        tr, te = f[f.index.year < y].dropna(subset=cols + ["y"]), f[f.index.year == y].dropna(subset=cols)
        if len(te):
            pr[te.index] = Ridge(alpha=alpha).fit(tr[cols].values, tr.y.clip(-5, 5)).predict(te[cols].values)
    return pr


FULL = ["z15", "body", "clz", "uw", "lw", "z14", "z13", "z1545", "zday", "rng15", "atr_pct", "dow"]
CORE5 = ["z15", "z1545", "z13", "z14", "clz"]


def _round2_frame():
    g30 = table("XAUUSD", trade=(960, 990))
    f = features("XAUUSD")
    f["T30"] = g30["T"].reindex(f.index)
    f["y"] = f.T30 / (g30.atr_bp.reindex(f.index))           # round-2 target: the 16:00-16:30 return
    f["usd"] = _usd_factor(f.index)
    f["eur15"] = table("XAUEUR").z15.reindex(f.index)
    ag = features("XAGUSD")
    f["ag15"], f["ag1545"] = ag.z15.reindex(f.index), ag.z1545.reindex(f.index)
    base30 = (g30.pos * g30["T"]).reindex(f.index)
    return f, base30


def E10():
    out("=" * 100 + "\nE10 GOLD-SPECIFIC MOVE: fade z15 - beta*USD (beta expanding, no intercept), exit 16:30, vs EXIT-16:30 base")
    f, base30 = _round2_frame()
    pos = pd.Series(np.nan, index=f.index)
    betas = []
    for y in range(2010, f.index.year.max() + 1):
        tr = f[(f.index.year < y)].dropna(subset=["z15", "usd"])
        b = float((tr.z15 * tr.usd).sum() / (tr.usd ** 2).sum())
        betas.append(b)
        te = f[f.index.year == y]
        pos[te.index] = -np.sign(te.z15 - b * te.usd)
    out(f"  beta range {min(betas):+.2f}..{max(betas):+.2f}")
    _compare("fade gold-specific (resid) 16:30", pos * f.T30, base30, "EXIT1630")


def E11():
    out("=" * 100 + "\nE11 RIDGE ABLATION / EXTENSION (target 16:00-16:30), vs RIDGE-FULL 16:30")
    f, base30 = _round2_frame()
    P = {"CORE5": _ridge_wf(f, CORE5), "FULL": _ridge_wf(f, FULL),
         "FULL+X (usd, xaueur, xag)": _ridge_wf(f, FULL + ["usd", "eur15", "ag15", "ag1545"])}
    ref = np.sign(P["FULL"]) * f.T30
    _compare("FULL (reference) vs EXIT1630 base", ref, base30, "EXIT1630")
    for k, p in P.items():
        if k != "FULL":
            _compare(f"ridge {k}", np.sign(p) * f.T30, ref, "RIDGE-FULL")
    return f, P


def E12(fP=None):
    out("=" * 100 + "\nE12 RIDGE MAGNITUDE SIZING: pred / sd(past preds), clip +-2, vs sign (same FULL ridge)")
    f, P = fP or E11()
    for k in ("FULL", "FULL+X (usd, xaueur, xag)"):
        p = P[k]
        sd = p.expanding(min_periods=250).std().shift(1)
        w = (p / sd).clip(-2, 2)
        _compare(f"{k}: magnitude-sized", w * f.T30, np.sign(p) * f.T30, "SIGN")


def E13():
    out("=" * 100 + "\nE13 OTHER ANCHORS on gold: fade the 60 min before the anchor, hold anchor -> +30 min (raw cost)")
    anchors = {"03:00": 180, "08:30": 510, "09:30": 570, "10:00": 600, "11:00": 660, "13:30": 810, "15:00": 900, "16:00 (known)": 960}
    G = {}
    for name, a in anchors.items():
        t = table("XAUUSD", sig=(a - 60, a), trade=(a, a + 30))
        if "known" not in name:
            G[name] = t.pnl
        out(f"  {name:>13}: PRE {fmt(stats(pre(t.pnl), RAW_XAU))} || 2024+ {fmt(stats(post(t.pnl), RAW_XAU))}")
    A = pd.DataFrame(G).fillna(0)
    fp = family_p(pre(A).values)
    out(f"  family over the 7 new anchors (pre-2024 gross, one-sided reversal): best t {fp['t_gross_max']:.2f}, "
        f"null95 {fp['null95']:.2f}, p {fp['p_gross']:.3f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=["E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9"])
    a = ap.parse_args()
    S = None
    for e in a.only:
        if e == "E5":
            S = E5()
        elif e == "E8":
            E8(S)
        elif e == "E11":
            fP = E11()
        elif e == "E12":
            E12(locals().get("fP"))
        else:
            globals()[e]()
    OUT.mkdir(parents=True, exist_ok=True)
    tag = "_".join(a.only) if len(a.only) < 9 else "all"
    (OUT / f"lab_report_{tag}.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
