#!/usr/bin/env python3
"""Volatility-forecasting ORACLE for the ZigZag (control #5). Prereg data/v5_runs/zigzag_vol_oracle/PREREG.md."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.v5_zigzag_best_search as B  # noqa: E402
import scripts.v5_zigzag_long_history as Z  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "zigzag_vol_oracle"


def fwd_roll(x: pd.Series, n: int, fn: str) -> np.ndarray:
    """Statistic over bars i+1..i+n (the future), aligned to bar i."""
    r = getattr(x[::-1].rolling(n), fn)()[::-1]
    return r.shift(-1).to_numpy()


def run(S, a_arr, mult_fn):
    fire = np.isfinite(S.p) & (S.p >= 0.60) & S.ok & ~S.cb
    sig, ex, R = B.engine(S.o, S.h, S.l, a_arr, S.tdays, fire, 3.0, 4.3, 120, True, S.spread, S.swap)
    w = mult_fn(sig)
    w = w / w.mean()
    return S.daily(ex, Z.RISK * R * w), len(R)


def main() -> int:
    L = ["ZIGZAG VOLATILITY ORACLE (perfect foresight; control #5 gate dSharpe >= +0.20 and t >= 2.5 in both sources)"]
    res = {}
    for src in ("cme", "switch"):
        S = B.Src(src)
        g = S.g
        r = np.log(g.close).diff()
        lin = lambda sig: 0.5 + np.clip((S.p[sig] - 0.60) / 0.20, 0, 1)  # noqa: E731
        taper = lambda sig: np.where(S.dvhigh[sig], 0.5, 1.0)              # noqa: E731
        inc, n0 = run(S, S.a, lambda sig: taper(sig) * lin(sig))
        # O1 size by forward vol
        tv = r.rolling(48).std().to_numpy()
        fv = fwd_roll(r, 48, "std")
        o1m = np.clip(np.nan_to_num(tv / fv, nan=1.0), 0.5, 2.0)
        o1, _ = run(S, S.a, lambda sig: taper(sig) * lin(sig) * o1m[sig])
        # O2 taper on forward downside vol
        dn = r.where(r < 0, 0.0)
        fdn = fwd_roll(dn, 120, "std")
        med = dn.rolling(120).std().rolling(2000).median().to_numpy()
        fhigh = np.nan_to_num(fdn >= med, nan=0).astype(bool)
        o2, _ = run(S, S.a, lambda sig: np.where(fhigh[sig], 0.5, 1.0) * lin(sig))
        # O3 stops from forward mean true range
        tr = pd.concat([g.high - g.low, (g.high - g.close.shift()).abs(), (g.low - g.close.shift()).abs()], axis=1).max(axis=1)
        fa = fwd_roll(tr, 24, "mean")
        fa = np.where(np.isfinite(fa), fa, S.a)
        o3, n3 = run(S, fa, lambda sig: taper(sig) * lin(sig))
        L.append(f"\n{src.upper()}: incumbent Sharpe {B.sr(inc):+.2f} ({n0} trades)")
        for nm, x in (("O1 size 1/fwd vol", o1), ("O2 taper fwd downside", o2), ("O3 stop fwd range", o3)):
            d = B.sr(x) - B.sr(inc)
            t = B.mv_t(x, inc)
            res.setdefault(nm, []).append(d >= 0.20 and t >= 2.5)
            L.append(f"  {nm:<24} Sharpe {B.sr(x):+.2f}  dSharpe {d:+.2f}  matched-vol t {t:+.2f}"
                     + (f"  ({n3} trades)" if nm.startswith("O3") else ""))
    ok = [k for k, v in res.items() if all(v)]
    L.append(f"\nORACLE GATE: {'OPEN for ' + ', '.join(ok) if ok else 'CLOSED - even perfect vol foresight does not lift the ZigZag enough; no forecast model is built'}")
    txt = "\n".join(L)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
