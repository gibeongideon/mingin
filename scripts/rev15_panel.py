#!/usr/bin/env python3
"""Round 3 of the NY-15:00 reversal programme (data/v5_runs/reversal15/PREREG.md, ROUND 3):
E14 a panel time-of-day scan for the SAME behaviour (or its opposite) at every anchor on 25 instruments,
E15 an uncorrelated basket (chosen on pre-2024 only, plus the biased "confirmed" set),
E16 the combination with the live book, and
E17 a 100K account with a 10K max DD and a 5K daily DD.

    python scripts/rev15_panel.py            -> data/v5_runs/reversal15/round3_report.txt (+ round3_daily.csv)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from scripts.rev15_lab import COST, RAW_XAU, GOAT_XAU, SYMS, load, post, pre, stats, table  # noqa: E402
from src.evaluation.controls import paired_t, reality_check  # noqa: E402

OUT = ROOT / "data" / "v5_runs" / "reversal15"
LIVE = ROOT / "data" / "v5_runs" / "dts" / "combine" / "sleeves_daily.csv"
ANCHORS = list(range(60, 1440, 30))          # 01:00 .. 23:30 NY
L: list[str] = []


def out(s: str = "") -> None:
    print(s, flush=True)
    L.append(s)


def sr(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / x.std() * np.sqrt(252)) if len(x) > 20 and x.std() > 0 else np.nan


def hm(a: int) -> str:
    return f"{a // 60:02d}:{a % 60:02d}"


# ------------------------------------------------------------------ E14
def E14():
    out("=" * 110 + "\nE14 PANEL SCAN: fade the 60 min before each NY anchor, hold 30 min (two-sided), 25 instruments")
    cells, G = [], {}
    for s in SYMS:
        for a in ANCHORS:
            if a + 30 > 1440:
                continue
            try:
                t = table(s, sig=(a - 60, a), trade=(a, a + 30))
            except Exception:  # noqa: BLE001
                continue
            p = t.pnl
            n_pre = int((pre(p).fillna(0) != 0).sum())
            if n_pre < 500:
                continue
            k = f"{s}@{hm(a)}"
            G[k] = p
            a_, b_ = stats(pre(p)), stats(post(p))
            cells.append(dict(cell=k, sym=s, anchor=hm(a), n_pre=n_pre, bp_pre=a_["bp"], t_pre=a_["t"],
                              bp_24=b_["bp"], t_24=b_["t"], cost=COST[s]))
    C = pd.DataFrame(cells)
    A = pd.DataFrame(G)
    P = pre(A).fillna(0.0)
    P = P[(P != 0).any(axis=1)]
    M = np.hstack([P.values, -P.values])                 # two-sided: reversal and continuation
    t_obs, mx = reality_check(M, n=300, blk=5, seed=20261216)
    thr = float(np.quantile(mx, 0.95))
    out(f"  {len(C)} cells; null 95% max-t {thr:.2f}; best observed {t_obs.max():.2f}; family p {(mx >= t_obs.max()).mean():.3f}")
    C["side"] = np.where(C.t_pre > 0, "REVERSAL", "CONTINUATION")
    sgn = np.sign(C.t_pre)
    C["net_pre"] = sgn * C.bp_pre - C.cost
    C["net_24"] = sgn * C.bp_24 - C.cost
    C["sig"] = C.t_pre.abs() > thr
    S = C[C.sig].sort_values("t_pre", key=abs, ascending=False)
    out(f"  significant cells: {len(S)} (REVERSAL {int((S.side == 'REVERSAL').sum())}, CONTINUATION {int((S.side == 'CONTINUATION').sum())})")
    out(S.head(40).to_string(index=False, float_format=lambda v: f"{v:+.2f}"))
    out("  per-instrument count of significant anchors: " + ", ".join(f"{k}:{v}" for k, v in S.sym.value_counts().items()))
    return C, A, thr


# ------------------------------------------------------------------ E15
def E15(C: pd.DataFrame, A: pd.DataFrame, thr: float):
    out("=" * 110 + "\nE15 BASKETS (net of cost; daily pnl in bp of unit notional)")
    cand = C[C.sig & (C.net_pre > 0)].copy()
    cand = cand.sort_values("t_pre", key=abs, ascending=False).drop_duplicates("sym")
    net = {}
    for _, r in cand.iterrows():
        p = A[r.cell] * np.sign(r.t_pre)
        net[r.cell] = (p - np.where(p.fillna(0) != 0, r.cost, 0)).fillna(0) / 1e4
    N = pd.DataFrame(net)
    keep = []
    corr = pre(N).corr()
    for c in N.columns:                                   # already ordered by |t| (best first)
        if all(abs(corr.loc[c, k]) <= 0.3 for k in keep):
            keep.append(c)
    out(f"  E15a candidates (significant, pre-2024 net > 0, best per instrument): {list(N.columns)}")
    out(f"  E15a kept after the corr <= 0.3 cluster rule: {keep}")
    Z = N[keep]
    Z = Z / Z.std()                                       # equal risk
    basket = Z.mean(axis=1)
    out(f"  E15a basket net SR: 2010-23 {sr(pre(basket)):+.2f} | 2024+ {sr(post(basket)):+.2f}   <- fair test (chosen pre-2024 only)")
    for c in keep:
        out(f"     {c:<22} net SR pre {sr(pre(N[c])):+.2f}  2024+ {sr(post(N[c])):+.2f}")
    conf = [c for c in keep if sr(post(N[c])) > 0]
    b2 = (N[conf] / N[conf].std()).mean(axis=1) if conf else pd.Series(0.0, index=N.index)
    out(f"  E15b confirmed (2024+ net > 0; BIASED by construction): {conf} -> 2024+ SR {sr(post(b2)):+.2f}")
    if keep:
        out("  pre-2024 corr matrix of the kept legs:\n" + pre(N[keep]).corr().round(2).to_string())
    return basket.rename("PANEL_A"), b2.rename("PANEL_B"), N


# ------------------------------------------------------------------ gold REV_B with the live safety stop
def rev_b(cost_bp: float) -> pd.Series:
    D = load("XAUUSD")
    t = table("XAUUSD", trade=(960, 990))
    hi = pd.Series(np.nanmax(D["high"][:, 192:198], axis=1), index=D["days"]).reindex(t.index)
    lo = pd.Series(np.nanmin(D["low"][:, 192:198], axis=1), index=D["days"]).reindex(t.index)
    atr_px = t.atr_bp * t.to / 1e4 * 1.0               # the 15:00-hour mean range ~ H1 ATR
    stop = 2 * atr_px
    adverse = np.where(t.pos > 0, t.to - lo, hi - t.to)
    hit = (adverse >= stop) & (t.pos != 0)
    pnl = np.where(hit, -(stop / t.to * 1e4), t.pos * t["T"])
    s = pd.Series(pnl, index=t.index).where(t.pos.notna())
    out(f"  REV_B safety-stop hits: {int(hit.sum())} of {int((t.pos != 0).sum())} trades")
    return ((s - np.where(s.fillna(0) != 0, cost_bp, 0)) / 1e4).fillna(0)


# ------------------------------------------------------------------ E16 / E17
def boot_paths(r: np.ndarray, n_paths: int = 5000, h: int = 252, blk: int = 5, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    T = len(r)
    out_ = np.empty((n_paths, h))
    for i in range(n_paths):
        idx, j = np.empty(h, dtype=np.int64), 0
        while j < h:
            s0, ln = rng.integers(T), rng.geometric(1 / blk)
            ln = min(ln, h - j)
            idx[j:j + ln] = (s0 + np.arange(ln)) % T
            j += ln
        out_[i] = r[idx]
    return out_


def acct(r: pd.Series, name: str, equity: float = 100_000, dd_lim: float = 0.10, day_lim: float = 0.05):
    r = r.fillna(0)
    r = r[r.index.dayofweek < 5]
    unit = r / (r.std() * np.sqrt(252))                   # 1.0 = 100% annual vol
    base_paths = boot_paths(unit.values)
    best = None
    for vol in np.arange(0.01, 0.60, 0.005):
        x = base_paths * vol
        eq = np.cumprod(1 + x, axis=1)
        peak = np.maximum.accumulate(np.concatenate([np.ones((len(eq), 1)), eq], axis=1), axis=1)[:, 1:]
        mdd = 1 - (eq / peak).min(axis=1)
        p95 = np.quantile(mdd, 0.95)
        pday = (x.min(axis=1) < -day_lim).mean()
        if p95 <= 0.08 and pday < 0.005:
            best = (vol, x, eq, mdd)
        else:
            break
    if best is None:
        out(f"  {name}: no dial meets the limits"); return None
    vol, x, eq, mdd = best
    pnl12 = (eq[:, -1] - 1) * equity
    hist = unit * vol
    heq = (1 + hist).cumprod()
    hdd = 1 - heq / heq.cummax()
    yearly = hist.groupby(hist.index.year).apply(lambda v: (1 + v).prod() - 1) * equity
    monthly = hist.groupby([hist.index.year, hist.index.month]).apply(lambda v: (1 + v).prod() - 1)
    from v5_gft_check import challenge  # noqa: PLC0415
    rules = dict(targets=(0.08, 0.05), daily=0.05, maxloss=0.10, split=0.80, consistency=1.0)
    rr = unit.values * 0.10
    pr = challenge(rr, rr.std() * np.sqrt(252), vol, None, 0.0, False, False, rules=rules)
    out(f"  {name:<34} SR {sr(r):+.2f} | dial {vol * 100:4.1f}% vol | 12-month $: mean {pnl12.mean():>+8,.0f} median {np.median(pnl12):>+8,.0f} "
        f"5th pct {np.quantile(pnl12, 0.05):>+8,.0f} | P(maxDD>10K) {(mdd > dd_lim).mean() * 100:4.1f}% P(day<-5K) {(x.min(axis=1) < -day_lim).mean() * 100:4.2f}% "
        f"| hist worst day {hist.min() * equity:>+7,.0f} maxDD {hdd.max() * equity:>7,.0f} | win days {(hist[hist != 0] > 0).mean() * 100:.0f}% "
        f"months {(monthly > 0).mean() * 100:.0f}% | FP2step pass {pr[0]:.0f}% in {pr[1]:.1f} mo")
    out("     history $ by year: " + "  ".join(f"{y}:{v:+,.0f}" for y, v in yearly.items()))
    return vol


def E16_E17(panel_a: pd.Series, panel_b: pd.Series):
    out("=" * 110 + "\nE16 COMBINE WITH THE LIVE BOOK  +  E17 100K ACCOUNT (10K max DD, 5K daily DD)")
    live = pd.read_csv(LIVE, index_col=0, parse_dates=True)
    live = live[live.index.dayofweek < 5]
    rb_raw, rb_goat = rev_b(RAW_XAU), rev_b(GOAT_XAU)
    D = pd.DataFrame({"BOOK": live.BOOK, "NAS": live.NAS}).join(
        pd.DataFrame({"REV_B": rb_raw, "REV_B_GOAT": rb_goat, "PANEL_A": panel_a, "PANEL_B": panel_b}), how="left").fillna(0)
    D = D[D.index >= "2016-01-01"]
    D.to_csv(OUT / "round3_daily.csv")
    out("  correlation (2016-2026):\n" + D.corr().round(3).to_string())

    def eqr(cols):
        z = D[cols] / D[cols].std()
        return z.mean(axis=1)

    combos = {"BOOK+NAS (live today)": ["BOOK", "NAS"], "REV_B alone (raw cost)": ["REV_B"],
              "REV_B alone (Goat cost)": ["REV_B_GOAT"], "BOOK+NAS+REV_B": ["BOOK", "NAS", "REV_B"],
              "BOOK+NAS+REV_B+PANEL_A": ["BOOK", "NAS", "REV_B", "PANEL_A"], "REV_B+PANEL_A": ["REV_B", "PANEL_A"],
              "BOOK+NAS+REV_B+PANEL_B (biased)": ["BOOK", "NAS", "REV_B", "PANEL_B"]}
    base = eqr(["BOOK", "NAS"])
    for k, cols in combos.items():
        if any(D[c].std() == 0 for c in cols):
            continue
        s = eqr(cols)
        pt, _ = paired_t(s, base)
        out(f"  {k:<34} Sharpe 2016-26 {sr(s):+.2f} | last 3y {sr(s[s.index >= '2024-01-01']):+.2f} | vs BOOK+NAS paired t {pt:+.2f}")
    out("")
    for k, cols in combos.items():
        if any(D[c].std() == 0 for c in cols):
            continue
        acct(eqr(cols), k)


def main() -> None:
    if "--acct-only" in sys.argv:
        d = pd.read_csv(OUT / "round3_daily.csv", index_col=0, parse_dates=True)
        E16_E17(d.PANEL_A, d.PANEL_B)
        (OUT / "round3_account.txt").write_text("\n".join(L) + "\n")
        return
    C, A, thr = E14()
    pa, pb, _ = E15(C, A, thr)
    E16_E17(pa, pb)
    C.to_csv(OUT / "round3_cells.csv", index=False)
    (OUT / "round3_report.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
