#!/usr/bin/env python3
"""Stage A of the GDELT news test: machine-coded world news -> XAU next day / REV_B / gold next day.
PREREG data/v5_runs/gdelt_news/PREREG.md.   python scripts/gdelt_news_test.py -> data/v5_runs/gdelt_news/report.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import Ridge

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import scripts.accuracy_screen as AS  # noqa: E402

OUT = ROOT / "data/v5_runs/gdelt_news"
DISC_END, OOS_START, OOS_END = "2021-12-31", "2022-01-01", "2026-11-30"
FEATS = ["F1_conflict", "F2_goldstein", "F3_tone", "F4_us_tone", "F5_mideast", "F6_ruua",
         "F7_fed", "F8_infl", "F9_war", "F10_tariff"]
ICSTAR = {"X": 0.070, "R": 0.058}
NPERM = 1000
L: list[str] = []


def out(s=""):
    print(s, flush=True); L.append(s)


def load_hourly():
    fs = sorted((ROOT / "data/gdelt/agg").glob("*.csv"))
    h = pd.concat([pd.read_csv(f, parse_dates=["ts"]) for f in fs]).set_index("ts").sort_index()
    return h[~h.index.duplicated()]


def windows(h, end_hour):
    """24h window [d-1 end_hour, d end_hour) labelled d; returns raw ratios then 60-window surprises."""
    lab = (h.index - pd.Timedelta(hours=end_hour)).floor("D") + pd.Timedelta(days=1)
    s = h.groupby(lab).sum(numeric_only=True)
    s = s[s.n > 0]
    F = pd.DataFrame(index=s.index)
    F["F1_conflict"] = s.q4 / s.arts
    F["F2_goldstein"] = s.gold_w / s.arts
    F["F3_tone"] = s.tone_w / s.arts
    F["F4_us_tone"] = s.us_tone_w / s.us_arts
    F["F5_mideast"] = s.me4 / s.arts
    F["F6_ruua"] = s.ru4 / s.arts
    F["F7_fed"] = s.k_fed / s.urls
    F["F8_infl"] = s.k_infl / s.urls
    F["F9_war"] = s.k_war / s.urls
    F["F10_tariff"] = s.k_tariff / s.urls
    F = F.asfreq("D")
    mu = F.rolling(60, min_periods=40).mean().shift(1)
    sd = F.rolling(60, min_periods=40).std().shift(1)
    return ((F - mu) / sd).clip(-5, 5), int(len(s))


def ic(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    if m.sum() < 30:
        return np.nan, np.nan, int(m.sum())
    r = spearmanr(a[m], b[m])[0]
    return r, r * np.sqrt(m.sum() - 2) / np.sqrt(max(1 - r ** 2, 1e-12)), int(m.sum())


def mv_t(v, b):
    d = v * (b.std() / v.std()) - b
    return float(d.mean() / d.std() * np.sqrt(len(d)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    h = load_hourly()
    out("=" * 100)
    out(f"GDELT NEWS TEST, STAGE A (machine-coded). hourly files {len(h):,} ({h.index.min():%Y-%m-%d}..{h.index.max():%Y-%m-%d}),"
        f" events {int(h.n.sum()):,}")
    FX, nx = windows(h, 21)          # for X and G: news to 21:00 UTC of day d -> returns of day d+1
    FR, nr = windows(h, 19)          # for R: news to 19:00 UTC of day d -> REV_B of day d
    # ---- targets
    xn, xp, xc = AS.sleeve("XAUCHAMP")
    gold = pd.read_csv(ROOT / "data/GOLD_D1_long.csv", parse_dates=["time"], index_col="time").close.pct_change()
    r3 = pd.read_csv(ROOT / "data/v5_runs/reversal15/round3_daily.csv", index_col=0, parse_dates=True).REV_B
    T = {}
    xi = xn.index[xn.index.dayofweek < 5]
    T["X"] = (pd.Series(xn.reindex(xi).values, index=xi), FX.reindex(xi - pd.Timedelta(days=1)).set_axis(xi))
    gi = gold.index[gold.index.dayofweek < 5]
    T["G"] = (gold.reindex(gi), FX.reindex(gi - pd.Timedelta(days=1)).set_axis(gi))
    ri = r3.index[r3 != 0]
    T["R"] = (r3.reindex(ri), FR.reindex(ri))
    res = {}
    out(f"\n  univariate Spearman IC  (disc 2017-21 | OOS 2022-{OOS_END[:7]})")
    out(f"  {'feature':<14} " + "  ".join(f"{k}:disc   {k}:oos (t)  " for k in ("X", "R", "G")))
    for f in FEATS:
        cells = []
        for k in ("X", "R", "G"):
            y, F = T[k]
            d = (y.index >= "2017-03-01") & (y.index <= DISC_END)
            o = (y.index >= OOS_START) & (y.index <= OOS_END)
            a, _, _ = ic(F[f].values[d], y.values[d]); b, tb, _ = ic(F[f].values[o], y.values[o])
            cells.append(f"{a:+.3f}  {b:+.3f} ({tb:+.1f})"); res[(f, k)] = (a, b, tb)
        out(f"  {f:<14} " + "   ".join(cells))
    # ---- frozen ridge per target
    preds = {}
    out("\n  frozen ridge (alpha 10) fit 2017-03..2021, scored OOS")
    for k in ("X", "R", "G"):
        y, F = T[k]
        d = (y.index >= "2017-03-01") & (y.index <= DISC_END) & F.notna().all(1).values & y.notna().values
        o = (y.index >= OOS_START) & (y.index <= OOS_END) & F.notna().all(1).values & y.notna().values
        mu, sd = F[d].mean(), F[d].std()
        m = Ridge(alpha=10.0).fit(((F[d] - mu) / sd).values, (y[d] / y[d].std()).values)
        p = pd.Series(m.predict(((F[o] - mu) / sd).values), index=y.index[o])
        ptr = m.predict(((F[d] - mu) / sd).values)
        r, t, n = ic(p.values, y[o].values)
        preds[k] = (p / np.std(ptr))
        bar = f"(IC* {ICSTAR[k]:.3f})" if k in ICSTAR else "(informational)"
        out(f"    {k}: OOS IC {r:+.4f}  t {t:+.2f}  n {n}   {bar}")
        res[("ridge", k)] = (r, t)
    # ---- dial on the portfolio (OOS)
    xn_, bn_ = xn, AS.sleeve("BTC")[0]
    live = pd.read_csv(ROOT / "data/v5_runs/dts/combine/sleeves_daily.csv", index_col=0, parse_dates=True)
    D = pd.DataFrame({"XAU": xn_, "BTC": bn_}).join(live[["NAS"]]).join(r3.rename("REV_B")).fillna(0.0)
    D = D[(D.index >= "2016-01-01") & (D.index.dayofweek < 5)]
    D["XPOS"] = xp.reindex(D.index).fillna(0.0); D["XCF"] = xc.reindex(D.index).ffill().fillna(0.0)
    sd = {c: D[c].std() for c in ("XAU", "BTC", "NAS", "REV_B")}
    A = 0.5 * (D.XAU / sd["XAU"] + D.BTC / sd["BTC"]); sdA = A.std()

    def port(x, rv):
        a = 0.5 * (x / sd["XAU"] + D.BTC / sd["BTC"]) / sdA
        return (a + D.NAS / sd["NAS"] + rv / sd["REV_B"]) / 3
    base = port(D.XAU, D.REV_B)
    o = (D.index >= OOS_START) & (D.index <= OOS_END)
    out("\n  dial 1 ± 0.5·clip(z) on the A+NAS+REV_B portfolio, OOS")
    for k in ("X", "R"):
        mlt = (1 + 0.5 * preds[k].clip(-1, 1)).reindex(D.index).fillna(1.0)
        if k == "X":
            x2 = D.XAU * mlt - mlt.diff().abs().fillna(0.0) * D.XPOS * D.XCF
            p2 = port(x2, D.REV_B)
        else:
            p2 = port(D.XAU, D.REV_B * mlt)
        b, v = base[o], p2[o]
        out(f"    {k}: Sharpe {AS.sharpe_rows(b.values)[0]:+.3f} -> {AS.sharpe_rows(v.values)[0]:+.3f}   matched-vol t {mv_t(v, b):+.2f}"
            f"   2024+ {AS.sharpe_rows(b.loc['2024':].values)[0]:+.3f} -> {AS.sharpe_rows(v.loc['2024':].values)[0]:+.3f}")
        res[("dial", k)] = mv_t(v, b)
    # ---- family control: OOS max |IC| over 10 features x {X, R} vs 20-day block permutation
    rng = np.random.default_rng(1)
    obs, Ms = [], []
    for k in ("X", "R"):
        y, F = T[k]
        o2 = (y.index >= OOS_START) & (y.index <= OOS_END)
        Ms.append((F[o2].values, y[o2].values))
        obs += [abs(res[(f, k)][1]) for f in FEATS]
    obs_max = np.nanmax(obs)
    mx = np.empty(NPERM)
    for it in range(NPERM):
        m_ = []
        for Fv, yv in Ms:
            nb = int(np.ceil(len(Fv) / 20)); order = rng.permutation(nb)
            idx = np.concatenate([np.arange(b * 20, min((b + 1) * 20, len(Fv))) for b in order])
            Fp = Fv[idx]
            for j in range(Fv.shape[1]):
                m_.append(abs(ic(Fp[:, j], yv)[0]))
        mx[it] = np.nanmax(m_)
    pfam = float((mx >= obs_max).mean())
    out(f"\n  family control: OOS max |IC| {obs_max:.4f} over 20 feature-target cells; block-permutation p {pfam:.3f}")
    # ---- verdict
    out("\n  VERDICT (Stage A)")
    anyt = max(abs(res[(f, k)][2]) for f in FEATS for k in ("X", "R", "G"))
    for k in ("X", "R"):
        r, t = res[("ridge", k)]
        ok = (r >= ICSTAR[k]) and (t >= 2.0) and (res[("dial", k)] >= 1.65) and (pfam <= 0.05)
        out(f"    {k}: ridge IC {r:+.4f} (need {ICSTAR[k]}), t {t:+.2f}, dial t {res[('dial', k)]:+.2f}, family p {pfam:.3f}"
            f"  -> {'PASS' if ok else 'FAIL'}")
    out(f"    Stage B trigger (any OOS |t| >= 2 in any cell): max |t| {anyt:.2f} -> {'TRIGGERED' if anyt >= 2 else 'not triggered'}")
    nsl = sum(len(pd.read_csv(f)) for f in (ROOT / "data/gdelt/slugs").glob("*.csv"))
    out(f"    saved finance/geopolitics headline slugs for Stage B: {nsl:,}")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
