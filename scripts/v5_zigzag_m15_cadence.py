"""§3fo: ZigZag P(bottom) scored every 15 minutes (rolling H1 bars) vs hourly. Prereg data/v5_runs/zigzag_m15/PREREG.md"""
from __future__ import annotations
import sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_zigzag_signal import MIN_TRAIN, TOL, TRAIN_BARS, _frame, atr  # noqa: E402
from src.evaluation.controls import paired_t, vol_match  # noqa: E402

OUT = ROOT / "data/v5_runs/zigzag_m15"
START = pd.Timestamp("2015-01-01")
THR, TRAIL, TP_R, MAX_HOLD_M15, RISK, SPREAD, SWAP = 0.60, 3.0, 4.3, 480, 0.0025, 0.34, -0.06


def m1():
    d = pd.read_parquet(ROOT / "data/oanda_hf/XAUUSD_M1.parquet")
    d.index = pd.to_datetime(d.time, unit="s")
    d = d[~d.index.duplicated(keep="last")].sort_index()[["open", "high", "low", "close"]].astype(float)
    return d[d.index >= "2010-01-01"]


def h1_phase(m15: pd.DataFrame, k: int) -> pd.DataFrame:
    """H1 bars made of 4 consecutive M15 bars, the bar ENDING at minute 15*k (k=0 -> :00 grid). Index = bar close time."""
    g = m15.shift(-0)
    o = g.open.rolling(4).apply(lambda x: x[0], raw=True)
    h, l, c = g.high.rolling(4).max(), g.low.rolling(4).min(), g.close
    end = m15.index + pd.Timedelta(minutes=15)                        # M15 label = start; bar closes 15 min later
    df = pd.DataFrame(dict(open=o.values, high=h.values, low=l.values, close=c.values), index=end)
    gap = pd.Series(m15.index, index=end).diff(3) == pd.Timedelta(minutes=45)  # 4 contiguous M15 bars
    df = df[gap.values & (end.minute == (15 * k) % 60)]
    return df.dropna()


def walk(phases: dict):
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: PLC0415
    base = phases[0]
    frames = {k: _frame(v) for k, v in phases.items()}
    Fb, yb, okb = frames[0]
    P = {k: pd.Series(np.nan, index=v.index) for k, v in phases.items()}
    months = pd.date_range(START, base.index[-1] + pd.offsets.MonthBegin(1), freq="MS")
    for m0, m1_ in zip(months[:-1], months[1:]):
        n = int((base.index < m0).sum())
        hi = n - (TOL + 1)
        if hi < MIN_TRAIN:
            continue
        msk = np.zeros(len(base), bool); msk[max(0, hi - TRAIN_BARS):hi] = True; msk &= okb
        clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                             random_state=0).fit(Fb.values[msk], yb[msk])
        for k, v in phases.items():
            F, _, ok = frames[k]
            rows = (v.index >= m0) & (v.index < m1_) & ok
            if rows.any():
                P[k][rows] = clf.predict_proba(F.values[rows])[:, 1]
        print(f"{m0:%Y-%m} fires " + " ".join(f"{k}:{int((P[k][(P[k].index >= m0) & (P[k].index < m1_)] >= THR).sum())}" for k in P), flush=True)
    return P


def sim(m15, fire_t: pd.DatetimeIndex, a_h1: pd.Series):
    """fire_t = bar CLOSE times of fires; entry at the M15 bar starting at that time."""
    t = m15.index
    o, h, l = (m15[x].to_numpy() for x in ("open", "high", "low"))
    A = a_h1.reindex(t, method="ffill").to_numpy()      # last closed :00 H1 ATR known at that time
    pos = np.searchsorted(t, fire_t)
    trades, busy = [], -1
    for s in pos:
        if s >= len(t) or s <= busy or not np.isfinite(A[s]):
            continue
        e = o[s] + SPREAD; risk = TRAIL * A[s]
        sl, best, tp = e - risk, e, e + TP_R * risk
        j, px = len(t) - 1, o[-1]
        for j in range(s, len(t)):
            if l[j] <= sl: px = min(sl, o[j]); break
            if h[j] >= tp: px = max(tp, o[j]); break
            if j - s >= MAX_HOLD_M15: px = o[j]; break
            best = max(best, h[j]); sl = max(sl, best - TRAIL * A[j])
        days = (t[j] - t[s]).total_seconds() / 86400
        trades.append((t[s], t[j], e, (px - e + e * SWAP * days / 365) / risk))
        busy = j
    tr = pd.DataFrame(trades, columns=["t_in", "t_out", "entry", "R"])
    days = pd.date_range(START, t[-1].normalize(), freq="D")
    ret = pd.Series(0.0, index=days)
    for r in tr.itertuples():
        ret[r.t_out.normalize()] += RISK * r.R
    return tr, ret[ret.index.dayofweek < 5]


