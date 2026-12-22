#!/usr/bin/env python3
"""ZigZag joint best-version search (Part A) + win-rate frontier at zero cost (Part B).
Prereg data/v5_runs/zigzag_best_search/PREREG.md (user 2026-12-22).

    .venv/bin/python scripts/v5_zigzag_best_search.py            # both parts
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.v5_zigzag_long_history as Z  # noqa: E402
from scripts.v5_zigzag_fall_gate import circuit, daily  # noqa: E402
from scripts.v5_zigzag_signal import atr  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "zigzag_best_search"
SPREADS = dict(cme=0.25, switch=0.34)
THRS, STOPS, TPS, HOLDS = (0.55, 0.60, 0.65, 0.70, 0.75), (2.0, 3.0, 4.0, 5.0), (2.0, 4.3, np.inf), (60, 120, 240)
INCUMBENT = (0.60, 3.0, 4.3, 120, True, True)
DISC_END, OOS_START, N_NULL = pd.Timestamp("2021-01-01"), pd.Timestamp("2021-01-01"), 200


@njit(cache=True)
def engine(o, h, l, a, tdays, fire, stop, tp_r, hold, trail, spread, swap):
    """One position at a time; returns signal bar, exit bar, R for every trade."""
    n = len(o)
    sig = np.empty(n, np.int64); ex = np.empty(n, np.int64); R = np.empty(n)
    k, i = 0, 0
    while i < n - 1:
        if not fire[i]:
            i += 1
            continue
        s = i + 1
        e = o[s] + spread
        risk = stop * a[i]
        sl, best, tp = e - risk, e, e + tp_r * risk
        j, px = n - 1, o[n - 1]
        for j in range(s, n):
            if l[j] <= sl:
                px = min(sl, o[j]); break
            if h[j] >= tp:
                px = max(tp, o[j]); break
            if j - s >= hold:
                px = o[j]; break
            if trail:
                best = max(best, h[j])
                sl = max(sl, best - stop * a[j])
        sig[k], ex[k] = i, j
        R[k] = (px - e + e * swap * (tdays[j] - tdays[s]) / 365.0) / risk
        k += 1
        i = j
    return sig[:k], ex[:k], R[:k]


class Src:
    def __init__(self, src):
        cfg = Z.SRC[src]
        self.name, self.swap, self.spread = src, cfg["swap"], SPREADS[src]
        self.start = pd.Timestamp(cfg["start"])
        g = Z.load(src, cfg["gold"])
        self.g = g
        self.p = pd.read_csv(Z.OUT / src / "probs.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(g.index).to_numpy()
        self.o, self.h, self.l = (g[x].to_numpy(np.float64) for x in ("open", "high", "low"))
        self.a = atr(g).to_numpy(np.float64)
        self.tdays = ((g.index - g.index[0]).total_seconds() / 86400).to_numpy(np.float64)
        self.cb = circuit(g, daily(g), 1.0, "day")
        r = g.close.pct_change()
        dn = r.where(r < 0, 0.0).rolling(500).std()
        self.dvhigh = (dn >= dn.rolling(2000).median()).to_numpy()
        self.ok = np.asarray(g.index >= self.start) & np.isfinite(self.a)
        self.days = pd.date_range(self.start.normalize(), g.index[-1].normalize(), freq="D")
        self.bar_day = np.clip(self.days.get_indexer(g.index.normalize()), -1, None)
        self.wk = self.days.dayofweek < 5

    def daily(self, ex, w_r):
        v = np.bincount(self.bar_day[ex], weights=w_r, minlength=len(self.days))
        return pd.Series(v, index=self.days)[self.wk]


def weights(S, sig, p, overlay):
    if not overlay or len(sig) == 0:
        return np.ones(len(sig))
    w = np.where(S.dvhigh[sig], 0.5, 1.0) * (0.5 + np.clip((p[sig] - 0.60) / 0.20, 0, 1))
    return w / w.mean()


def cell_returns(S, p, cell, spread=None, mask_end=None):
    thr, stop, tp, hold, cb, ov = cell
    fire = np.isfinite(p) & (p >= thr) & S.ok
    if cb:
        fire &= ~S.cb
    sig, ex, R = engine(S.o, S.h, S.l, S.a, S.tdays, fire, stop, tp, hold, True,
                        S.spread if spread is None else spread, S.swap)
    w = weights(S, sig, p, ov)
    return S.daily(ex, Z.RISK * R * w), sig, R


def sr(x):
    return Z.sharpe(x)


def mv_t(v, b):
    d = v * (b.std() / v.std()) - b
    return float(d.mean() / d.std() * np.sqrt(len(d)))


def part_a(L):
    cells = list(itertools.product(THRS, STOPS, TPS, HOLDS, (False, True), (False, True)))
    C, W = Src("cme"), Src("switch")
    # regression gate: incumbent without overlay == Z.backtest-equivalent base (B + breaker)
    rows = []
    for c in cells:
        rc, _, _ = cell_returns(C, C.p, c)
        rw, _, _ = cell_returns(W, W.p, c)
        rows.append(dict(cell=c, cme_disc=sr(rc[rc.index < DISC_END]), cme_oos=sr(rc[rc.index >= OOS_START]),
                         sw_oos=sr(rw[rw.index >= OOS_START]), sw_full=sr(rw)))
    A = pd.DataFrame(rows)
    pick = A.loc[A.cme_disc.idxmax()]
    inc = A[A.cell == INCUMBENT].iloc[0]
    base = A[A.cell == (0.60, 3.0, 4.3, 120, True, False)].iloc[0]
    rk = A.cme_disc.rank(ascending=False)
    L += [f"PART A: 720-cell joint grid. CME disc 2012-2020 | OOS CME 2021-26, Switch 2021-26 (spread CME $0.25, Switch $0.34)",
          f"  regression: B+breaker (no overlay) Sharpe CME full {sr(cell_returns(C, C.p, (0.60, 3.0, 4.3, 120, True, False))[0]):+.2f}"
          f" (known 0.56 at $0.25), Switch full {base.sw_full:+.2f} (known 0.52 at $0.25; here $0.34)",
          f"  rank agreement: Spearman(CME disc, CME OOS) {A.cme_disc.corr(A.cme_oos, method='spearman'):+.2f}, "
          f"(CME disc, Switch OOS) {A.cme_disc.corr(A.sw_oos, method='spearman'):+.2f}",
          "", f"  {'cell (thr, stop, TP, hold, breaker, overlay)':<44} {'CMEdisc':>8} {'CMEoos':>7} {'SWoos':>6} {'SWfull':>7} rank"]
    fmt = lambda c: f"thr {c[0]:.2f} stop {c[1]:.0f} TP {'none' if np.isinf(c[2]) else c[2]} hold {c[3]} {'CB' if c[4] else '--'} {'OV' if c[5] else '--'}"  # noqa: E731
    for _, r in A.sort_values("cme_disc", ascending=False).head(10).iterrows():
        L.append(f"  {fmt(r.cell):<44} {r.cme_disc:>+8.2f} {r.cme_oos:>+7.2f} {r.sw_oos:>+6.2f} {r.sw_full:>+7.2f} {rk[r.name]:>4.0f}")
    L.append(f"  {'INCUMBENT ' + fmt(inc.cell):<44} {inc.cme_disc:>+8.2f} {inc.cme_oos:>+7.2f} {inc.sw_oos:>+6.2f} {inc.sw_full:>+7.2f} {rk[inc.name]:>4.0f}")
    L.append(f"  top-10 by CME OOS instead (hindsight, for reference): " +
             "; ".join(f"{fmt(r.cell)} {r.cme_oos:+.2f}/{r.sw_oos:+.2f}" for _, r in A.sort_values("cme_oos", ascending=False).head(3).iterrows()))

    # null: max discovery Sharpe over the grid under circular shifts of p
    s0 = int((C.g.index < C.start).sum()); s1 = int((C.g.index < DISC_END).sum())
    rng = np.random.default_rng(11)
    shifts = rng.integers(500, s1 - s0 - 500, N_NULL)
    nul = []
    for kk in shifts:
        pz = C.p.copy()
        pz[s0:s1] = np.roll(C.p[s0:s1], int(kk))
        best = -9.0
        for c in cells:
            r, _, _ = cell_returns(C, pz, c)
            best = max(best, sr(r[r.index < DISC_END]))
        nul.append(best)
    nul = np.array(nul)
    p_null = float((nul >= pick.cme_disc).mean())
    # OOS paired t pick vs incumbent, and 2x spread
    out = {}
    for S in (C, W):
        rp, _, _ = cell_returns(S, S.p, pick.cell)
        ri, _, _ = cell_returns(S, S.p, INCUMBENT)
        r2, _, _ = cell_returns(S, S.p, pick.cell, spread=2 * S.spread)
        m = rp.index >= OOS_START
        out[S.name] = (mv_t(rp[m], ri[m]), sr(r2[m]))
    ok = (nul.size and pick.cme_disc > np.percentile(nul, 95)) and all(v[0] >= 1.65 and v[1] > 0 for v in out.values())
    L += ["", f"  max-of-grid random-timing null (CME disc, {N_NULL} shifts): median {np.median(nul):+.2f}, "
          f"95th {np.percentile(nul, 95):+.2f}; pick {pick.cme_disc:+.2f} -> p {p_null:.3f}",
          f"  pick vs incumbent OOS (matched-vol paired t): CME {out['cme'][0]:+.2f}, Switch {out['switch'][0]:+.2f};"
          f" pick at 2x spread OOS: CME {out['cme'][1]:+.2f}, Switch {out['switch'][1]:+.2f}",
          f"PART A VERDICT: {'PASS - ' + fmt(pick.cell) if ok else 'FAIL - keep the incumbent'}"]
    A.assign(cell=A.cell.map(fmt)).to_csv(OUT / "grid.csv", index=False)
    return C, W


def part_b(L, C, W):
    L += ["", "PART B: win-rate frontier, fixed bracket (no trail), breaker on, ZERO spread; random = same bracket on random bars",
          f"  {'src':<6} {'thr':>4} {'TP':>5} {'SL':>4} {'trades/yr':>9} {'win%':>6} {'random win%':>11} {'lift':>6} "
          f"{'EV gross R':>10} {'EV at Goat R':>12}"]
    rng = np.random.default_rng(5)
    rows = []
    for S in (C, W):
        yrs = (S.g.index[-1] - S.start).days / 365.25
        elig = np.flatnonzero(S.ok & np.isfinite(S.p) & ~S.cb)
        for thr, tp, sl in itertools.product((0.60, 0.70, 0.80), (0.1, 0.25, 0.5, 1.0), (2.0, 3.0, 5.0, 10.0)):
            fire = np.isfinite(S.p) & (S.p >= thr) & S.ok & ~S.cb
            _, _, R0 = engine(S.o, S.h, S.l, S.a, S.tdays, fire, sl, tp / sl, 120, False, 0.0, 0.0)
            _, _, Rg = engine(S.o, S.h, S.l, S.a, S.tdays, fire, sl, tp / sl, 120, False, 0.34, S.swap)
            n = len(R0)
            rw = []
            for _ in range(50):
                f = np.zeros(len(S.o), np.bool_)
                f[rng.choice(elig, min(n * 3, len(elig)), replace=False)] = True
                _, _, Rr = engine(S.o, S.h, S.l, S.a, S.tdays, f, sl, tp / sl, 120, False, 0.0, 0.0)
                rw.append((Rr > 0).mean())
            rows.append(dict(src=S.name, thr=thr, tp=tp, sl=sl, n_yr=n / yrs, win=(R0 > 0).mean(), rnd=np.mean(rw),
                             ev0=R0.mean(), evg=Rg.mean()))
    B = pd.DataFrame(rows)
    B["lift"] = B.win - B.rnd
    B.to_csv(OUT / "winrate.csv", index=False)
    for src in ("cme", "switch"):
        b = B[B.src == src]
        show = pd.concat([b.sort_values("win", ascending=False).head(6), b.sort_values("lift", ascending=False).head(4)]).drop_duplicates()
        for _, r in show.iterrows():
            L.append(f"  {r.src:<6} {r.thr:>4.2f} {r.tp:>5.2f} {r.sl:>4.0f} {r.n_yr:>9.1f} {r.win:>6.1%} {r.rnd:>11.1%} "
                     f"{100 * r.lift:>+5.1f}pp {r.ev0:>+10.3f} {r.evg:>+12.3f}")
        L.append("")
    L.append("  TP/SL in ATR of the signal bar; first block per source = top win rates, then the cells with the most lift over random.")


def load_top(S):
    return pd.read_csv(Z.OUT / S.name / "probs_top.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(S.g.index).to_numpy()


def short_trades(S, pt, cell, spread=None):
    thr, stop, tp, hold = cell
    fire = np.isfinite(pt) & (pt >= thr) & S.ok
    return engine(-S.o, -S.l, -S.h, S.a, S.tdays, fire, stop, tp, hold, True,
                  S.spread if spread is None else spread, 0.0)


def short_returns(S, pt, cell, spread=None):
    sig, ex, R = short_trades(S, pt, cell, spread)
    return S.daily(ex, Z.RISK * R)


@njit(cache=True)
def ls_engine(o, h, l, a, tdays, fl, fs, ls, lt, lh, ss, st, sh, spread, swap):
    """One position at a time: long on fl (long wins a tie), short on fs. Returns signal bar, exit bar, side, R."""
    n = len(o)
    sig = np.empty(n, np.int64); ex = np.empty(n, np.int64); side = np.empty(n); R = np.empty(n)
    k, i = 0, 0
    while i < n - 1:
        if fl[i]:
            d, stop, tp_r, hold, sw = 1.0, ls, lt, lh, swap
        elif fs[i]:
            d, stop, tp_r, hold, sw = -1.0, ss, st, sh, 0.0
        else:
            i += 1
            continue
        s = i + 1
        e = d * o[s] + spread
        risk = stop * a[i]
        sl, best, tp = e - risk, e, e + tp_r * risk
        j, px = n - 1, d * o[n - 1]
        for j in range(s, n):
            hi = h[j] if d > 0 else -l[j]
            lo = l[j] if d > 0 else -h[j]
            op = d * o[j]
            if lo <= sl:
                px = min(sl, op); break
            if hi >= tp:
                px = max(tp, op); break
            if j - s >= hold:
                px = op; break
            best = max(best, hi)
            sl = max(sl, best - stop * a[j])
        sig[k], ex[k], side[k] = i, j, d
        R[k] = (px - e + abs(e) * sw * (tdays[j] - tdays[s]) / 365.0) / risk
        k += 1
        i = j
    return sig[:k], ex[:k], side[:k], R[:k]


def part_c(L, C, W):
    cells = list(itertools.product(THRS, STOPS, TPS, HOLDS))
    for S in (C, W):
        S.pt = load_top(S)
    rows = []
    for c in cells:
        rc, rw = short_returns(C, C.pt, c), short_returns(W, W.pt, c)
        rows.append(dict(cell=c, cme_disc=sr(rc[rc.index < DISC_END]), cme_oos=sr(rc[rc.index >= OOS_START]),
                         sw_oos=sr(rw[rw.index >= OOS_START]), sw_full=sr(rw)))
    A = pd.DataFrame(rows)
    pick = A.loc[A.cme_disc.idxmax()]
    fmt = lambda c: f"thr {c[0]:.2f} stop {c[1]:.0f} TP {'none' if np.isinf(c[2]) else c[2]} hold {c[3]}"  # noqa: E731
    L += ["", "PART C: SELL THE TOPS (mirror top-detector P(top), short, swap 0)",
          f"  rank agreement: Spearman(CME disc, CME OOS) {A.cme_disc.corr(A.cme_oos, method='spearman'):+.2f}, "
          f"(CME disc, Switch OOS) {A.cme_disc.corr(A.sw_oos, method='spearman'):+.2f}",
          f"  cells with Sharpe > 0: CME disc {(A.cme_disc > 0).sum()}/180, CME OOS {(A.cme_oos > 0).sum()}/180, "
          f"Switch OOS {(A.sw_oos > 0).sum()}/180",
          f"  {'cell':<36} {'CMEdisc':>8} {'CMEoos':>7} {'SWoos':>6} {'SWfull':>7}"]
    for _, r in A.sort_values("cme_disc", ascending=False).head(5).iterrows():
        L.append(f"  {fmt(r.cell):<36} {r.cme_disc:>+8.2f} {r.cme_oos:>+7.2f} {r.sw_oos:>+6.2f} {r.sw_full:>+7.2f}")
    # random-timing null on the grid max (shift P(top) in the CME discovery window)
    s0 = int((C.g.index < C.start).sum()); s1 = int((C.g.index < DISC_END).sum())
    rng = np.random.default_rng(12)
    nul = []
    for kk in rng.integers(500, s1 - s0 - 500, N_NULL):
        pz = C.pt.copy()
        pz[s0:s1] = np.roll(C.pt[s0:s1], int(kk))
        nul.append(max(sr(short_returns(C, pz, c)[lambda x: x.index < DISC_END]) for c in cells))
    nul = np.array(nul)
    # random-timing shorts at the pick's exits, OOS, both sources (the drift-adjusted benchmark)
    out = {}
    for S in (C, W):
        r = short_returns(S, S.pt, pick.cell)
        m = r.index >= OOS_START
        a0 = int((S.g.index < OOS_START).sum())
        rr = []
        for kk in rng.integers(500, len(S.g) - a0 - 500, 100):
            pz = S.pt.copy()
            pz[a0:] = np.roll(S.pt[a0:], int(kk))
            x = short_returns(S, pz, pick.cell)
            rr.append(sr(x[x.index >= OOS_START]))
        r2 = short_returns(S, S.pt, pick.cell, spread=2 * S.spread)
        # C2: incumbent long + this short, vs incumbent alone
        thr, stop, tp, hold = pick.cell
        fl = np.isfinite(S.p) & (S.p >= 0.60) & S.ok & ~S.cb
        fs = np.isfinite(S.pt) & (S.pt >= thr) & S.ok
        sig, ex, side, R = ls_engine(S.o, S.h, S.l, S.a, S.tdays, fl, fs, 3.0, 4.3, 120, stop, tp, hold, S.spread, S.swap)
        w = np.ones(len(R))
        lm = side > 0
        w[lm] = weights(S, sig[lm], S.p, True)
        rls = S.daily(ex, Z.RISK * R * w)
        ri, _, _ = cell_returns(S, S.p, INCUMBENT)
        out[S.name] = dict(sr=sr(r[m]), rnd_med=float(np.median(rr)), rnd95=float(np.percentile(rr, 95)),
                           p=float((np.array(rr) >= sr(r[m])).mean()), sr2x=sr(r2[r2.index >= OOS_START]),
                           ls=sr(rls[rls.index >= OOS_START]), inc=sr(ri[ri.index >= OOS_START]),
                           t_ls=mv_t(rls[rls.index >= OOS_START], ri[ri.index >= OOS_START]), short_share=float((~lm).mean()))
    L += [f"  max-of-grid random-timing null (CME disc): median {np.median(nul):+.2f}, 95th {np.percentile(nul, 95):+.2f}; "
          f"pick {fmt(pick.cell)} {pick.cme_disc:+.2f} -> p {(nul >= pick.cme_disc).mean():.3f}"]
    for k, v in out.items():
        L.append(f"  {k.upper():<6} OOS 2021+: short pick Sharpe {v['sr']:+.2f} vs random-timing shorts median {v['rnd_med']:+.2f} "
                 f"(95th {v['rnd95']:+.2f}, p {v['p']:.2f}); 2x spread {v['sr2x']:+.2f}")
        L.append(f"  {'':<6} C2 long+short {v['ls']:+.2f} ({100 * v['short_share']:.0f}% shorts) vs incumbent long-only "
                 f"{v['inc']:+.2f}: matched-vol t {v['t_ls']:+.2f}")
    ok1 = pick.cme_disc > np.percentile(nul, 95) and all(v["p"] < 0.05 and v["sr2x"] > 0 for v in out.values())
    ok2 = all(v["t_ls"] >= 1.65 for v in out.values())
    L.append(f"PART C VERDICT: C1 short-only {'PASS' if ok1 else 'FAIL'}; C2 long+short {'PASS' if ok2 else 'FAIL'}")
    A.assign(cell=A.cell.map(fmt)).to_csv(OUT / "grid_short.csv", index=False)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    L = ["ZIGZAG BEST-VERSION SEARCH + WIN-RATE FRONTIER (prereg data/v5_runs/zigzag_best_search/PREREG.md)"]
    C, W = part_a(L)
    part_b(L, C, W)
    part_c(L, C, W)
    txt = "\n".join(L)
    print(txt)
    (OUT / "report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
