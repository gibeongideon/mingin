#!/usr/bin/env python3
"""Family B of the day-trader-skill study (data/v5_runs/dts/PREREG.md): the pack's DAILY TAGS.

Tags come from the PACK'S OWN scan.py::find_setups, called on each day's trailing 63 closes (the scanner pulls
range=3mo, so its RSI is seeded on that window; using the vendor function keeps every tag bit-exact).
Liquidity filter as scan.py: close >= $5 and volume >= 1,000,000.

B1  standalone swing, long-only: enter next OPEN, hold N in {1,5,10} days (exit at the close), 2 x ATR(14) stop
    (fills at the stop, or the open if it gaps through). Daily book = equal weight across open positions
    (cash when none). Universe: current S&P 500 (SURVIVORSHIP BIAS in the rules' favour) + SPY/QQQ.
    Benchmark: the equal-weight universe on the same days; statistic = studentised mean of
    (book - EW universe) on invested days, signed max-stat over the 12 cells (gross bootstrap).
    Costs: real-share 2bp round trip, Switch CFD = census spread_bp of the ticker (median if missing).
B2  tags as a PRE-FILTER on the Family A default ORB cell (Switch CFD stocks): keep sessions whose ticker was
    tagged on the prior close; versus 1,000 random same-count filters.

DISCOVERY 2005-01-01 .. 2024-12-31 only (holdout 2025+ untouched).

    .venv/bin/python scripts/dts_family_b.py
"""
from __future__ import annotations

import importlib.util
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_intraday_m1 import reality_check  # noqa: E402

DATA = ROOT / "data" / "daily_free"
OUT = ROOT / "data" / "v5_runs" / "dts" / "family_b"
CENSUS = ROOT / "data" / "v5_runs" / "symbol_census" / "switch_census.csv"
D0, D1 = pd.Timestamp("2005-01-01"), pd.Timestamp("2024-12-31")
TAGS = ("breakout_20d", "bull_flag", "reclaim_ma20", "oversold_bounce")
HOLDS = (1, 5, 10)
WIN = 63