def sr(r):
    return float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else 0.0


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    m = m1()
    m15 = m.resample("15min", label="left", closed="left").agg(dict(open="first", high="max", low="min", close="last")).dropna()
    phases = {k: h1_phase(m15, k) for k in range(4)}
    cache = OUT / "probs.pkl"
    if cache.exists():
        P = pd.read_pickle(cache)
    else:
        P = walk(phases); pd.to_pickle(P, cache)
    a_h1 = atr(phases[0])
    fA = P[0].index[(P[0] >= THR).values & (P[0].index >= START)]
    fB = pd.DatetimeIndex(sorted(set().union(*[P[k].index[(P[k] >= THR).values & (P[k].index >= START)] for k in P])))
    m15 = m15[m15.index >= START - pd.Timedelta(days=1)]
    trA, rA = sim(m15, fA, a_h1); trB, rB = sim(m15, fB, a_h1)
    wk = (m15.index[-1] - START).days / 7
    i = rA.index.intersection(rB.index); a_, b_ = rA[i], rB[i]
    t, _ = paired_t(vol_match(b_, a_), a_)
    h = len(i) // 2
    t1, _ = paired_t(vol_match(b_[:h], a_[:h]), a_[:h]); t2, _ = paired_t(vol_match(b_[h:], a_[h:]), a_[h:])
    # earliness on shared episodes: each A entry vs the latest B entry within the 4h before it (or same time)
    early = []
    for r in trA.itertuples():
        c = trB[(trB.t_in <= r.t_in) & (trB.t_in >= r.t_in - pd.Timedelta(hours=4))]
        if len(c):
            early.append(((r.t_in - c.t_in.iloc[0]).total_seconds() / 60, (r.entry - c.entry.iloc[0]) / r.entry * 1e4))
    E = np.array(early) if early else np.zeros((0, 2))
    # random timing null for B: circular shift of B's fire times within the window
    rng, nl = np.random.default_rng(5), []
    span = (m15.index[-1] - START)
    for _ in range(100):
        sh = pd.Timedelta(seconds=int(rng.integers(30, span.days - 30) * 86400))
        ft = START + ((fB - START + sh) % span)
        ft = m15.index[np.clip(np.searchsorted(m15.index, ft), 0, len(m15) - 1)]
        nl.append(sr(sim(m15, pd.DatetimeIndex(sorted(set(ft))), a_h1)[1]))
    nl = np.array(nl)
    L = [f"§3fo ZigZag cadence, OANDA gold, {START.date()}..{m15.index[-1].date()}, Goat spread ${SPREAD}",
         f"fires: hourly {len(fA)}  every-15min {len(fB)}",
         f"A hourly : trades {len(trA)} ({len(trA) / wk:.2f}/wk) exp {trA.R.mean():+.3f}R  Sharpe {sr(rA):+.2f}  halves {sr(rA[:len(rA)//2]):+.2f}/{sr(rA[len(rA)//2:]):+.2f}",
         f"B 15-min : trades {len(trB)} ({len(trB) / wk:.2f}/wk) exp {trB.R.mean():+.3f}R  Sharpe {sr(rB):+.2f}  halves {sr(rB[:len(rB)//2]):+.2f}/{sr(rB[len(rB)//2:]):+.2f}",
         f"B vs A matched-vol paired t {t:+.2f} (halves {t1:+.2f}/{t2:+.2f})",
         f"shared episodes {len(E)}/{len(trA)}: B entered {np.mean(E[:, 0]) if len(E) else float('nan'):.0f} min earlier on average, "
         f"at a price {np.mean(E[:, 1]) if len(E) else float('nan'):+.1f}bp better (positive = B cheaper)",
         f"B random-timing null: median {np.median(nl):+.2f} 95th {np.percentile(nl, 95):+.2f} p {(nl >= sr(rB)).mean():.2f}",
         "per year Sharpe A/B: " + " ".join(f"{y}:{sr(rA[str(y)]):+.2f}/{sr(rB[str(y)]):+.2f}" for y in range(2015, 2027))]
    txt = "\n".join(L); print(txt); (OUT / "report.txt").write_text(txt + "\n")


if __name__ == "__main__":
    main()
