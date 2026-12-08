#!/usr/bin/env python3
"""ext13 (§3ff): the ideas from 13 external sources that passed idea-intake, tested as one family.

PREREG: data/v5_runs/ext13/PREREG.md (written before this script ran). Cells:
  I1a  NAS100 ORB sleeve SKIPS the day when the QQQ distribution-day tier is SEVERE at the prior close
  I1b  NAS100 ORB sleeve at HALF size when the tier is >= HIGH
  I2   follow-through-day (FTD) long on NAS D1 (QQQ proxy) vs buy-and-hold with the same financing
  I5a  book's BTC leg at half size when CoinMetrics MVRV > 3.5 (t-1)
  I5b  book's BTC leg scalar clip(2/MVRV, 0.25, 1)
Each cell's statistic is the matched-vol DIFFERENCE vs its incumbent (RANK 24). The holdout (2025-12-08+)
is opened once, after the discovery verdicts, by passing --open-holdout.

    .venv/bin/python scripts/ext13_tests.py                 # discovery only
    .venv/bin/python scripts/ext13_tests.py --open-holdout  # once
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from src.evaluation.controls import daily_bar_check, family_p, paired_t, sharpe, vol_match  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "ext13"
HOLD = pd.Timestamp("2025-12-08")
LIVE = ROOT / "data" / "v5_runs" / "dts" / "combine" / "sleeves_daily.csv"


# ---------------------------------------------------------------- data
def qqq() -> pd.DataFrame:
    d = pd.read_parquet(ROOT / "data" / "daily_free" / "QQQ.parquet").sort_index()
    d = d[d.index < pd.Timestamp(datetime.now(timezone.utc).date())]       # drop today's partial bar
    d = d[(d["close"] > 0) & (d["volume"] > 0)]
    daily_bar_check(d.index)
    return d


def distribution_days(d: pd.DataFrame) -> pd.DataFrame:
    """tradermonty ibd-distribution-day-monitor rules, evaluated at each close."""
    c, v = d["close"].to_numpy(), d["volume"].to_numpy()
    active: list[tuple[int, float]] = []
    n25, n15, n5 = (np.zeros(len(d), int) for _ in range(3))
    for i in range(1, len(d)):
        active = [(j, px) for j, px in active if i - j < 25 and c[i] < 1.05 * px]
        if c[i] / c[i - 1] - 1 <= -0.002 and v[i] > v[i - 1]:
            active.append((i, c[i]))
        n25[i] = len(active)
        n15[i] = sum(i - j < 15 for j, _ in active)
        n5[i] = sum(i - j < 5 for j, _ in active)
    out = pd.DataFrame({"n25": n25, "n15": n15, "n5": n5}, index=d.index)
    below = (d["close"] < d["close"].ewm(span=21, adjust=False).mean()) | (d["close"] < d["close"].rolling(50).mean())
    high = (out.n25 >= 5) | (out.n15 >= 3) | (out.n5 >= 2)
    severe = (out.n25 >= 6) | (out.n15 >= 4) | ((out.n25 >= 5) & below)
    out["tier"] = np.where(severe, 3, np.where(high, 2, 0))
    return out


def ftd_position(d: pd.DataFrame, dd: pd.DataFrame) -> pd.Series:
    """tradermonty ftd-detector as a long rule. pos[t] = held after close t."""
    c, lo, v = d["close"].to_numpy(), d["low"].to_numpy(), d["volume"].to_numpy()
    hi25 = d["close"].rolling(25, min_periods=1).max().to_numpy()
    sma50 = d["close"].rolling(50).mean().to_numpy()
    n25 = dd["n25"].to_numpy()
    pos = np.zeros(len(d))
    state, day, rally_low, peak, low_since = "none", 0, np.nan, np.nan, np.nan
    for i in range(1, len(d)):
        if state == "none":
            if c[i] <= 0.97 * hi25[i]:
                state, low_since = "decline", lo[i]
        elif state == "decline":
            low_since = min(low_since, lo[i])
            if c[i] > c[i - 1]:
                state, day, rally_low = "rally", 1, low_since
        elif state == "rally":
            day += 1
            if lo[i] < rally_low:
                state, low_since = "decline", lo[i]
            elif 4 <= day <= 10 and c[i] / c[i - 1] - 1 >= 0.0125 and v[i] > v[i - 1]:
                state, peak = "long", c[i]
            elif day > 10:
                state, low_since = "decline", lo[i]
        elif state == "long":
            peak = max(peak, c[i])
            if c[i] < rally_low or (n25[i] >= 6 and c[i] < sma50[i]) or c[i] <= 0.90 * peak:
                state = "none"
        pos[i] = 1.0 if state == "long" else 0.0
    return pd.Series(pos, index=d.index)


def book_legs() -> tuple[pd.Series, pd.Series]:
    import v5_basket_challenge as B  # noqa: PLC0415
    _, x = B._load_asset("XAUCHAMP")
    _, b = B._load_asset("BTC")
    return x.loc["2016-01-01":], b.loc["2016-01-01":]


def rebuild_book(x: pd.Series, b: pd.Series) -> pd.Series:
    df = pd.concat([x, b], axis=1).dropna()
    z = df / (df.std() * np.sqrt(252)) * 0.10
    return z.mean(axis=1)


def mvrv() -> pd.Series:
    j = json.load(open(ROOT / "data" / "ext13" / "btc_mvrv.json"))
    s = pd.DataFrame(j["data"])
    s.index = pd.to_datetime(s["time"]).dt.tz_localize(None).dt.normalize()
    return s["CapMVRVCur"].astype(float)


# ---------------------------------------------------------------- controls
def diff(cand: pd.Series, inc: pd.Series) -> pd.Series:
    i = cand.index.intersection(inc.index)
    return vol_match(cand.reindex(i), inc.reindex(i)) - inc.reindex(i)


def random_overlay_pctile(inc: pd.Series, mask: pd.Series, factor: float, observed_t: float,
                          pool: pd.Index, draws: int = 1000, seed: int = 19) -> float:
    """Same-count random days get the same overlay (skip = 0.0, halve = 0.5)."""
    rng = np.random.default_rng(seed)
    k = int(mask.reindex(pool).fillna(False).sum())
    ts = np.empty(draws)
    for n in range(draws):
        m = pd.Series(1.0, index=inc.index)
        m.loc[rng.choice(pool, k, replace=False)] = factor
        ts[n] = paired_t(inc * m, inc)[0]
    return float(100 * (ts < observed_t).mean())


def halves_ok(d: pd.Series) -> tuple[float, float]:
    h = len(d) // 2
    return float(d.iloc[:h].mean()), float(d.iloc[h:].mean())


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--open-holdout", action="store_true")
    a = ap.parse_args()
    L = [f"EXT13 FAMILY  run {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}  holdout {HOLD:%Y-%m-%d}+ "
         f"{'OPENED' if a.open_holdout else 'sealed'}"]

    d = qqq()
    dd = distribution_days(d)
    tier_prev = dd["tier"].shift(1)                                    # known before the 9:30 open
    tier_prev.index = tier_prev.index.normalize()

    live = pd.read_csv(LIVE, index_col=0, parse_dates=True)
    nas = live["NAS"]
    nas = nas.loc[nas.ne(0).idxmax():]
    tp = tier_prev.reindex(nas.index).ffill().fillna(0)
    m1a = (tp >= 3)
    m1b = (tp >= 2)
    c1a = nas.where(~m1a, 0.0)
    c1b = nas * np.where(m1b, 0.5, 1.0)
    L.append(f"  NAS sleeve {nas.index[0]:%Y-%m-%d}->{nas.index[-1]:%Y-%m-%d}; SEVERE prior-close days "
             f"{100 * m1a.mean():.1f}%, >=HIGH {100 * m1b.mean():.1f}%")
    sev_days = nas[m1a & nas.ne(0)]
    L.append(f"  NAS on SEVERE days: n {len(sev_days)}, mean {1e4 * sev_days.mean():+.2f}bp vs all-active "
             f"{1e4 * nas[nas.ne(0)].mean():+.2f}bp")

    # I2
    pos = ftd_position(d, dd)
    ret = d["close"].pct_change().fillna(0.0)
    held = pos.shift(1).fillna(0.0)
    fin = 0.05 / 252
    trade_cost = pos.diff().abs().fillna(0.0) * 1e-4
    s2_gross = held * (ret - fin)
    hold = ret - fin
    i2_n_trades = int((pos.diff() > 0).sum())
    L.append(f"  FTD: {i2_n_trades} entries since {d.index[0]:%Y}, in market {100 * held.mean():.0f}% of days")

    # I5
    x, b = book_legs()
    mv = mvrv().shift(1)
    mvb = mv.reindex(b.index).ffill()
    sc_a = pd.Series(np.where(mvb > 3.5, 0.5, 1.0), index=b.index)
    sc_b = (2.0 / mvb).clip(0.25, 1.0).fillna(1.0)
    inc5 = rebuild_book(x, b)
    c5a, c5b = rebuild_book(x, b * sc_a), rebuild_book(x, b * sc_b)
    chk = inc5.corr(live["BOOK"].reindex(inc5.index))
    L.append(f"  rebuilt book vs live BOOK corr {chk:.4f}; MVRV>3.5 on {100 * (mvb > 3.5).mean():.1f}% of days; "
             f"mean scalar I5b {sc_b.mean():.2f}")

    cells = {"I1a": (c1a, nas), "I1b": (c1b, nas), "I2": (s2_gross, hold), "I5a": (c5a, inc5), "I5b": (c5b, inc5)}
    D, K, HO = {}, {}, {}
    for k, (cand, inc) in cells.items():
        dk = diff(cand, inc)
        if k == "I2":
            scale = hold.std() / s2_gross.std()
            K[k] = (trade_cost * scale).reindex(dk.index).fillna(0.0)
        else:
            K[k] = pd.Series(0.0, index=dk.index)
        D[k], HO[k] = dk[dk.index < HOLD], (dk[dk.index >= HOLD], K[k][K[k].index >= HOLD])
        K[k] = K[k][K[k].index < HOLD]
    Dm = pd.DataFrame(D).fillna(0.0)
    Km = pd.DataFrame(K).reindex(Dm.index).fillna(0.0)
    fam = family_p(Dm, Km)
    L.append(f"\n  FAMILY (gross max-stat, net stat): best {fam['best']} t_net {fam['t_net']:+.2f}  "
             f"p {fam['p']:.3f}  null95 {fam['null95']:.2f}")

    L.append(f"\n  {'cell':<5} {'n':>5} {'t(diff)':>8} {'SR cand':>8} {'SR inc':>7} {'half1 bp':>9} {'half2 bp':>9} "
             f"{'rand%':>6}  verdict")
    survivors = []
    for k, (cand, inc) in cells.items():
        disc = D[k].dropna().index
        net_d = (D[k] - Km[k].reindex(D[k].index).fillna(0.0)).dropna()
        t = float(net_d.mean() / net_d.std() * np.sqrt(len(net_d)))
        h1, h2 = halves_ok(net_d)
        rp = np.nan
        if k in ("I1a", "I1b"):
            m = (m1a if k == "I1a" else m1b).reindex(disc).fillna(False)
            inc_d = nas.reindex(disc).fillna(0.0)
            rp = random_overlay_pctile(inc_d, m, 0.0 if k == "I1a" else 0.5, t, inc_d.index[inc_d.ne(0)])
        elif k in ("I5a", "I5b"):
            if k == "I5a":
                bd = b.reindex(disc).dropna()
                rng_pool = bd.index
                kk = int((mvb.reindex(rng_pool) > 3.5).sum())
                r = np.random.default_rng(19)
                ts = []
                for _ in range(500):
                    s = pd.Series(1.0, index=b.index)
                    s.loc[r.choice(rng_pool, kk, replace=False)] = 0.5
                    ts.append(paired_t(rebuild_book(x, b * s).reindex(disc), inc5.reindex(disc))[0])
                rp = float(100 * (np.array(ts) < t).mean())
            else:  # continuous scalar: shuffle the scalar in 21-day blocks
                r = np.random.default_rng(19)
                v = sc_b.to_numpy()
                blocks = [v[i:i + 21] for i in range(0, len(v), 21)]
                ts = []
                for _ in range(500):
                    perm = np.concatenate([blocks[j] for j in r.permutation(len(blocks))])[:len(v)]
                    ts.append(paired_t(rebuild_book(x, b * pd.Series(perm, index=b.index)).reindex(disc),
                                       inc5.reindex(disc))[0])
                rp = float(100 * (np.array(ts) < t).mean())
        sc, si = sharpe(cand.reindex(disc).dropna()), sharpe(inc.reindex(disc).dropna())
        ok = t >= 1.65 and h1 > 0 and h2 > 0 and fam["p"] < 0.05 and (np.isnan(rp) or rp >= 95)
        if ok:
            survivors.append(k)
        L.append(f"  {k:<5} {len(net_d):>5} {t:>+8.2f} {sc:>+8.2f} {si:>+7.2f} {1e4 * h1:>+9.3f} {1e4 * h2:>+9.3f} "
                 f"{rp:>6.1f}  {'PASS' if ok else 'fail'}")
        if a.open_holdout:
            hd, hk = HO[k]
            hn = hd - hk.reindex(hd.index).fillna(0.0)
            L.append(f"        HOLDOUT n {len(hn)}  mean diff {1e4 * hn.mean():+.3f}bp/day  "
                     f"t {hn.mean() / hn.std() * np.sqrt(len(hn)) if hn.std() > 0 else float('nan'):+.2f}")
    L.append(f"\n  DISCOVERY SURVIVORS: {survivors or 'none'}")

    # export candidate daily series for sleeve_test (I2 is the only standalone sleeve)
    exp = pd.DataFrame({"I2_FTD": (held * (ret - fin) - trade_cost)})
    exp.index = exp.index.normalize()
    exp.to_csv(OUT / "candidates.csv")
    txt = "\n".join(L)
    print(txt)
    (OUT / ("report_holdout.txt" if a.open_holdout else "report.txt")).write_text(txt + "\n")
    if a.open_holdout:
        with open(OUT / "HOLDOUT_LOG.txt", "a") as f:
            f.write(f"holdout opened {datetime.now(timezone.utc).isoformat()}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