def _scan():
    spec = importlib.util.spec_from_file_location("scan", ROOT / "external" / "day-trader-skill" / "trader-scanner" / "scan.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tag_matrix(closes: np.ndarray) -> np.ndarray:
    """T x 4 bool: vendor find_setups on each trailing-63 window (needs >= 30 closes, as MIN_DAILY_BARS)."""
    scan = _scan()
    T = len(closes)
    out = np.zeros((T, len(TAGS)), bool)
    for t in range(29, T):
        w = closes[max(0, t - WIN + 1): t + 1].tolist()
        tags, _ = scan.find_setups(w)
        for k, nm in enumerate(TAGS):
            out[t, k] = nm in tags
    return out


def one_ticker(path: str):
    d = pd.read_parquet(path)
    d = d[(d.index >= D0 - pd.Timedelta(days=150)) & (d.index <= D1)].dropna()
    d = d[(d[["open", "high", "low", "close"]] > 0).all(axis=1)]      # Yahoo has zero-price rows on some names
    if len(d) < 80:
        return None
    tg = tag_matrix(d.close.to_numpy())
    return Path(path).stem, d, tg


def atr14(d):
    pc = d.close.shift(1)
    tr = np.maximum(d.high - d.low, np.maximum((d.high - pc).abs(), (d.low - pc).abs()))
    return tr.rolling(14).mean()


def trades_for(sym, d, tg, k, hold):
    """Long trades for tag k: signal at close t -> buy open t+1, exit close t+hold, 2xATR stop."""
    o, h, l, c, v = (d[x].to_numpy() for x in ("open", "high", "low", "close", "volume"))
    a = atr14(d).to_numpy()
    sig = np.flatnonzero(tg[:, k] & (c >= 5) & (v >= 1_000_000) & np.isfinite(a))
    rows = []
    for t in sig:
        if t + hold >= len(d) or d.index[t] < D0:
            continue
        e = o[t + 1]
        stop = c[t] - 2 * a[t]
        x, xi = c[t + hold], t + hold
        for j in range(t + 1, t + hold + 1):
            if j > t + 1 and o[j] <= stop:
                x, xi = o[j], j
                break
            if l[j] <= stop:
                x, xi = min(stop, o[j]) if j == t + 1 else stop, j
                break
        rows.append((sym, d.index[t + 1], d.index[xi], e, x))
    return rows


def daily_book(trades, closes: dict, cost_rt_bp: dict):
    """Equal weight across open positions; daily return of each position from its own price path."""
    pnl = {}
    for sym, d_in, d_out, e, x in trades:
        c = closes[sym]
        seg = c.loc[d_in:d_out]
        if len(seg) == 0:
            continue
        px = seg.to_numpy().copy()
        px[-1] = x
        r = np.r_[px[0] / e - 1, px[1:] / px[:-1] - 1]
        r[0] -= cost_rt_bp.get(sym, 0) / 1e4
        for dt, rv in zip(seg.index, r):
            pnl.setdefault(dt, []).append(rv)
    s = pd.Series({k: np.mean(v) for k, v in pnl.items()}).sort_index()
    n = pd.Series({k: len(v) for k, v in pnl.items()}).sort_index()
    return s, n


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = ["FAMILY B (pre-registered, DISCOVERY 2005-2024): the pack's daily tags (vendor find_setups, bit-exact)"]
    # PRE-REGISTERED universe only: current S&P 500 + SPY/QQQ/sector ETFs. data/daily_free also holds the
    # ~1,600 PTR-only names fetched for Family D1; they are NOT part of Family B.
    uni = set(pd.read_csv(DATA / "_universe.csv").Symbol) | {"SPY", "QQQ"} | {f"XL{x}" for x in "KFVYPEIBUC"} | {"XLRE"}
    paths = sorted(str(p) for p in DATA.glob("*.parquet") if p.stem in uni)
    with ProcessPoolExecutor() as ex:
        got = [g for g in ex.map(one_ticker, paths, chunksize=4) if g is not None]
    data = {s: d for s, d, _ in got}
    tags = {s: t for s, _, t in got}
    closes = {s: d.close for s, d in data.items()}
    cen = pd.read_csv(CENSUS)
    cen["t"] = cen.name.str.replace(".USs", "", regex=False)
    sbp = cen.set_index("t").spread_bp
    med = float(sbp[cen.name.str.endswith(".USs").to_numpy()].median())
    cfd_bp = {s: float(sbp.get(s, med)) if np.isfinite(sbp.get(s, np.nan)) else med for s in data}
    real_bp = {s: 2.0 for s in data}
    rets = pd.DataFrame({s: d.close.pct_change() for s, d in data.items() if s not in ("SPY", "QQQ")})
    rets = rets[(rets.index >= D0) & (rets.index <= D1)]
    ew = rets.mean(axis=1)
    lines.append(f"  universe {len(data)} tickers (S&P 500 current members + SPY/QQQ + sector ETFs), "
                 f"{rets.index[0]:%Y-%m-%d} -> {rets.index[-1]:%Y-%m-%d}; CFD cost median {med:.1f}bp/side-spread")
    cells, G, C, rows = [], {}, {}, []
    for k, nm in enumerate(TAGS):
        for hold in HOLDS:
            tr = []
            for s in data:
                if s in ("SPY", "QQQ") or s.startswith("XL"):
                    continue
                tr += trades_for(s, data[s], tags[s], k, hold)
            g, n = daily_book(tr, closes, {})
            g = g.reindex(ew.index).fillna(0.0)
            inv = n.reindex(ew.index).fillna(0) > 0
            ex_g = (g - ew).where(inv, 0.0)
            netc, n2 = daily_book(tr, closes, cfd_bp)
            netr, _ = daily_book(tr, closes, real_bp)
            netc, netr = netc.reindex(ew.index).fillna(0.0), netr.reindex(ew.index).fillna(0.0)
            lab = f"{nm}_h{hold}"
            G[lab], C[lab] = ex_g, (g - netc)
            sh = lambda x: x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan  # noqa: E731
            half = len(g) // 2
            rows.append(dict(cell=lab, trades=len(tr), invested=float(inv.mean()), SR_gross=sh(g),
                             SR_real=sh(netr), SR_cfd=sh(netc), SR_ew=sh(ew), SR_excess=sh(ex_g),
                             h1=sh(netr[:half]), h2=sh(netr[half:]),
                             t_excess=float(ex_g.mean() / ex_g.std() * np.sqrt(len(ex_g)))))
    Gm, Cm = pd.DataFrame(G), pd.DataFrame(C)
    t_obs, mx = reality_check(Gm.to_numpy(), n=1000, blk=5, seed=19)
    t_net = np.sqrt(len(Gm)) * (Gm - Cm).mean().to_numpy() / Gm.std().to_numpy()
    R = pd.DataFrame(rows)
    R["t_excess_net_real"] = t_net
    R["p_family"] = [(mx >= t).mean() for t in t_net]
    R.to_csv(OUT / "b1_cells.csv", index=False)
    lines.append("\nB1 standalone swing (long-only; excess = book - equal-weight universe on invested days)")
    for _, r in R.sort_values("t_excess", ascending=False).iterrows():
        lines.append(f"  {r.cell:<22} n {r.trades:>6} inv {100 * r.invested:4.0f}%  SR gross {r.SR_gross:+.2f} "
                     f"real {r.SR_real:+.2f} cfd {r.SR_cfd:+.2f} (EW univ {r.SR_ew:+.2f})  excess SR {r.SR_excess:+.2f} "
                     f"t {r.t_excess:+.2f} (net-real t {r.t_excess_net_real:+.2f}, family p {r.p_family:.3f})  "
                     f"H1 {r.h1:+.2f} H2 {r.h2:+.2f}")
    lines.append(f"  family null 95% {np.quantile(mx, 0.95):.2f}")
    txt = "\n".join(lines)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
