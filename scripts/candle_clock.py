#!/usr/bin/env python3
"""CANDLE CLOCK: what XAUUSD candles of each SHAPE do at each HOUR, with no ML at all.

User 2026-12-16: "Claude skills based on XAUUSD candle structures rather than trained ML, to study
candle behaviour in different hours and try to capture repeated behaviour". This is a counting
instrument with this repo's controls built in, so a repeated behaviour has to survive them first.

CLOCK. Every bar is stamped in NEW YORK local time (DST-aware), so a session sits at the same hour all
year. The trading day rolls at 17:00 NY. OANDA M5 is UTC epoch, converted with zoneinfo. The Switch
server clock is NY+7 (memory: mt5-server-clock-vs-host-clock). CALIBRATION is asserted rather than
assumed: the hour with the largest mean |return| must be NY 08-10 (the 08:30 / 10:00 releases) in BOTH feeds.

ALPHABET (fixed before any result; every feature is known at the bar's close):
    DIR   bull | bear | doji (body < 10% of range)
    BODY  spin (< 25%) | norm | maru (> 70%)            body / range
    WICK  UW | BW | LW      (upper - lower wick) / range > +0.25 | balanced | < -0.25
    SIZE  small (< 0.7) | norm | large (> 1.4)          range / trailing 60-day median range OF THE SAME HOUR
    REL   inside | outside | up | down                  vs the previous bar's high/low
    CLZ   low | mid | high                              close location in its own range, terciles
    SHAPE DIR x WICK (9 composite codes)
-> 28 levels x 24 hours = 672 cells per target.

TARGETS (from the NEXT bar's open; consecutive hours only, weekend and missing bars break the path):
    R1/R3/R6 return over the next 1/3/6 H1 bars, in units of the bar's trailing ATR (z test) and in bp (cost)
    VOL      log(next range / that hour's typical range), the non-directional behaviour
    FIRST    inside the next hour, does price break THIS bar's high before its low? Read off the M5 path,
             because H1 cannot tell the order of events (memory: order-of-events-needs-intraday).
             OANDA only: the Switch feed has no M5 here.

THE NULL IS THE HOUR, NOT ZERO. A cell's z is measured against ALL bars of the same hour, so "gold rises
in Asia" can never pass as a candle behaviour (memory: xau-drift-baseline-inverts-3r).
    z = (sum_cell(y) - n * mean_hour) / (sd_hour * sqrt(n))

PRE-REGISTERED PASS BAR (all four required):
    1 DISCOVERY (< 2019) |z| above the 95th percentile of the MAX |z| over all 672 cells, in a null that
      circularly shifts the target against the codes WITHIN each hour (200 draws, one null per target)
    2 VALIDATION (2019-2023): same sign and |z| >= 2
    3 SECOND FEED (Switch H1 2016-2023): same sign and |z| >= 1 (R*, VOL only)
    4 at least 20 fires per year in discovery
HOLDOUT 2024+ is LOCKED. `--open-holdout` prints it once and writes holdout_opened.log; a second open
needs --force and is stamped as such.

CLASSES: DIRECTIONAL-TRADEABLE (|excess bp| and the raw bp in the trade's direction both exceed the
round-trip cost, Goat XAU $0.34 ~ 0.9bp by default) | DIRECTIONAL-SUBCOST | NON-DIRECTIONAL (VOL: size
stops / timing, not money on its own) | ORDER-OF-EVENTS (FIRST: next step /intraday-backtest).

    python scripts/candle_clock.py atlas            # the hour-by-hour profile (descriptive)
    python scripts/candle_clock.py scan             # cells + null + validation + second feed
    python scripts/candle_clock.py scan --open-holdout
    python scripts/candle_clock.py now [--port 18815 --symbol XAUUSDs]   # which survivors are active now
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "v5_runs" / "candle_clock"
OANDA_M5 = ROOT / "data" / "oanda_hf" / "5" / "XAUUSD.parquet"
SWITCH_H1 = ROOT / "data" / "XAUUSDs_H1_switch.csv"
NY = ZoneInfo("America/New_York")
DISC_END, VAL_END = pd.Timestamp("2019-01-01"), pd.Timestamp("2024-01-01")
N_NULL, MIN_PER_YR = 200, 20
TARGETS = ("R1", "R3", "R6", "VOL", "FIRST")
FEATS = ("DIR", "BODY", "WICK", "SIZE", "REL", "CLZ", "SHAPE")
RNG = np.random.default_rng(20261216)


# ------------------------------------------------------------------ data
def load_oanda() -> tuple[pd.DataFrame, pd.DataFrame]:
    m5 = pd.read_parquet(OANDA_M5)
    m5["ny"] = pd.to_datetime(m5.time, unit="s", utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    m5 = m5[(m5.high > 0) & (m5.low > 0)].copy()
    m5["hk"] = m5.ny.dt.floor("h")          # NY offsets are whole hours, so this is the NY clock hour
    g = m5.groupby("hk")
    h1 = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(),
                       "close": g.close.last(), "nm5": g.size()})
    h1 = h1[h1.nm5 >= 6].drop(columns="nm5")
    h1.index.name = "ny"
    return h1, m5


def load_switch_csv(path: Path = SWITCH_H1) -> pd.DataFrame:
    d = pd.read_csv(path, parse_dates=["time"])
    d["ny"] = d.time - pd.Timedelta(hours=7)
    return d.set_index("ny")[["open", "high", "low", "close"]]


def load_switch_live(port: int, symbol: str, n: int = 24 * 90) -> pd.DataFrame:
    from mt5linux import MetaTrader5  # read-only; never shutdown() a shared bridge
    m = MetaTrader5(port=port)
    m.initialize()
    m.symbol_select(symbol, True)
    r = pd.DataFrame(m.copy_rates_from_pos(symbol, m.TIMEFRAME_H1, 0, n))
    r["ny"] = pd.to_datetime(r.time, unit="s") - pd.Timedelta(hours=7)
    return r.set_index("ny")[["open", "high", "low", "close"]].iloc[:-1]   # drop the forming bar


# ------------------------------------------------------------------ alphabet
def encode(h1: pd.DataFrame) -> pd.DataFrame:
    d = h1.copy()
    d = d[d.high > d.low]
    rng = d.high - d.low
    body = (d.close - d.open).abs() / rng
    uw = (d.high - d[["open", "close"]].max(axis=1)) / rng
    lw = (d[["open", "close"]].min(axis=1) - d.low) / rng
    d["hour"] = d.index.hour
    d["day"] = (d.index + pd.Timedelta(hours=7)).normalize()   # 17:00 NY roll
    d["range"] = rng
    d["typ"] = d.groupby("hour")["range"].transform(lambda s: s.rolling(60, min_periods=20).median().shift(1))
    d["atr"] = rng.rolling(120, min_periods=60).mean().shift(1)
    d["DIR"] = np.where(body < 0.10, "doji", np.where(d.close > d.open, "bull", "bear"))
    d["BODY"] = np.where(body < 0.25, "spin", np.where(body > 0.70, "maru", "norm"))
    wk = uw - lw
    d["WICK"] = np.where(wk > 0.25, "UW", np.where(wk < -0.25, "LW", "BW"))
    sz = rng / d.typ
    d["SIZE"] = np.where(sz < 0.7, "small", np.where(sz > 1.4, "large", "norm"))
    ph, pl = d.high.shift(1), d.low.shift(1)
    contig = (d.index.to_series().diff() == pd.Timedelta(hours=1)).values
    rel = np.where((d.high <= ph) & (d.low >= pl), "inside",
          np.where((d.high > ph) & (d.low < pl), "outside", np.where(d.high > ph, "up", "down")))
    d["REL"] = np.where(contig, rel, "na")
    clz = (d.close - d.low) / rng
    d["CLZ"] = np.where(clz < 1 / 3, "low", np.where(clz > 2 / 3, "high", "mid"))
    d["SHAPE"] = d.DIR + "_" + d.WICK
    d["body"], d["uw"], d["lw"] = body, uw, lw
    return d.dropna(subset=["typ", "atr"])


def add_targets(d: pd.DataFrame, m5: pd.DataFrame | None = None) -> pd.DataFrame:
    d = d.copy()
    t = d.index.to_series()
    o1 = d.open.shift(-1)
    ok1 = (t.shift(-1) - t) == pd.Timedelta(hours=1)
    for h in (1, 3, 6):
        okh = ok1 & ((t.shift(-h) - t) == pd.Timedelta(hours=h))
        ret = d.close.shift(-h) - o1
        d[f"R{h}"] = np.where(okh, ret / d.atr, np.nan)
        d[f"R{h}bp"] = np.where(okh, ret / o1 * 1e4, np.nan)
    nxt_typ = d.typ.shift(-1)
    d["VOL"] = np.where(ok1, np.log(d.range.shift(-1) / nxt_typ), np.nan)
    d["FIRST"] = np.nan
    if m5 is not None:
        prev = d[["high", "low"]].copy()
        prev.index = prev.index + pd.Timedelta(hours=1)          # bar t's levels, looked up during hour t+1
        x = m5[["hk", "high", "low"]].join(prev.rename(columns={"high": "high_p", "low": "low_p"}), on="hk").dropna()
        x["pos"] = x.groupby("hk").cumcount()
        up = np.where(x.high > x.high_p, x.pos, np.inf)
        dn = np.where(x.low < x.low_p, x.pos, np.inf)
        f = pd.DataFrame({"hk": x.hk.values, "up": up, "dn": dn}).groupby("hk").min()
        first = np.where(f.up < f.dn, 1.0, np.where(f.dn < f.up, 0.0, np.nan))   # ties / no break -> NaN
        s = pd.Series(first, index=f.index - pd.Timedelta(hours=1))
        # GEOMETRY CONTROL: a driftless walk starting at the next open hits the high first with probability
        # (open - low) / (high - low). Without this, "closes near its high -> high breaks first" passes at z 20.
        rng = d.high - d.low
        inside = (o1 > d.low) & (o1 < d.high)
        p_geo = ((o1 - d.low) / rng).where(inside)
        d["FIRST_raw"] = s.reindex(d.index).values
        d["FIRST_geo"] = p_geo
        d["FIRST"] = np.nan          # filled per period by geo_excess()
    return d


def geo_excess(d: pd.DataFrame) -> pd.DataFrame:
    """FIRST minus what DISTANCE alone predicts: the mean outcome of every bar of the same hour whose next
    open sat at the same place in the range (deciles of the gambler's-ruin probability). Computed inside the
    period handed in, so validation and holdout never borrow discovery's mapping. Conditioning on "a level
    broke within the hour" favours the nearer side beyond the ruin ratio, which is why this is empirical."""
    d = d.copy()
    if "FIRST_raw" not in d or d.FIRST_raw.isna().all():
        return d
    b = np.minimum((d.FIRST_geo * 10).fillna(-1).astype(int), 9)
    exp = d.groupby([d.hour, b]).FIRST_raw.transform("mean")
    d["FIRST_exp"] = exp
    d["FIRST"] = np.where(d.FIRST_geo.notna(), d.FIRST_raw - exp, np.nan)
    return d


# ------------------------------------------------------------------ cells and null
def cell_z(d: pd.DataFrame, target: str) -> pd.DataFrame:
    rows = []
    for hr, g in d.groupby("hour"):
        y = g[target]
        v = y.notna()
        g, y = g[v], y[v].values
        if len(y) < 50:
            continue
        mu, sd = y.mean(), y.std(ddof=1)
        for f in FEATS:
            for lv, idx in g.groupby(f).indices.items():
                n = len(idx)
                if n < 10 or lv == "na":
                    continue
                rows.append((hr, f, lv, n, y[idx].mean(), mu, (y[idx].sum() - n * mu) / (sd * np.sqrt(n))))
    return pd.DataFrame(rows, columns=["hour", "feat", "level", "n", "mean", "hour_mean", "z"])


def null_maxz(d: pd.DataFrame, target: str, draws: int = N_NULL) -> np.ndarray:
    blocks = []
    for hr, g in d.groupby("hour"):
        g = g[g[target].notna()]
        if len(g) < 50:
            continue
        cols = [(g[f] == lv).values for f in FEATS for lv in g[f].unique() if lv != "na"]
        M = np.column_stack(cols).astype(float)
        M = M[:, M.sum(0) >= 10]
        y = g[target].values
        blocks.append((M, y, y.mean(), y.std(ddof=1), np.sqrt(M.sum(0))))
    out = np.empty(draws)
    for k in range(draws):
        best = 0.0
        for M, y, mu, sd, rn in blocks:
            ys = np.roll(y, RNG.integers(50, len(y) - 50))
            z = (M.T @ ys - rn ** 2 * mu) / (sd * rn)
            best = max(best, np.abs(z).max())
        out[k] = best
    return out


# ------------------------------------------------------------------ commands
def calib(d: pd.DataFrame, name: str) -> str:
    a = (d.close / d.open - 1).abs().groupby(d.hour).mean()
    hr = int(a.idxmax())
    msg = f"calibration {name}: peak mean|ret| at NY {hr:02d}:00 ({a.max() * 1e4:.1f}bp)"
    assert hr in (8, 9, 10), msg + " -> CLOCK IS WRONG, fix the time conversion before reading anything"
    return msg


def atlas(args) -> None:
    h1, _ = load_oanda()
    d = encode(h1)
    d = d[d.index >= pd.Timestamp(args.since)]
    lines = [calib(d, "OANDA"), f"OANDA H1 {d.index[0]:%Y-%m-%d}..{d.index[-1]:%Y-%m-%d}, NY clock, since {args.since}", ""]
    ret = (d.close / d.open - 1) * 1e4
    dd = d.assign(ret=ret)
    day = dd.groupby("day").agg(o=("open", "first"), c=("close", "last"), hi=("high", "max"), lo=("low", "min"))
    day["up"] = day.c > day.o
    dd = dd.join(day, on="day")
    dd["is_hi"], dd["is_lo"] = dd.high == dd.hi, dd.low == dd.lo
    contig = ((dd.index.to_series().shift(-1) - dd.index.to_series()) == pd.Timedelta(hours=1)).values
    dd["same"] = np.where(contig, (np.sign(dd.ret) == np.sign(dd.ret.shift(-1))).astype(float), np.nan)
    hdr = (f"{'NY':>3} {'days':>5} {'|ret|bp':>7} {'rangebp':>7} {'mean bp':>7} {'t':>5} {'bull%':>5} "
           f"{'body':>4} {'uw':>4} {'lw':>4} {'cont%':>5} {'HI up/dn':>9} {'LO up/dn':>9}")
    lines += [hdr, "-" * len(hdr)]
    ns = dd.groupby("hour").size()
    for hr, g in dd.groupby("hour"):
        u, w = g[g.up], g[~g.up]
        t = g.ret.mean() / (g.ret.std() / np.sqrt(len(g)))
        lines.append(f"{hr:>3} {len(g):>5} {g.ret.abs().mean():>7.2f} {(g.range / g.open * 1e4).mean():>7.2f} "
                     f"{g.ret.mean():>+7.2f} {t:>+5.1f} {(g.ret > 0).mean() * 100:>5.1f} {g.body.mean():>4.2f} "
                     f"{g.uw.mean():>4.2f} {g.lw.mean():>4.2f} {g.same.mean() * 100:>5.1f} "
                     f"{u.is_hi.mean() * 100:>4.1f}/{w.is_hi.mean() * 100:<4.1f} {u.is_lo.mean() * 100:>4.1f}/{w.is_lo.mean() * 100:<4.1f}")
    thin = ns[ns < 0.85 * ns.median()]
    lines += ["", "cont% = next hour closes the same direction (compare with ~50% minus doji share, not 50).",
              "HI/LO up/dn = share of UP days / DOWN days whose daily high/low prints in this hour. A pattern that",
              "flips between the two is drift, not timing (memory: extreme-timing-patterns-are-drift).",
              f"thin hours (bucket < 85% of median, usually the 17:00 roll / Sunday open): {list(thin.index)}"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "atlas.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def scan(args) -> None:
    h1, m5 = load_oanda()
    d = add_targets(encode(h1), m5)
    sw = add_targets(encode(load_switch_csv()))
    log = [calib(d, "OANDA"), calib(sw, "Switch")]
    disc, val, hold = (geo_excess(x) for x in (d[d.index < DISC_END], d[(d.index >= DISC_END) & (d.index < VAL_END)], d[d.index >= VAL_END]))
    swv = sw[sw.index < VAL_END]
    yrs = (disc.index[-1] - disc.index[0]).days / 365.25
    log.append(f"discovery {disc.index[0]:%Y-%m}..2018 ({yrs:.1f}y) | validation 2019-2023 | switch {swv.index[0]:%Y-%m}..2023 | holdout 2024+ LOCKED")
    allc, surv = [], []
    for tg in TARGETS:
        cz = cell_z(disc, tg)
        nz = null_maxz(disc, tg)
        thr = float(np.quantile(nz, 0.95))
        best = cz.z.abs().max()
        p_fam = float((nz >= best).mean())
        log.append(f"{tg:>5}: cells {len(cz)}, null 95% max|z| {thr:.2f}, best |z| {best:.2f}, family p {p_fam:.3f}")
        vz = cell_z(val, tg).set_index(["hour", "feat", "level"])
        sz = cell_z(swv, tg).set_index(["hour", "feat", "level"]) if tg != "FIRST" else None
        cz["target"], cz["thr"] = tg, thr
        for i, r in cz.iterrows():
            k = (r.hour, r.feat, r.level)
            cz.loc[i, "val_z"] = vz.z.get(k, np.nan)
            cz.loc[i, "sw_z"] = sz.z.get(k, np.nan) if sz is not None else np.nan
        cz["per_yr"] = cz.n / yrs
        ok = ((cz.z.abs() > thr) & (np.sign(cz.val_z) == np.sign(cz.z)) & (cz.val_z.abs() >= 2) & (cz.per_yr >= MIN_PER_YR))
        if tg != "FIRST":
            ok &= (np.sign(cz.sw_z) == np.sign(cz.z)) & (cz.sw_z.abs() >= 1)
        allc.append(cz)
        surv.append(cz[ok])
    cells, S = pd.concat(allc), pd.concat(surv)
    rows = []
    for _, r in S.iterrows():
        cls, ev = "", ""
        if r.target.startswith("R"):
            pool = pd.concat([disc, val])
            g = pool[pool.hour == r.hour]
            m = g[r.feat] == r.level
            col = r.target + "bp"
            raw, exc = g.loc[m, col].mean(), g.loc[m, col].mean() - g[col].mean()
            sgn = np.sign(r.z)
            cls = "DIRECTIONAL-TRADEABLE" if (sgn * exc > args.cost_bp and sgn * raw > args.cost_bp) else "DIRECTIONAL-SUBCOST"
            ev = f"raw {raw:+.2f}bp excess {exc:+.2f}bp vs cost {args.cost_bp:.2f}bp ({'long' if sgn > 0 else 'short'})"
        elif r.target == "VOL":
            cls, ev = "NON-DIRECTIONAL", f"next range x{np.exp(r['mean'] - r.hour_mean):.2f} vs the hour's norm"
        else:
            cls, ev = "ORDER-OF-EVENTS", f"P(high broken first) {(r['mean'] - r.hour_mean) * 100:+.1f}pp vs what distance alone predicts"
        rows.append(dict(target=r.target, hour=int(r.hour), feat=r.feat, level=r.level, n=int(r.n),
                         per_yr=round(r.per_yr, 1), disc_z=round(r.z, 2), val_z=round(r.val_z, 2),
                         sw_z=round(r.sw_z, 2) if pd.notna(r.sw_z) else np.nan, cls=cls, ev=ev))
    sv = pd.DataFrame(rows, columns=["target", "hour", "feat", "level", "n", "per_yr", "disc_z", "val_z", "sw_z", "cls", "ev"])
    OUT.mkdir(parents=True, exist_ok=True)
    cells.to_csv(OUT / "cells.csv", index=False)
    log += ["", f"SURVIVORS of the pre-registered bar: {len(sv)}"]
    for c, g in sv.groupby("cls"):
        log.append(f"  {c}: {len(g)}")
    log.append("")
    for _, r in sv.sort_values(["cls", "target", "hour"]).iterrows():
        log.append(f"  [{r.cls}] NY {r.hour:02d}:00 {r.feat}={r.level} -> {r.target}: n {r.n} ({r.per_yr}/yr) "
                   f"z disc {r.disc_z:+.2f} val {r.val_z:+.2f} switch {r.sw_z:+.2f} | {r.ev}")
    if args.open_holdout and len(sv):
        flag = OUT / "holdout_opened.log"
        if flag.exists() and not args.force:
            sys.exit(f"holdout already opened ({flag.read_text().strip()}); rerun with --force to look again, stamped")
        with flag.open("a") as fh:
            fh.write(f"{dt.datetime.utcnow():%Y-%m-%d %H:%M} UTC opened, {len(sv)} survivors{' FORCED' if flag.exists() and args.force else ''}\n")
        log += ["", "HOLDOUT 2024+ (opened once):"]
        held = 0
        for _, r in sv.iterrows():
            hz = cell_z(hold, r.target).set_index(["hour", "feat", "level"]).z.get((r.hour, r.feat, r.level), np.nan)
            keep = np.sign(hz) == np.sign(r.disc_z) and abs(hz) >= 1.65
            held += keep
            log.append(f"  NY {r.hour:02d}:00 {r.feat}={r.level} {r.target}: holdout z {hz:+.2f} -> {'HELD' if keep else 'FAILED'}")
        log.append(f"  held {held}/{len(sv)}")
        sv["holdout_z"] = [cell_z(hold, r.target).set_index(["hour", "feat", "level"]).z.get((r.hour, r.feat, r.level), np.nan)
                           for _, r in sv.iterrows()]
    sv.to_csv(OUT / "survivors.csv", index=False)
    (OUT / "report.txt").write_text("\n".join(log) + "\n")
    print("\n".join(log))


def now(args) -> None:
    sv_path = OUT / "survivors.csv"
    if not sv_path.exists():
        sys.exit("no survivors.csv yet: run `scan` first")
    sv = pd.read_csv(sv_path)
    h1 = load_switch_live(args.port, args.symbol) if args.port else load_switch_csv()
    d = encode(h1)
    last = d.iloc[-1]
    print(f"last closed H1 bar: NY {d.index[-1]:%Y-%m-%d %H:00}  "
          + "  ".join(f"{f}={last[f]}" for f in FEATS))
    hit = sv[(sv.hour == last.hour) & sv.apply(lambda r: last[r.feat] == r.level, axis=1)]
    if "holdout_z" in sv:
        hit = hit[(np.sign(hit.holdout_z) == np.sign(hit.disc_z)) & (hit.holdout_z.abs() >= 1.65)]   # HELD only
    if hit.empty:
        print("no surviving behaviour is active on this bar.")
    for _, r in hit.iterrows():
        print(f"ACTIVE [{r.cls}] {r.feat}={r.level} at NY {r.hour:02d}:00 -> {r.target}: {r.ev}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("atlas"); a.add_argument("--since", default="2015-01-01")
    s = sp.add_parser("scan"); s.add_argument("--cost-bp", type=float, default=0.9)
    s.add_argument("--open-holdout", action="store_true"); s.add_argument("--force", action="store_true")
    n = sp.add_parser("now"); n.add_argument("--port", type=int); n.add_argument("--symbol", default="XAUUSDs")
    args = ap.parse_args()
    {"atlas": atlas, "scan": scan, "now": now}[args.cmd](args)


if __name__ == "__main__":
    main()
