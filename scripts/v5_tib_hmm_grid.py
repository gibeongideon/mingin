#!/usr/bin/env python3
"""TIB + HMM-gated dynamic ATR grid on gold (friend's bot), pre-registered in
data/v5_runs/tib_hmm_grid/PREREG.md (written before any result).

Pipeline: OANDA 5-second XAUUSD -> Tick Imbalance Bars (tick-rule sign x tick count, Lopez de Prado
EWMA threshold) or TIME bars of the same average duration -> walk-forward 3-state Gaussian HMM
(monthly refit on the trailing 6,000 bars, FILTERED forward probabilities only) -> long grid when
P(bull) > 0.8, short grid when P(bear) > 0.8 -> ATR-spaced grid, N = 5 levels, TP one spacing, basket
stop at N+1 spacings, 1% basket risk. Controls: circularly shifted gate (200 draws, family max-stat),
a constant mix at the cell's own average signed exposure, TIB vs TIME.
"""
from __future__ import annotations

import glob
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/v5_runs/tib_hmm_grid"
CACHE = OUT / "_5s_2018h2_2026.npz"
LOAD_FROM, DEV_START, HOLD_START, END = "2018-07-01", "2019-01-01", "2024-07-01", "2026-11-15"
COST_BP, SW_L, SW_S = 0.65, 0.0575, 0.01
N_LEV, RISK, P_GATE, TRAIN, NULL_DRAWS = 5, 0.01, 0.80, 6000, 200
warnings.filterwarnings("ignore")


# ------------------------------------------------------------------ data
def load_5s() -> dict:
    if CACHE.exists():
        z = np.load(CACHE)
        return {k: z[k] for k in z.files}
    files = sorted(glob.glob(str(ROOT / "data/oanda_hf/5S/*.parquet")))
    keep = [f for f in files if f.split("_5S_")[1][:10] >= "2018-06-25"]
    parts = []
    for f in keep:
        d = pd.read_parquet(f, columns=["time", "open", "high", "low", "close", "volume"])
        parts.append(d)
    d = pd.concat(parts).drop_duplicates("time").sort_values("time")
    t0, t1 = pd.Timestamp(LOAD_FROM).timestamp(), pd.Timestamp(END).timestamp()
    d = d[(d.time >= t0) & (d.time < t1)]
    out = dict(time=d.time.to_numpy(np.int64), open=d.open.to_numpy(np.float32), high=d.high.to_numpy(np.float32),
               low=d.low.to_numpy(np.float32), close=d.close.to_numpy(np.float32), vol=d.volume.to_numpy(np.float32))
    np.savez(CACHE, **out)
    return out


@njit(cache=True)
def tib_ends(close, vol, h0, span):
    """Bar END indices (inclusive) of tick-imbalance bars. x = tick-rule sign x tick count."""
    n = len(close)
    ends = np.empty(n, np.int64)
    k = 0
    a = 2.0 / (span + 1.0)
    b_prev = 1.0
    theta = 0.0
    cnt = 0
    # initial expectations: E[T] in 5S bars, E|x| per 5S bar (set from h0 = E[T]*|E[x]|)
    ET = 360.0
    Ex = h0 / ET
    lo, hi = h0 / 4.0, h0 * 4.0
    for i in range(1, n):
        d = close[i] - close[i - 1]
        b = 1.0 if d > 0 else (-1.0 if d < 0 else b_prev)
        b_prev = b
        theta += b * vol[i]
        cnt += 1
        thr = ET * abs(Ex)
        if thr < lo:
            thr = lo
        elif thr > hi:
            thr = hi
        if abs(theta) >= thr:
            ends[k] = i
            k += 1
            ET = (1 - a) * ET + a * cnt
            Ex = (1 - a) * Ex + a * (theta / cnt)
            theta = 0.0
            cnt = 0
    return ends[:k]


def bars_from_ends(D: dict, ends: np.ndarray) -> pd.DataFrame:
    starts = np.r_[0, ends[:-1] + 1]
    o = D["open"][starts]
    h = np.maximum.reduceat(D["high"], starts)
    lo = np.minimum.reduceat(D["low"], starts)
    c = D["close"][ends]
    t = D["time"][ends] + 5
    b = pd.DataFrame(dict(open=o, high=h, low=lo, close=c), index=pd.to_datetime(t, unit="s")).astype(float)
    return b


def time_bars(D: dict, secs: int) -> pd.DataFrame:
    key = D["time"] // secs
    brk = np.flatnonzero(np.diff(key)) + 1
    starts = np.r_[0, brk]
    ends = np.r_[brk - 1, len(key) - 1]
    return bars_from_ends(D, ends) if len(starts) else None


