"""THE CONTROLS, AS CODE: one canonical copy of every test that has killed a false positive in this repo.

Until 2026-12-08 these were copy-pasted across 4-8 scripts. The bodies below are copied VERBATIM from the
named canonical source (do not "improve" them: the known answers in tests/test_controls.py pin them), plus
the three controls §3fd needed and one `verdict_card` that prints the standard pass bar.

  reality_check            gross stationary-bootstrap max-stat      scripts/v5_intraday_m1.py:237
  family_p                 net statistic vs that gross null          scripts/dts_family_a.py:160 (family_test)
  maxstat_signed           signed max-stat over cells (block)        scripts/v5_exog_signals.py:132
  vol_match / paired_t     matched-vol paired t (control: RANK #24)  scripts/v5_btc_two_cell.py:81-86
  assert_fixed_event_set   exit tests must not change entries (#14)  scripts/v5_zigzag_two_axis_sizing.py:188
  intrabar_leak            forward-stamped bar screen (> 0.15 leaks) scripts/v5_pooled_bottom_detector.py:85
  drift_baseline           EV of a RANDOM entry, same units          §3fd (trigger-day sampling was biased +0.28R)
  random_filter_pctile     filter vs same-count random drop (#15)    §3fd B2/C
  placebo_pctile           same dates, random instrument             §3fd D1
  deflated_sharpe_ratio / pbo_cscv / probe_lookahead are re-exported from their modules.

Rules these encode (RANK.MD, RULES.MD): bootstrap GROSS and price the cost deterministically; benchmark
against holding/drift, never zero; score a filter against a random same-size drop; gate overlays at matched
vol; hold the event set fixed for exit tests; open the holdout once.
"""
from __future__ import annotations

from typing import Callable, Iterable

import numpy as np
import pandas as pd

from src.evaluation.dsr_pbo import deflated_sharpe_ratio, pbo_cscv, probabilistic_sharpe_ratio  # noqa: F401
from src.evaluation.lookahead_probe import probe_lookahead, probe_many  # noqa: F401

N_BOOT, BLOCK = 1000, 5


# ------------------------------------------------------------------ family significance
def reality_check(A: np.ndarray, n: int = N_BOOT, blk: int = BLOCK, seed: int = 11):
    """Stationary bootstrap (mean block `blk`) of the recentred columns; statistic = max over the
    cells of the studentised mean. Signed, one-sided."""
    T = len(A)
    sd = A.std(axis=0)
    t_obs = np.sqrt(T) * A.mean(axis=0) / sd
    Ac = A - A.mean(axis=0)
    rng = np.random.default_rng(seed)
    mx = np.empty(n)
    for b in range(n):
        idx = np.empty(T, dtype=np.int64)
        i = 0
        while i < T:
            s0, ln = rng.integers(T), rng.geometric(1 / blk)
            ln = min(ln, T - i)
            idx[i:i + ln] = (s0 + np.arange(ln)) % T
            i += ln
        x = Ac[idx]
        mx[b] = (np.sqrt(T) * x.mean(axis=0) / sd).max()
    return t_obs, mx


def family_p(G: np.ndarray | pd.DataFrame, K: np.ndarray | pd.DataFrame | None = None, n: int = N_BOOT,
             blk: int = BLOCK, seed: int = 19) -> dict:
    """GROSS bootstrap null, NET statistic (memory: bootstrap-gross-not-net). G = gross daily returns per
    cell (T x cells), K = the cost per day per cell (same shape) or None. Returns the best net cell and its
    family p, exactly as dts_family_a.family_test."""
    cols = list(G.columns) if isinstance(G, pd.DataFrame) else list(range(np.shape(G)[1]))
    A = np.asarray(G, float)
    Kc = np.zeros_like(A) if K is None else np.asarray(K, float)
    t_g, mx = reality_check(A, n=n, blk=blk, seed=seed)
    t_net = np.sqrt(len(A)) * (A - Kc).mean(0) / A.std(0)
    best = int(np.nanargmax(t_net))
    return dict(best=cols[best], t_net=float(t_net[best]), p=float((mx >= t_net[best]).mean()),
                t_gross_max=float(t_g.max()), p_gross=float((mx >= t_g.max()).mean()),
                null95=float(np.quantile(mx, 0.95)), t_net_all=dict(zip(cols, t_net.round(3))))


