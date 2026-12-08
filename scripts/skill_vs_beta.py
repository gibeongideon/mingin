#!/usr/bin/env python3
"""SKILL vs BETA: split any trend sleeve into beta (holding), vol-targeting, and TIMING skill, then try to harvest
only the timing. PREREG: data/v5_runs/skill_census/PREREG.md (§3fi).

    .venv/bin/python scripts/skill_vs_beta.py ladder GOLD          # one asset's ladder
    .venv/bin/python scripts/skill_vs_beta.py census                # discovery only
    .venv/bin/python scripts/skill_vs_beta.py census --open-holdout # once

Ladder per asset (same engine, same costs, same day filter):
  HOLD    buy-and-hold 1x
  VT      the live vol-target/buffer engine with a CONSTANT forecast = STRAT's mean forecast in discovery
  STRAT   the live champ_recipe_lo
  timing  d = vol_match(STRAT, VT) - VT  ->  t(d); HAC alpha of STRAT on HOLD
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from glob import glob
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import v5_basket_challenge as B  # noqa: E402
from src.evaluation.controls import family_p, intrabar_leak, paired_t, residual_alpha_hac, sharpe, vol_match  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "skill_census"
D0, D1, HO = "2010-01-01", "2024-12-31", pd.Timestamp("2025-01-01")
IN_BOOK = {"GOLD", "BTC", "GC", "XAU"}
FIN = 0.03 / 252


# ------------------------------------------------------------------ data
def load_d1(sym: str) -> pd.DataFrame:
    df = pd.read_csv(ROOT / f"data/{sym}_D1_long.csv", parse_dates=["time"], index_col="time").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    df = df[df["close"] > 0]
    df["spread_px"] = df["spread"].clip(lower=df["spread"].median())
    return df


def load_cme_h4(sym: str) -> pd.DataFrame:
    """CME H1 -> H4 bars (bucket close = last H1 close; positions act on the NEXT bar's return)."""
    h = pd.read_csv(ROOT / f"data/databento/ohlcv_1h/{sym}.csv.gz", parse_dates=["time"], index_col="time")
    c = h["close_adj"].resample("4h", label="left", closed="left").last().dropna()
    df = pd.DataFrame({"close": c[c > 0]})
    df["spread_px"] = df["close"] * 2e-4
    return df


def engine_h4(df: pd.DataFrame, fc: pd.Series | None = None):
    """The live gold H4 champion construction (spans x6, ANN_H4) on any H4 series."""
    import validate_book as V  # noqa: PLC0415
    f = V.recipe(df["close"], 1.0, 1.5, 6) if fc is None else fc
    close = df["close"]
    ret = close.pct_change()
    vol = ret.ewm(halflife=42, min_periods=20).std() * np.sqrt(B.ANN_H4)
    pos = B._buffered_pos(f, vol, df["spread_px"], close, B.ANN_H4).shift(1).fillna(0.0)
    net = (pos * ret - pos.diff().abs().fillna(0.0) * (df["spread_px"] / close)).fillna(0.0)
    return wk(net), f


def ladder_h4(df: pd.DataFrame) -> dict:
    s, f = engine_h4(df)
    v, _ = engine_h4(df, pd.Series(float(f.loc[D0:D1].mean()), index=f.index))
    return dict(strat=s, vt=v, hold=wk(df["close"].pct_change().fillna(0.0)), df=df)


def census_h4() -> int:
    """POST-HOC extension (not in the PREREG): the H4 champion construction on every CME market."""
    P, D, rows = [], {}, []
    for s in sorted(Path(f).name.replace(".csv.gz", "") for f in glob(str(ROOT / "data/databento/ohlcv_1h/*.csv.gz"))):
        L = ladder_h4(load_cme_h4(s))
        d, t = timing(L)
        D[s] = d
        rows.append(dict(sym=s, t=t, sr_s=sharpe(L["strat"].loc[D0:D1]), sr_v=sharpe(L["vt"].loc[D0:D1]),
                         sr_h=sharpe(L["hold"].loc[D0:D1]), hold_t=timing(L, HO, None)[1]))
    R = pd.DataFrame(rows).set_index("sym").sort_values("t", ascending=False)
    fam = family_p(pd.DataFrame(D).fillna(0.0))
    P.append("H4 CHAMPION CONSTRUCTION ON CME (post-hoc extension; discovery 2010..2024, hold_t = 2025+ timing t)")
    P.append(R.round(2).to_string())
    P.append(f"FAMILY: best {fam['best']} t {fam['t_net']:+.2f} p {fam['p']:.3f} null95 {fam['null95']:.2f}; "
             f"t>=2: {int((R.t >= 2).sum())}, negative {int((R.t < 0).sum())} of {len(R)}")
    txt = "\n".join(P)
    print(txt)
    (OUT / "report_h4.txt").write_text(txt + "\n")
    return 0


def load_cme(sym: str) -> pd.DataFrame:
    h = pd.read_csv(ROOT / f"data/databento/ohlcv_1h/{sym}.csv.gz", parse_dates=["time"], index_col="time")
    c = h["close_adj"].resample("D").last().dropna()
    df = pd.DataFrame({"close": c[c > 0]})
    df["spread_px"] = df["close"] * 2e-4           # 2bp per side, CFD-like
    return df


# ------------------------------------------------------------------ engine
def engine(df: pd.DataFrame, fc: pd.Series | None = None):
    f = B.champ_recipe_lo(df["close"]) if fc is None else fc
    close = df["close"]
    ret = close.pct_change()
    vol = ret.ewm(halflife=42, min_periods=20).std() * np.sqrt(252)
    pos = B._buffered_pos(f, vol, df["spread_px"], close, 252).shift(1).fillna(0.0)
    net = (pos * ret - pos.diff().abs().fillna(0.0) * (df["spread_px"] / close)).fillna(0.0)
    return wk(net), f


def wk(s: pd.Series) -> pd.Series:
    s = s.resample("D").sum()
    return s[s.index.day_of_week < 5]


def ladder(df: pd.DataFrame) -> dict:
    s, f = engine(df)
    const = pd.Series(float(f.loc[D0:D1].mean()), index=f.index)
    v, _ = engine(df, const)
    h = wk(df["close"].pct_change().fillna(0.0))
    return dict(strat=s, vt=v, hold=h, df=df)


def hedged(L: dict) -> pd.Series:
    """STRAT minus a trailing-252d OLS beta times HOLD (beta lagged 1 day), hedge costs included."""
    s, h, df = L["strat"], L["hold"], L["df"]
    i = s.index.intersection(h.index)
    s, h = s.reindex(i), h.reindex(i)
    beta = (s.rolling(252, min_periods=126).cov(h) / h.rolling(252, min_periods=126).var()).shift(1)
    beta = beta.clip(-5, 5).fillna(0.0)
    sf = (df["spread_px"] / df["close"]).reindex(i, method="ffill").fillna(0.0)
    cost = beta.diff().abs().fillna(0.0) * sf + beta.abs() * FIN
    return (s - beta * h - cost).loc[beta.ne(0).idxmax():]


def timing(L: dict, a: str = D0, b: str | pd.Timestamp = D1):
    s, v = L["strat"].loc[a:b], L["vt"].loc[a:b]
    d = vol_match(s, v) - v
    return d, (float(d.mean() / d.std() * np.sqrt(len(d))) if d.std() > 0 else np.nan)


# ------------------------------------------------------------------ pooling
def pool(series: dict, scale_end=D1) -> pd.Series:
    df = pd.DataFrame(series)
    sd = df.loc[:scale_end].std()                    # scale fixed on discovery: causal for the holdout
    return (df / sd).mean(axis=1).dropna()


def sleeve_lift(name: str, cand: pd.Series, a: str, b) -> str:
    from sleeve_test import LIVE, eq_risk  # noqa: PLC0415
    live = pd.read_csv(LIVE, index_col=0, parse_dates=True)[["BOOK", "NAS"]]
    df = live.join(cand.rename(name), how="inner").loc[a:b]
    df = df[(df.index.day_of_week < 5) & (df["BOOK"] != 0)]          # BOOK legs missing after 2026-07
    base, withc = eq_risk(df[["BOOK", "NAS"]]), eq_risk(df[["BOOK", "NAS", name]])
    t, n = paired_t(withc, base)
    h = len(df) // 2
    t1, _ = paired_t(withc.iloc[:h], base.iloc[:h])
    t2, _ = paired_t(withc.iloc[h:], base.iloc[h:])
    c = df.corr()[name]
    return (f"{name:<26} SR {sharpe(df[name]):+.2f}  corr BOOK {c['BOOK']:+.2f} NAS {c['NAS']:+.2f}  "
            f"BOOK+NAS {sharpe(base):+.2f} -> {sharpe(withc):+.2f}  t {t:+.2f} (halves {t1:+.2f}/{t2:+.2f})  n {n}")


# ------------------------------------------------------------------ main
def census(open_holdout: bool) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    P = []
    P.append(f"SKILL CENSUS  {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}  discovery {D0}..{D1}  holdout {HO:%Y-%m-%d}+ "
             f"{'OPENED' if open_holdout else 'sealed'}")
    Ls, rows, skipped = {}, [], []
    syms = sorted(Path(f).name.replace("_D1_long.csv", "") for f in glob(str(ROOT / "data/*_D1_long.csv")))
    for s in syms:
        df = load_d1(s)
        lk = intrabar_leak(df.dropna(subset=["high", "low"]))
        if lk > 0.15 or len(df.loc[D0:D1]) < 1500:
            skipped.append(f"{s}({'leak %.2f' % lk if lk > 0.15 else 'short'})")
            continue
        Ls[s] = L = ladder(df)
        d, t = timing(L)
        a = residual_alpha_hac(L["strat"].loc[D0:D1], L["hold"].loc[D0:D1].to_frame("h"))
        rows.append(dict(sym=s, t=t, sr_s=sharpe(L["strat"].loc[D0:D1]), sr_v=sharpe(L["vt"].loc[D0:D1]),
                         sr_h=sharpe(L["hold"].loc[D0:D1]), t_hac=a["t_alpha"], beta=a["betas"]["h"],
                         sr_hedged=sharpe(hedged(L).loc[D0:D1])))
    P.append(f"  eligible {len(rows)}; skipped {len(skipped)}: {' '.join(skipped)}")
    R = pd.DataFrame(rows).set_index("sym").sort_values("t", ascending=False)
    P.append("\n  per asset (discovery): STRAT vs VT-hold timing t, HAC alpha t vs hold, hedged-timing Sharpe")
    P.append(R.round(2).to_string())
    D = pd.DataFrame({s: timing(Ls[s])[0] for s in R.index}).fillna(0.0)
    fam = family_p(D)
    P.append(f"\n  FAMILY (any asset's timing beyond chance): best {fam['best']} t {fam['t_net']:+.2f}  p {fam['p']:.3f}  "
             f"null95 {fam['null95']:.2f};  assets with t>=2: {int((R.t >= 2).sum())}, t<0: {int((R.t < 0).sum())} of {len(R)}")
    P.append(f"  pooled timing (equal-risk mean of d across all assets): t "
             f"{(lambda x: x.mean() / x.std() * np.sqrt(len(x)))(pool({s: timing(Ls[s])[0] for s in R.index})):+.2f}")

    # replication on CME
    rep = []
    for s in sorted(Path(f).name.replace(".csv.gz", "") for f in glob(str(ROOT / "data/databento/ohlcv_1h/*.csv.gz"))):
        try:
            L = ladder(load_cme(s))
            rep.append((s, timing(L)[1]))
        except Exception as e:  # noqa: BLE001
            rep.append((s, np.nan))
    rp = pd.Series(dict(rep)).dropna().sort_values(ascending=False)
    P.append(f"\n  CME replication (Databento 2010+, 2bp/side): {int((rp >= 2).sum())} of {len(rp)} with t>=2, "
             f"{int((rp < 0).sum())} negative; median t {rp.median():+.2f}")
    P.append("    " + "  ".join(f"{k}:{v:+.1f}" for k, v in rp.items()))

    # harvest cells
    sel = [s for s in R.index[R.t >= 2.0] if s not in IN_BOOK]
    P.append(f"\n  HARVEST (sleeve lift over BOOK+NAS).  H1/H2b selection (t>=2, not in book): {sel}")
    cells = {}
    if sel:
        cells["H1 skill trend sleeve"] = pool({s: Ls[s]["strat"] for s in sel})
        cells["H2b hedged timing (sel)"] = pool({s: hedged(Ls[s]) for s in sel})
    cells["H2a hedged timing (all)"] = pool({s: hedged(Ls[s]) for s in R.index if s not in IN_BOOK})
    gb = {s: hedged(Ls[s]) for s in ("GOLD", "BTC") if s in Ls}
    if gb:
        cells["H2c hedged timing gold+BTC"] = pool(gb)
    for k, c in cells.items():
        P.append("  disc " + sleeve_lift(k, c, "2016-01-01", D1))
        if open_holdout:
            P.append("  HOLD " + sleeve_lift(k, c, HO, None))
    pd.DataFrame(cells).to_csv(OUT / "harvest_daily.csv")
    R.to_csv(OUT / "census.csv")
    txt = "\n".join(P)
    print(txt)
    (OUT / ("report_holdout.txt" if open_holdout else "report.txt")).write_text(txt + "\n")
    if open_holdout:
        with open(OUT / "HOLDOUT_LOG.txt", "a") as f:
            f.write(f"holdout opened {datetime.now(timezone.utc).isoformat()}\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ladder", "census", "census-h4"])
    ap.add_argument("sym", nargs="?")
    ap.add_argument("--cme", action="store_true")
    ap.add_argument("--open-holdout", action="store_true")
    a = ap.parse_args()
    if a.cmd == "census":
        return census(a.open_holdout)
    if a.cmd == "census-h4":
        return census_h4()
    L = ladder(load_cme(a.sym) if a.cme else load_d1(a.sym))
    d, t = timing(L)
    s, v, h = (L[k].loc[D0:] for k in ("strat", "vt", "hold"))
    al = residual_alpha_hac(s, h.to_frame("hold"))
    print(f"{a.sym} {s.index[0]:%Y-%m-%d}..{s.index[-1]:%Y-%m-%d}")
    print(f"  HOLD   SR {sharpe(h):+.2f}\n  VT     SR {sharpe(v):+.2f}   (vol-targeting adds {sharpe(v) - sharpe(h):+.2f})")
    print(f"  STRAT  SR {sharpe(s):+.2f}   (timing adds {sharpe(s) - sharpe(v):+.2f}; discovery timing t {t:+.2f})")
    print(f"  HAC alpha vs hold {100 * al['alpha_ann']:+.2f}%/yr  t {al['t_alpha']:+.2f}  beta {al['betas']['hold']:.2f}")
    print(f"  hedged timing (STRAT - beta*HOLD) SR {sharpe(hedged(L).loc[D0:]):+.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
