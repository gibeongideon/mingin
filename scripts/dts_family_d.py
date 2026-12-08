#!/usr/bin/env python3
"""Family D1 of the day-trader-skill study (data/v5_runs/dts/PREREG.md): the PACK'S Pelosi feed as a signal.

EVENTS   House PTR purchase rows (type P), parsed by the pack's own trader-pelosi/ptr.py
         (scripts/fetch_house_ptr.py), stock tickers only, no options, one event per (ticker, filing date).
TRADE    long at the OPEN of the first trading day AFTER the filing date, hold h = 5 / 20 / 60 trading days,
         exit at the close of day h. The 3 pre-registered cells.
PORTFOLIO calendar-time: every day, the equal-weight mean of the open events' daily returns (day 1 open->close,
         then close->close); 0 on days with none open. EXCESS = portfolio - SPY on days with events open.
CONTROLS (1) SPY over the same days; (2) a random-ticker PLACEBO: the same filing dates and count, each event
         re-assigned to a random ticker that has prices over the same window (1,000 sets). The placebo is
         drawn from the same survivor-biased universe, so it cancels the survivorship bias that SPY does not.
STATS    family max-stat (stationary bootstrap of GROSS excess, mean block 5, 1,000 draws), net t with costs
         applied deterministically; both halves of DISCOVERY (< 2024-01-01); HOLDOUT 2024+ opened once.
COSTS    real shares 2bp round trip; Switch stock CFD 20bp round trip + 7%/yr long financing per day held.

    .venv/bin/python scripts/dts_family_d.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_intraday_m1 import reality_check  # noqa: E402

DATA = ROOT / "data" / "daily_free"
PTR = ROOT / "data" / "house_ptr" / "trades.parquet"
OUT = ROOT / "data" / "v5_runs" / "dts" / "family_d"
HOLD = pd.Timestamp("2024-01-01")
HS = (5, 20, 60)
COST = {"real-share": (0.0002, 0.0), "Switch CFD": (0.0020, 0.07 / 252)}
TODAY = pd.Timestamp.today().normalize()


def prices() -> tuple[pd.DataFrame, pd.DataFrame]:
    o, c = {}, {}
    for f in DATA.glob("*.parquet"):
        d = pd.read_parquet(f)
        d = d[d.index < TODAY]                      # today's bar is still forming
        o[f.stem], c[f.stem] = d.open, d.close
    O, C = pd.DataFrame(o).sort_index(), pd.DataFrame(c).sort_index()
    O.index = C.index = pd.DatetimeIndex(C.index).normalize()
    return O, C


def events(cols: set[str]) -> tuple[pd.DataFrame, dict]:
    t = pd.read_parquet(PTR)
    n0 = len(t)
    t = t[(t["type"] == "P") & (t["option_kind"].isin(["None", "nan", ""]) | t["option_kind"].isna())]
    t = t[t["ticker"].astype(str).str.fullmatch(r"[A-Z][A-Z.]{0,5}")]
    t["ticker"] = t["ticker"].str.replace(".", "-", regex=False).map(lambda s: s if s in cols else s.replace("-", "."))
    n1 = len(t)
    t["filed"] = pd.to_datetime(t["filed"], errors="coerce")
    t = t.dropna(subset=["filed"]).drop_duplicates(["ticker", "filed"])
    n2 = len(t)
    have = t[t["ticker"].isin(cols)]
    return have[["ticker", "filed", "member", "amount_low"]].reset_index(drop=True), dict(
        rows=n0, purchases_stock=n1, unique_ticker_day=n2, priced=len(have),
        missing=sorted(set(t["ticker"]) - cols))


def event_paths(ev: pd.DataFrame, O: pd.DataFrame, C: pd.DataFrame, h: int):
    """Per event: (entry index, array of h daily returns) or None if the window is incomplete."""
    days = C.index
    out = []
    for tk, filed in zip(ev.ticker, ev.filed):
        e = days.searchsorted(filed, side="right")          # first trading day AFTER the filing date
        if e + h > len(days):
            out.append(None); continue
        o0 = O[tk].iat[e]
        cc = C[tk].iloc[e:e + h].to_numpy()
        if not np.isfinite(o0) or o0 <= 0 or not np.all(np.isfinite(cc)):
            out.append(None); continue
        r = np.empty(h)
        r[0] = cc[0] / o0 - 1
        r[1:] = cc[1:] / cc[:-1] - 1
        out.append((e, r))
    return out


def portfolio(paths, n_days: int, cost=(0.0, 0.0)) -> tuple[np.ndarray, np.ndarray]:
    s, k = np.zeros(n_days), np.zeros(n_days)
    for p in paths:
        if p is None:
            continue
        e, r = p
        r = r - cost[1]
        r = r.copy(); r[0] -= cost[0]
        s[e:e + len(r)] += r
        k[e:e + len(r)] += 1
    port = np.divide(s, k, out=np.zeros(n_days), where=k > 0)
    return port, k > 0


def sharpe(x) -> float:
    x = np.asarray(x, float)
    return float(x.mean() / x.std() * np.sqrt(252)) if x.std() > 0 else float("nan")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    O, C = prices()
    spy = C["SPY"]
    spy_r = np.r_[0.0, spy.pct_change().to_numpy()[1:]]
    ev, cov = events(set(C.columns))
    days = C.index
    L = ["FAMILY D1: House PTR purchases (pack's ptr.py parser), long next open after FILING, hold 5/20/60d",
         f"  PTR rows {cov['rows']}, stock purchases {cov['purchases_stock']}, unique ticker-days {cov['unique_ticker_day']}, "
         f"priced in our universe {cov['priced']} ({len(cov['missing'])} tickers unpriced)",
         f"  filing years {ev.filed.dt.year.min()}..{ev.filed.dt.year.max()}; discovery < {HOLD.date()}, holdout after",
         "  universe = current S&P 500 + names fetched for the PTR list (Yahoo; delisted names are missing: SURVIVORSHIP)."]
    disc = days < HOLD
    rng = np.random.default_rng(19)
    G, NET = {}, {}
    cols = [c for c in C.columns if c not in ("SPY", "QQQ") and not c.startswith("XL")]
    for h in HS:
        P = event_paths(ev, O, C, h)
        ok = [p for p in P if p is not None]
        port, on = portfolio(P, len(days))
        exc = np.where(on, port - spy_r, 0.0)
        G[h] = exc
        # event-level excess vs SPY over the identical window
        ev_d = pd.DatetimeIndex([days[p[0]] for p in ok])
        spy_win = np.array([spy.iat[p[0] + h - 1] / O["SPY"].iat[p[0]] - 1 for p in ok])
        ev_ex = np.array([np.prod(1 + p[1]) - 1 for p in ok]) - spy_win
        dsel = ev_d < HOLD
        # placebo: same entry days and count, random priced ticker
        pl = []
        Ce, Oe = C[cols].to_numpy(), O[cols].to_numpy()
        ent = np.array([p[0] for p in ok])
        ent_d = ent[dsel]
        for _ in range(1000):
            j = rng.integers(len(cols), size=len(ent_d))
            o0 = Oe[ent_d, j]; c1 = Ce[ent_d + h - 1, j]
            good = np.isfinite(o0) & np.isfinite(c1) & (o0 > 0)
            # redraw is approximated by dropping names with no prices on that window
            pl.append(np.nanmean((c1[good] / o0[good] - 1) - spy_win[dsel][good]))
        pl = np.array(pl)
        m_ev = float(np.mean(ev_ex[dsel]))
        se = float(pd.Series(ev_ex[dsel]).groupby(ev_d[dsel].to_period("M")).mean().std()
                   / np.sqrt(ev_d[dsel].to_period("M").nunique()))
        L.append(f"\n hold {h:>2}d: events {len(ok)} (discovery {int(dsel.sum())}, holdout {int((~dsel).sum())})")
        L.append(f"   event excess vs SPY (discovery): mean {100 * m_ev:+.2f}%  (month-clustered t {m_ev / se:+.2f})  "
                 f"placebo mean {100 * pl.mean():+.2f}%  -> placebo pctile {100 * (pl < m_ev).mean():.0f}")
        for cname, cst in COST.items():
            pn, _ = portfolio(P, len(days), cst)
            NET[(h, cname)] = np.where(on, pn - spy_r, 0.0)
        f0 = int(np.flatnonzero(on)[0])                     # halves from the first event, not from 2000
        x = exc[f0:][disc[f0:]]
        half = len(x) // 2
        L.append(f"   calendar portfolio (discovery): days invested {100 * on[disc].mean():.0f}%  "
                 f"SR raw {sharpe(port[f0:][disc[f0:]]):+.2f}  SPY {sharpe(spy_r[f0:][disc[f0:]]):+.2f}  "
                 f"excess SR gross {sharpe(x):+.2f} real {sharpe(NET[(h, 'real-share')][f0:][disc[f0:]]):+.2f} "
                 f"CFD {sharpe(NET[(h, 'Switch CFD')][f0:][disc[f0:]]):+.2f}  H1 {sharpe(x[:half]):+.2f} H2 {sharpe(x[half:]):+.2f}")
        hx = exc[~disc]
        L.append(f"   HOLDOUT 2024+: event excess mean {100 * np.mean(ev_ex[~dsel]):+.2f}% (n {int((~dsel).sum())})  "
                 f"excess SR gross {sharpe(hx):+.2f} real {sharpe(NET[(h, 'real-share')][~disc]):+.2f}")
    # family max-stat on discovery, gross bootstrap, net statistic
    A = np.column_stack([G[h][disc] for h in HS])
    first = np.flatnonzero(A.any(axis=1))[0]
    A = A[first:]
    t_obs, mx = reality_check(A, n=1000, blk=5, seed=19)
    Kn = np.column_stack([(G[h] - NET[(h, "real-share")])[disc][first:] for h in HS])
    t_net = np.sqrt(len(A)) * (A - Kn).mean(axis=0) / A.std(axis=0)
    L.append("\n FAMILY (3 cells, discovery, gross bootstrap max-stat, net-real statistic):")
    for h, tg, tn in zip(HS, t_obs, t_net):
        L.append(f"   hold {h:>2}d  t gross {tg:+.2f}  t net-real {tn:+.2f}  family p {(mx >= tn).mean():.3f}")
    L.append(f"   null 95% {np.percentile(mx, 95):.2f}")
    if cov["missing"]:
        L.append(f"\n unpriced tickers ({len(cov['missing'])}): {' '.join(cov['missing'][:80])}{' ...' if len(cov['missing']) > 80 else ''}")
    txt = "\n".join(L)
    print(txt)
    (OUT / "d1_report.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
