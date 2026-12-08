#!/usr/bin/env python3
"""SLEEVE TEST: does a candidate daily return series earn a slot in the BOOK? (the §3fd yardstick)

Standalone Sharpe is the wrong question (RANK #2, #26): a sleeve is worth what it ADDS at equal risk.
Reports, for the candidate against the live set (default BOOK+NAS, from data/v5_runs/dts/combine/sleeves_daily.csv):
  * correlation to every live sleeve, and the Sharpe-3 headroom rho < (s/3)^2
  * equal-risk combination Sharpe with and without it, matched-vol paired t (src/evaluation/controls.paired_t)
  * the same on the candidate's last 12 months (holdout slice) when it has them
  * Goat 2-step pass rate with and without it (scripts/v5_gft_check.challenge, 7% dial, 2% guard)

    .venv/bin/python scripts/sleeve_test.py data/x.csv:COL                  # vs BOOK+NAS
    .venv/bin/python scripts/sleeve_test.py data/x.csv:COL --base BOOK       # vs BOOK alone
    .venv/bin/python scripts/sleeve_test.py --self-test                     # known answer: NAS on BOOK = 1.89 / t +1.85
CSV: date index (first column), daily NET returns (0 on flat days). Weekends are dropped.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from src.evaluation.controls import paired_t, residual_alpha_hac, sharpe  # noqa: E402

LIVE = ROOT / "data" / "v5_runs" / "dts" / "combine" / "sleeves_daily.csv"
GOAT = dict(targets=(0.10, 0.05), daily=0.03, maxloss=0.08, split=0.80, consistency=0.40)


def eq_risk(df: pd.DataFrame) -> pd.Series:
    z = df / (df.std() * np.sqrt(252)) * 0.10
    r = z.mean(axis=1)
    return r * (0.10 / (r.std() * np.sqrt(252)))


def goat_pass(r: pd.Series, dial: float = 0.07) -> float:
    from v5_gft_check import challenge  # noqa: PLC0415
    x = r.to_numpy()
    return float(challenge(x, x.std() * np.sqrt(252), dial, 0.02, 0.002, False, False, rules=GOAT)[0])


def load_candidate(spec: str) -> pd.Series:
    path, col = spec.rsplit(":", 1)
    s = pd.read_csv(path, index_col=0, parse_dates=True)[col].astype(float)
    s.index = pd.DatetimeIndex(s.index).normalize()
    return s.groupby(level=0).sum().rename(col)


def test(cand: pd.Series, base_cols: list[str], live: pd.DataFrame, prop: bool = True) -> str:
    df = live.join(cand, how="left")
    df[cand.name] = df[cand.name].fillna(0.0)
    first = cand.index.min()
    df = df[df.index >= max(first, live.index.min())]
    df = df[df.index.day_of_week < 5]
    L = [f"SLEEVE TEST  {cand.name}  vs  {'+'.join(base_cols)}   {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d} "
         f"({len(df)} weekdays)"]
    s_c = sharpe(df[cand.name])
    L.append(f"  candidate alone: SR {s_c:+.2f}, active {100 * (df[cand.name] != 0).mean():.0f}% of days")
    corr = df.corr()[cand.name].drop(cand.name)
    L.append("  correlation: " + "  ".join(f"{k} {v:+.3f}" for k, v in corr.items()))
    head = (max(s_c, 0) / 3.0) ** 2
    rb = float(corr.reindex(base_cols).mean())
    L.append(f"  Sharpe-3 headroom: needs rho < (s/3)^2 = {head:.3f}; mean rho to the base {rb:+.3f} -> "
             f"{'INSIDE' if rb < head else 'outside'}")
    base, withc = eq_risk(df[base_cols]), eq_risk(df[base_cols + [cand.name]])
    t, n = paired_t(withc, base)
    L.append(f"  equal-risk SR: base {sharpe(base):+.2f} -> with candidate {sharpe(withc):+.2f}  "
             f"(matched-vol paired t {t:+.2f}, n {n})")
    ra = residual_alpha_hac(df[cand.name], df[base_cols])
    L.append(f"  residual alpha vs the base (Newey-West, {ra['lags']} lags): {100 * ra['alpha_ann']:+.2f}%/yr, "
             f"HAC t {ra['t_alpha']:+.2f}, betas {ra['betas']}, R2 {ra['r2']:.3f}")
    hold = df.index >= df.index[-1] - pd.Timedelta(days=365)
    if hold.sum() > 150:
        th, _ = paired_t(withc[hold], base[hold])
        L.append(f"  last 12 months: base {sharpe(base[hold]):+.2f} -> {sharpe(withc[hold]):+.2f} (t {th:+.2f})")
    if prop:
        L.append(f"  Goat 2-step pass (7% dial, 2% guard): {goat_pass(base):.1f}% -> {goat_pass(withc):.1f}%")
    verdict = "EARNS A SLOT (forward-test it)" if t >= 1.65 else ("LEAD (t 1.0-1.65)" if t >= 1.0 else "NO SLOT")
    L.append(f"  VERDICT: {verdict}   [bar: matched-vol t >= 1.65 vs the base; standalone Sharpe is not the test]")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("candidate", nargs="?", help="path.csv:COLUMN")
    ap.add_argument("--base", default="BOOK,NAS", help="comma list of live sleeves (BOOK, PDH, NAS, BTCO)")
    ap.add_argument("--no-prop", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    live = pd.read_csv(LIVE, index_col=0, parse_dates=True)
    if a.self_test:
        txt = test(live["NAS"], ["BOOK"], live.drop(columns="NAS"))
        print(txt)
        ok = "-> with candidate +1.89" in txt and "t +1.85" in txt
        print("SELF-TEST", "OK" if ok else "FAILED (expected 1.89 / t +1.85)")
        return 0 if ok else 1
    if not a.candidate:
        ap.error("candidate required")
    cand = load_candidate(a.candidate)
    base = a.base.split(",")
    print(test(cand, base, live.drop(columns=[c for c in live if c == cand.name]), prop=not a.no_prop))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