def calibrate_h0(D: dict, target_s: float = 1800.0) -> float:
    """Pick h0 so the first month of 2019 averages ~target_s seconds per TIB bar (bisection, log space)."""
    t0, t1 = pd.Timestamp("2019-01-02").timestamp(), pd.Timestamp("2019-02-01").timestamp()
    m = (D["time"] >= t0) & (D["time"] < t1)
    c, v = D["close"][m].astype(np.float64), D["vol"][m].astype(np.float64)
    secs = (t1 - t0) * 5 / 7
    lo, hi = 10.0, 1e6
    for _ in range(40):
        mid = np.sqrt(lo * hi)
        nb = len(tib_ends(c, v, mid, 100.0))
        if nb == 0 or secs / nb > target_s:
            hi = mid
        else:
            lo = mid
    return float(np.sqrt(lo * hi))


# ------------------------------------------------------------------ HMM (walk-forward, filtered)
def hmm_signal(b: pd.DataFrame) -> np.ndarray:
    """+1 / -1 / 0 at each bar close from the FILTERED posterior of a monthly-refit 3-state HMM."""
    from hmmlearn.hmm import GaussianHMM  # noqa: PLC0415
    from scipy.special import logsumexp  # noqa: PLC0415
    r = np.log(b.close).diff().fillna(0).to_numpy()
    g = np.log(((b.high - b.low) / b.close).clip(lower=1e-6)).to_numpy()
    X = np.c_[r, g]
    sig = np.zeros(len(b))
    pbull = np.full(len(b), np.nan)
    months = pd.date_range(pd.Timestamp(DEV_START), b.index[-1] + pd.offsets.MonthBegin(1), freq="MS")
    idx = b.index
    for m0, m1 in zip(months[:-1], months[1:]):
        i0, i1 = idx.searchsorted(m0), idx.searchsorted(m1)
        if i1 <= i0 or i0 < TRAIN:
            continue
        tr = X[i0 - TRAIN:i0]
        mu, sd = tr.mean(0), tr.std(0) + 1e-12
        Z = (X[i0 - TRAIN:i1] - mu) / sd
        mdl = GaussianHMM(n_components=3, covariance_type="full", n_iter=100, random_state=0, tol=1e-3)
        mdl.fit(Z[:TRAIN])
        order = np.argsort(mdl.means_[:, 0])          # bear, neutral, bull by mean return
        ll = mdl._compute_log_likelihood(Z)
        la = np.log(mdl.startprob_ + 1e-300) + ll[0]
        la -= logsumexp(la)
        lT = np.log(mdl.transmat_ + 1e-300)
        post = np.empty((len(Z), 3))
        post[0] = np.exp(la)
        for t in range(1, len(Z)):
            la = logsumexp(la[:, None] + lT, axis=0) + ll[t]
            la -= logsumexp(la)
            post[t] = np.exp(la)
        P = post[TRAIN:]
        pb, pr = P[:, order[2]], P[:, order[0]]
        pbull[i0:i1] = pb
        sig[i0:i1] = np.where(pb > P_GATE, 1, np.where(pr > P_GATE, -1, 0))
    return sig, pbull