def maxstat_signed(store: dict, draws: int, block: int = 25, seed: int = 11) -> dict:
    rng = np.random.default_rng(seed)
    obs = {k: a.mean()/(a.std()/np.sqrt(len(a))) for k, a in store.items()}
    best = max(obs, key=lambda k: obs[k])
    mx = np.empty(draws)
    for i in range(draws):
        m = -9e9
        for a in store.values():
            n = len(a); nb = int(np.ceil(n/block))
            st = rng.integers(0, max(n-block, 1), nb)
            b = np.concatenate([a[x:x+block] for x in st])[:n] - a.mean()
            m = max(m, b.mean()/(b.std()/np.sqrt(n)))
        mx[i] = m
    q = lambda v: float(np.percentile(mx, v))  # noqa: E731
    return dict(cells=len(store), draws=draws, best_cell=best, observed_t=float(obs[best]),
                p50=q(50), p95=q(95), p99=q(99), p_value=float(np.mean(mx >= obs[best])))


# ------------------------------------------------------------------ overlay / combination tests
def vol_match(a: pd.Series, b: pd.Series) -> pd.Series:
    sa, sb = a.std(), b.std()
    return a * (sb / sa) if sa > 0 else a


def paired_t(a: pd.Series, b: pd.Series) -> tuple:
    """Matched-vol paired t of (a - b). Positive means `a` beats `b`."""
    i = a.index.intersection(b.index)
    x, y = a.reindex(i), b.reindex(i)
    d = vol_match(x, y) - y
    if d.std(ddof=1) == 0:
        return np.nan, 0
    return float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))), len(d)


def assert_fixed_event_set(control: pd.DataFrame, candidate: pd.DataFrame,
                           columns: Iterable[str] = ("t_in", "t_out", "R")) -> None:
    columns = list(columns)
    if not control[columns].equals(candidate[columns]):
        raise AssertionError("candidate changed the accepted entries or trade outcomes")


# ------------------------------------------------------------------ data screens
def intrabar_leak(d: pd.DataFrame) -> float:
    """|corr(clpos[t], ret[t+1])|. Clean GOLD 0.021, NDX 0.078; leaking USDJPY 0.317, EURUSD 0.420.
    A threshold of 0.15 sits in the gap (memory: fx-d1-forward-stamped-leak)."""
    c = d["close"].pct_change()
    x = (d["close"] - d["low"]) / (d["high"] - d["low"]).replace(0, np.nan)
    nx = c.shift(-1)
    ok = x.notna() & nx.notna()
    return float(abs(x[ok].corr(nx[ok]))) if ok.sum() > 300 else 0.0


def daily_bar_check(idx: pd.DatetimeIndex, max_median_gap_days: float = 3.0) -> None:
    """Refuse a 'daily' series that is not daily (memory: yahoo-range-max-quarterly-trap)."""
    gap = pd.Series(pd.DatetimeIndex(idx)).diff().dt.days.median()
    if not gap <= max_median_gap_days:
        raise AssertionError(f"not daily bars: median gap {gap} days")


# ------------------------------------------------------------------ baselines and placebo controls
def drift_baseline(sample_ev: Callable[[np.random.Generator], float], n: int = 5000, seed: int = 19) -> float:
    """Mean EV of a RANDOM entry drawn by `sample_ev(rng)` (random day AND random slot, held the same way,
    in the same units as the rule). Never sample only on trigger days: that biased §3fd by +0.28R."""
    rng = np.random.default_rng(seed)
    v = np.array([sample_ev(rng) for _ in range(n)], float)
    return float(np.nanmean(v))


def random_filter_pctile(score: Callable[[np.ndarray], float], pool: np.ndarray, n_keep: int,
                         observed: float, draws: int = 1000, seed: int = 19) -> dict:
    """A filter that keeps n_keep of the events in `pool` vs `draws` random same-count subsets.
    `score(idx)` returns the metric (e.g. book Sharpe) for a subset of event indices."""
    rng = np.random.default_rng(seed)
    ctl = np.array([score(rng.choice(pool, n_keep, replace=False)) for _ in range(draws)], float)
    return dict(pctile=float(100 * (ctl < observed).mean()), median=float(np.nanmedian(ctl)),
                p95=float(np.nanpercentile(ctl, 95)))


def placebo_pctile(observed: float, placebo_draws: np.ndarray) -> dict:
    """Event mean vs a same-dates random-instrument placebo distribution (the placebo cancels the
    survivorship of a survivor-only universe, which a SPY benchmark does not)."""
    pl = np.asarray(placebo_draws, float)
    return dict(pctile=float(100 * (pl < observed).mean()), placebo_mean=float(np.nanmean(pl)))