# ------------------------------------------------------------------ grid engine
@njit(cache=True)
def grid_sim(o, h, l, c, atr, sig, k, newday, cost_bp, swl, sws, nlev, risk):
    """Per-bar equity (start 1.0) and signed exposure. sig[j] is decided at the close of bar j."""
    n = len(o)
    eq_out = np.empty(n)
    ex_out = np.zeros(n)
    cash = 1.0
    d = 0
    unit = 0.0
    g = 0.0
    anchor = 0.0
    stop = 0.0
    lev_px = np.zeros(nlev)
    pend = np.zeros(nlev, np.bool_)
    open_ = np.zeros(nlev, np.bool_)
    fill = np.zeros(nlev)
    tp = np.zeros(nlev)
    for j in range(n):
        s_prev = sig[j - 1] if j > 0 else 0
        # mirrored prices for the basket direction
        if d >= 0:
            O, H, L, C = o[j], h[j], l[j], c[j]
        else:
            O, H, L, C = -o[j], -l[j], -h[j], -c[j]
        if newday[j] and d != 0:
            notional = 0.0
            for i in range(nlev):
                if open_[i]:
                    notional += unit * abs(o[j])
            cash -= notional * (swl if d > 0 else sws) / 365.0
        if d != 0:
            stopped = False
            if L <= stop:
                px = stop if O > stop else O
                for i in range(nlev):
                    if open_[i]:
                        cash += unit * (px - fill[i])
                        open_[i] = False
                    pend[i] = False
                stopped = True
            if not stopped:
                filled_now = np.zeros(nlev, np.bool_)
                if s_prev == d:                         # gate still on: pendings live
                    for i in range(nlev):
                        if pend[i] and (not open_[i]) and L <= lev_px[i]:
                            fpx = lev_px[i] if O > lev_px[i] else O
                            fill[i] = fpx
                            open_[i] = True
                            pend[i] = False
                            filled_now[i] = True
                            cash -= unit * abs(fpx) * cost_bp * 1e-4
                            tp[i] = fpx + g
                for i in range(nlev):
                    if open_[i] and (not filled_now[i]) and H >= tp[i]:
                        px = tp[i] if O < tp[i] else O
                        cash += unit * (px - fill[i])
                        open_[i] = False
                        if s_prev == d:
                            pend[i] = True              # re-arm the level
                if L <= stop:                           # a bar that filled adds can still hit the stop
                    for i in range(nlev):
                        if open_[i]:
                            cash += unit * (stop - fill[i])
                            open_[i] = False
                        pend[i] = False
            if s_prev != d:
                for i in range(nlev):
                    pend[i] = False
        # mark to market at the close
        mtm = cash
        nopen = 0
        for i in range(nlev):
            if open_[i]:
                mtm += unit * (C - fill[i])
                nopen += 1
        s = sig[j]
        # opposite signal: flatten at the close
        if d != 0 and s == -d and nopen > 0:
            for i in range(nlev):
                if open_[i]:
                    cash += unit * (C - fill[i])
                    open_[i] = False
            nopen = 0
            mtm = cash
        # (re)anchor when flat and gated
        if nopen == 0:
            for i in range(nlev):
                pend[i] = False
            d = 0
            if s != 0 and atr[j] > 0 and np.isfinite(atr[j]):
                d = int(s)
                Cd = c[j] if d > 0 else -c[j]
                g = k * atr[j]
                anchor = Cd
                stop = anchor - (nlev + 1) * g
                unit = risk * mtm / (g * nlev * (nlev + 1) / 2.0)
                for i in range(nlev):
                    lev_px[i] = anchor - (i + 1) * g
                    pend[i] = True
        eq_out[j] = mtm
        ex_out[j] = (d * unit * nopen * c[j] / mtm) if mtm > 0 else 0.0
    return eq_out, ex_out


def run_cell(b: pd.DataFrame, sig: np.ndarray, k: float):
    o, h, l, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    day = b.index.normalize()
    newday = np.r_[False, day[1:] != day[:-1]]
    eq, ex = grid_sim(o, h, l, c, atr, sig.astype(np.float64), k, newday, COST_BP, SW_L, SW_S, N_LEV, RISK)
    E = pd.Series(eq, index=b.index).groupby(day).last()
    X = pd.Series(ex, index=b.index).groupby(day).mean()
    return E.pct_change().fillna(0.0), X


def sharpe(r: pd.Series) -> float:
    return float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else 0.0