# ------------------------------------------------------------------ the pass bar
def sharpe(x, periods: int = 252) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(x.mean() / x.std() * np.sqrt(periods)) if len(x) > 1 and x.std() > 0 else float("nan")


def residual_alpha_hac(y: pd.Series, X: pd.DataFrame, lags: int | None = None, periods: int = 252) -> dict:
    """OLS of a candidate's daily returns on DECLARED baselines (the live sleeves) with Newey-West (Bartlett)
    standard errors: is there return left after the book explains what it can? Borrowed from tradermonty
    residual-edge-analyzer (§3ff). Returns annualised alpha, its HAC t, betas and R^2."""
    df = pd.concat([y.rename("_y"), X], axis=1).dropna()
    Y = df["_y"].to_numpy(float)
    A = np.column_stack([np.ones(len(df)), df.drop(columns="_y").to_numpy(float)])
    beta, *_ = np.linalg.lstsq(A, Y, rcond=None)
    e = Y - A @ beta
    T = len(Y)
    L = int(lags if lags is not None else np.floor(4 * (T / 100) ** (2 / 9)))
    Xe = A * e[:, None]
    S = Xe.T @ Xe
    for l in range(1, L + 1):
        w = 1 - l / (L + 1)
        G = Xe[l:].T @ Xe[:-l]
        S += w * (G + G.T)
    inv = np.linalg.inv(A.T @ A)
    se = np.sqrt(np.diag(inv @ S @ inv))
    r2 = 1 - e.var() / Y.var() if Y.var() > 0 else float("nan")
    return dict(alpha_ann=float(beta[0] * periods), t_alpha=float(beta[0] / se[0]), lags=L,
                betas={c: round(float(v), 4) for c, v in zip(df.drop(columns="_y").columns, beta[1:])}, r2=float(r2), n=T)


def verdict_card(name: str, gross: pd.Series, cost: pd.Series, *, family: dict | None = None,
                 baseline_ev: float | None = None, ev: float | None = None, holdout: pd.Series | None = None,
                 control_pctile: float | None = None, periods: int = 252,
                 n_events: int | None = None) -> tuple[bool, str]:
    """The standard pass bar (PREREG.md template). gross/cost are daily series over DISCOVERY.
    Pass = net SR > 0 in both halves AND at 2x cost > 0 AND family p < 0.05 AND EV > baseline (when given)
    AND holdout net SR > 0 (when given) AND random-control pctile >= 95 (when given)."""
    g, k = gross.fillna(0.0), cost.reindex(gross.index).fillna(0.0)
    net, net2 = g - k, g - 2 * k
    h = len(net) // 2
    rows = [("net Sharpe", sharpe(net, periods), None),
            ("half 1", sharpe(net.iloc[:h], periods), sharpe(net.iloc[:h], periods) > 0),
            ("half 2", sharpe(net.iloc[h:], periods), sharpe(net.iloc[h:], periods) > 0),
            ("2x cost", sharpe(net2, periods), sharpe(net2, periods) > 0)]
    if family is not None:
        rows.append(("family p", family["p"], family["p"] < 0.05))
    if baseline_ev is not None and ev is not None:
        rows.append((f"EV vs baseline {baseline_ev:+.3f}", ev, ev > baseline_ev))
    if control_pctile is not None:
        rows.append(("random-control pctile", control_pctile, control_pctile >= 95))
    if holdout is not None:
        rows.append(("HOLDOUT net Sharpe (opened once)", sharpe(holdout, periods), sharpe(holdout, periods) > 0))
    # blocking reasons (borrowed from tradermonty backtest-expert, §3ff): too few events, too short, too good
    years = (g.index[-1] - g.index[0]).days / 365.25 if isinstance(g.index, pd.DatetimeIndex) and len(g) else len(g) / periods
    rows.append(("years of discovery (>= 5)", years, years >= 5))
    if n_events is not None:
        rows.append(("events (>= 30)", float(n_events), n_events >= 30))
    s_net = sharpe(net, periods)
    rows.append(("too-good check (net SR <= 3)", s_net, not s_net > 3))
    ok = all(r[2] for r in rows if r[2] is not None)
    lines = [f"VERDICT CARD  {name}  ->  {'PASS' if ok else 'FAIL'}"]
    for lab, v, good in rows:
        mark = "" if good is None else ("  ok" if good else "  FAIL")
        lines.append(f"  {lab:<34} {v:+.3f}{mark}")
    return ok, "\n".join(lines)