def matched_mix(b: pd.DataFrame, expo: float) -> pd.Series:
    C = b.close.groupby(b.index.normalize()).last()
    r = C.pct_change().fillna(0.0)
    carry = (SW_L if expo > 0 else SW_S) * abs(expo) / 252
    return expo * r - carry


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    L = ["TIB + HMM-gated ATR grid on gold — pre-registered (data/v5_runs/tib_hmm_grid/PREREG.md)", ""]
    D = load_5s()
    L.append(f"5S bars loaded: {len(D['time']):,}  {pd.to_datetime(D['time'][0], unit='s')} .. {pd.to_datetime(D['time'][-1], unit='s')}")
    h0 = calibrate_h0(D)
    ends = tib_ends(D["close"].astype(np.float64), D["vol"].astype(np.float64), h0, 100.0)
    tib = bars_from_ends(D, ends)
    span_s = (tib.index[-1] - tib.index[0]).total_seconds() * 5 / 7
    avg_s = span_s / len(tib)
    tb = time_bars(D, int(round(avg_s / 60.0)) * 60)
    L.append(f"TIB h0 {h0:,.0f}: {len(tib):,} bars, avg {avg_s / 60:.1f} trading-min/bar | TIME bars {int(round(avg_s / 60))} min: {len(tb):,}")
    dur = pd.Series(np.diff(tib.index.asi8) / 1e9 / 60)
    L.append(f"TIB duration minutes: median {dur.median():.1f}, p10 {dur.quantile(.1):.1f}, p90 {dur.quantile(.9):.1f}")
    print("\n".join(L), flush=True)

    rng = np.random.default_rng(42)
    res, nulls = {}, {}
    sigs = {}
    for bname, b in (("TIB", tib), ("TIME", tb)):
        sig, pb = hmm_signal(b)
        sigs[bname] = (b, sig, pb)
        on = sig[b.index >= DEV_START]
        L.append(f"{bname} gate: long {np.mean(on > 0):.1%}, short {np.mean(on < 0):.1%}, off {np.mean(on == 0):.1%} of bars")
        # does the bull/bear state predict the NEXT bar? (information check, filtered posterior)
        nxt = np.log(b.close).diff().shift(-1).to_numpy()
        m = (b.index >= DEV_START) & (b.index < HOLD_START) & np.isfinite(nxt)
        L.append(f"   next-bar return after LONG gate {np.nanmean(nxt[m & (sig > 0)]) * 1e4:+.2f}bp, after SHORT gate "
                 f"{np.nanmean(nxt[m & (sig < 0)]) * 1e4:+.2f}bp, off {np.nanmean(nxt[m & (sig == 0)]) * 1e4:+.2f}bp")
        print("\n".join(L[-2:]), flush=True)
    offsets = rng.integers(0, 10**9, NULL_DRAWS)
    for bname, (b, sig, _pb) in sigs.items():
        for k in (0.5, 1.0):
            r, X = run_cell(b, sig, k)
            res[(bname, k)] = (r, X)
            valid = np.flatnonzero(np.isfinite(sigs[bname][2]))     # bars the HMM actually labelled
            n = len(valid)
            ns = []
            for off in offsets:
                sh = int(off % (n - 2000)) + 1000
                s2 = sig.copy()
                s2[valid] = np.roll(sig[valid], sh)                  # shift ONLY the labelled stretch
                rr, _ = run_cell(b, s2, k)
                ns.append(sharpe(rr[(rr.index >= DEV_START) & (rr.index < HOLD_START)]))
            nulls[(bname, k)] = np.array(ns)
            print(f"done {bname} k{k}", flush=True)

    L += ["", f"{'cell':12s} {'dev SR':>7s} {'null med':>8s} {'p':>6s} {'avg expo':>9s} {'mix SR':>7s} | "
          f"{'hold SR':>8s} {'hold mix':>8s} {'hold B&H':>8s} | {'CAGR dev':>8s} {'maxDD dev':>9s}"]
    zs_obs, zs_null = [], []
    for (bname, k), (r, X) in res.items():
        b = sigs[bname][0]
        dv = (r.index >= DEV_START) & (r.index < HOLD_START)
        ho = r.index >= HOLD_START
        sr_d, sr_h = sharpe(r[dv]), sharpe(r[ho])
        nu = nulls[(bname, k)]
        p = (np.sum(nu >= sr_d) + 1) / (len(nu) + 1)
        ex_d, ex_h = float(X[dv].mean()), float(X[ho].mean())
        mix_d = matched_mix(b, ex_d); mix_h = matched_mix(b, ex_h)
        bh = matched_mix(b, 1.0)
        eqd = (1 + r[dv]).cumprod()
        cagr = eqd.iloc[-1] ** (252 / max(len(eqd), 1)) - 1
        mdd = (eqd / eqd.cummax() - 1).min()
        L.append(f"{bname + ' k' + str(k):12s} {sr_d:+7.2f} {np.median(nu):+8.2f} {p:6.3f} {ex_d:+9.3f} "
                 f"{sharpe(mix_d[(mix_d.index >= DEV_START) & (mix_d.index < HOLD_START)]):+7.2f} | {sr_h:+8.2f} "
                 f"{sharpe(mix_h[mix_h.index >= HOLD_START]):+8.2f} {sharpe(bh[bh.index >= HOLD_START]):+8.2f} | "
                 f"{cagr:+8.1%} {mdd:+9.1%}")
        zs_obs.append((sr_d - nu.mean()) / (nu.std() + 1e-12))
        zs_null.append((nu - nu.mean()) / (nu.std() + 1e-12))
    fam = (np.sum(np.max(np.array(zs_null), axis=0) >= max(zs_obs)) + 1) / (NULL_DRAWS + 1)
    L.append(f"\nFamily max-stat gate p (4 cells, {NULL_DRAWS} shifted-gate draws): {fam:.3f}")
    (OUT / "report.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
