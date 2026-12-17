#!/usr/bin/env python3
"""Round 6 T3a: every tradable Switch CLASSIC symbol NOT already in the 70-asset study, run through the champion
trend recipe (long-only AND long/short) with real Switch costs, scored by what it ADDS to the live 3-leg
portfolio (BOOK + NAS ORB + REV_B, equal risk). Pre-registration: data/v5_runs/round6/PREREG.md (T3a).

  history   Yahoo daily (adjusted), cached in data/round6/yahoo/ (+ data/daily_free/ reused). The VPS D1 pull was
            abandoned: one symbol took 5 minutes on the loaded VPS and wedged the 18822 bridge.
  costs     spread = per-symbol spread_bp from the Oct-2026 full census (data/v5_runs/symbol_census/switch_census.csv;
            partly off-hours snapshots = conservative), charged per unit of |d pos|; carry = today's census swaps
            (mode 6 shares/ETFs % per yr, mode 5 crypto % per yr, mode 1 points -> % of price x 365) on |pos| daily.
  trial     candidate leg added as a 4th equal-risk leg; statistic = matched-vol paired t of (portfolio+cand) vs base.
  null      family max-stat, GROSS bootstrap / NET statistic (controls.family_p) over every trial.
  pass      family p < 0.05, candidate net 2024+ > 0, paired t >= 1.65.

    python scripts/round6_census_lab.py fetch     # Yahoo download (0.4 s per ticker)
    python scripts/round6_census_lab.py screen
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT))
from src.evaluation.controls import family_p, paired_t  # noqa: E402

YDIR = ROOT / "data" / "round6" / "yahoo"
CACHE = ROOT / "data" / "daily_free"
OUT = ROOT / "data" / "v5_runs" / "round6"
UA = {"User-Agent": "Mozilla/5.0 (research-script/1.0)"}
START, END = "2016-01-01", "2026-06-12"
STUDIED = {"AUDJPY", "AUDNZD", "AUDUSD", "CADJPY", "EURAUD", "EURCHF", "EURGBP", "EURJPY", "EURUSD", "GBPAUD",
           "GBPCHF", "GBPJPY", "GBPUSD", "NZDJPY", "NZDUSD", "USDCAD", "USDCHF", "USDJPY", "BTCUSD", "ETHUSD",
           "LTCUSD", "SOLUSD", "BTCEUR", "ETHEUR", "XAUUSD", "XAUEUR", "XAGUSD", "XPDUSD", "XPTUSD", "BRENT", "WTI",
           "DE40", "STOXX50", "UK100", "US30", "US500", "USTEC", "JPN225", "VIX"}      # VIX: CFD is on futures, spot index untradable
EU_SFX = {"UK": ".L", "IT": ".MI", "DE": ".DE", "SE": ".ST", "CH": ".SW", "ES": ".MC", "FR": ".PA", "FI": ".HE",
          "NL": ".AS"}
INDEX = {"AUS200": "^AXJO", "ESP35": "^IBEX", "F40": "^FCHI", "NL25": "^AEX", "US2000": "^RUT", "HKG33": "^HSI",
         "DXY": "DX-Y.NYB"}
CRYPTO = {"ALG": "ALGO", "ATO": "ATOM", "AVE": "AAVE", "CKE": "CAKE", "DOG": "DOGE", "MNA": "MANA", "RIP": "XRP",
          "SHB": "SHIB", "SND": "SAND", "THT": "THETA", "WAV": "WAVES", "DSH": "DASH", "LNK": "LINK", "BCC": "BCH",
          "TRP": "TRUMP", "POL": "POL", "UNI": "UNI7083", "EGLD": "EGLD"}


def universe() -> pd.DataFrame:
    C = pd.read_csv(ROOT / "data/round6/census_raw.csv")
    C = C[(C.trade_mode == 4) & ~C.path.str.startswith(("Classic Futures", "Classic Metals", "Classic Energies"))].copy()
    rows = []
    for r in C.itertuples():
        s = r.symbol[:-1] if r.symbol.endswith("s") else r.symbol
        grp = r.path.split("\\")[0]
        y = None
        if grp in ("Classic Shares", "Classic ETFs") and "." in s:
            base, mkt = s.rsplit(".", 1)
            y = base.replace(".", "-") if mkt == "US" else (base + EU_SFX[mkt] if mkt in EU_SFX else None)
        elif grp == "Classic Indices":
            y = INDEX.get(s)
        elif grp == "Classic Cryptos" and s.endswith("USD"):
            y = CRYPTO.get(s[:-3], s[:-3]) + "-USD"
        elif grp == "Classic FX":
            y = s + "=X"
        if y is None or s in STUDIED:
            continue
        rows.append(dict(symbol=r.symbol, name=s, grp=grp, yahoo=y, swap_mode=r.swap_mode, swap_long=r.swap_long,
                         swap_short=r.swap_short, point=r.point))
    U = pd.DataFrame(rows)
    old = pd.read_csv(ROOT / "data/v5_runs/symbol_census/switch_census.csv")[["name", "spread_bp"]]
    U = U.merge(old.rename(columns={"name": "symbol"}), on="symbol", how="left")
    return U


def _get(url: str) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45).read()


def fetch_one(y: str) -> Path | None:
    for f in (YDIR / f"{y}.parquet", CACHE / f"{y}.parquet"):
        if f.exists():
            return f
    f = YDIR / f"{y}.parquet"
    try:
        doc = json.loads(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(y)}?period1=946684800"
                              f"&period2={int(time.time()) + 86400}&interval=1d&includeAdjustedClose=true"))
        r = doc["chart"]["result"][0]
        if r["meta"].get("dataGranularity") != "1d":
            raise ValueError(f"granularity {r['meta'].get('dataGranularity')}")
        q = r["indicators"]["quote"][0]
        adj = (r["indicators"].get("adjclose") or [{"adjclose": q["close"]}])[0]["adjclose"]
        d = pd.DataFrame(dict(close=q["close"], adjclose=adj), index=pd.to_datetime(r["timestamp"], unit="s").normalize())
        d = d.dropna()
        d["close"] = d.adjclose
        d = d[~d.index.duplicated(keep="last")][["close"]]
        gap = d.index.to_series().diff().dt.days.median()
        if len(d) < 20 or gap > 3:                                     # quarterly-bar trap (memory: yahoo-range-max)
            raise ValueError(f"not daily: {len(d)} bars, median gap {gap}")
        YDIR.mkdir(parents=True, exist_ok=True)
        d.to_parquet(f)
        return f
    except Exception as exc:  # noqa: BLE001
        print(f"  {y}: {type(exc).__name__} {str(exc)[:80]}", flush=True)
        return None
    finally:
        time.sleep(0.4)


def cmd_fetch():
    U = universe()
    print(f"universe {len(U)} symbols:", U.grp.value_counts().to_dict(), flush=True)
    from concurrent.futures import ThreadPoolExecutor
    ok = 0
    with ThreadPoolExecutor(6) as ex:
        for i, res in enumerate(ex.map(fetch_one, U.yahoo)):
            ok += res is not None
            if i % 100 == 0:
                print(f"  {i}/{len(U)} ok {ok}", flush=True)
    print(f"done {ok}/{len(U)}")


# ------------------------------------------------------------------ recipe (same as v5_basket_challenge, both sides)
def _recipes(close: pd.Series) -> dict:
    import v5_basket_challenge as B
    ew = B.ewmac_fc(close, ((16, 64), (32, 128), (64, 256)))
    bk = B.breakout_fc(close, (10, 20, 40))
    lo = B.champ_recipe_lo(close)
    ls = (0.5 * (ew / ew.abs().expanding(min_periods=120).mean().shift(1))
          + 0.5 * (bk / bk.abs().expanding(min_periods=120).mean().shift(1))).clip(-2, 2)
    return {"LO": lo, "LS": ls}


def leg(close: pd.Series, fc: pd.Series, spread_frac, carry_l: float, carry_s: float):
    """spread_frac: round-trip spread as a fraction of price (scalar or per-day Series)."""
    import v5_basket_challenge as B
    ret = close.pct_change()
    vol = ret.ewm(halflife=42, min_periods=20).std() * np.sqrt(252)
    spread_px = close * spread_frac
    pos = B._buffered_pos(fc, vol, spread_px, close, 252).shift(1).fillna(0.0)
    gross = (pos * ret).fillna(0.0)
    cost = pos.diff().abs().fillna(0.0) * spread_frac
    carry = (pos.clip(lower=0) * carry_l + (-pos).clip(lower=0) * carry_s) / 100 / 252
    return gross, cost + carry


def carry_pct(r, price: float) -> tuple[float, float]:
    if r.swap_mode in (5, 6):
        return -r.swap_long, -r.swap_short                                   # already % per year (negative = we pay)
    if r.swap_mode == 1 and price > 0:
        k = r.point / price * 365 * 100
        return -r.swap_long * k, -r.swap_short * k
    return 0.0, 0.0


def cmd_screen():
    import round6_lab as R6
    other = R6.legs()
    R6.NB._carry_on["v"] = True
    base_book = R6.book_series()
    D0 = pd.DataFrame({"BOOK": base_book}).join(other, how="left")
    D0 = D0[(D0.index >= START) & (D0.index <= END)].fillna(0.0)
    D0n = D0 / D0.std()
    base = D0n.mean(axis=1)
    U = universe()
    G, K, meta = {}, {}, []
    for r in U.itertuples():
        f = next((p for p in (YDIR / f"{r.yahoo}.parquet", CACHE / f"{r.yahoo}.parquet") if p.exists()), None)
        if f is None:
            continue
        c = pd.read_parquet(f)["close"].astype(float)
        c = c[~c.index.duplicated(keep="last")].sort_index()
        c = c[c > 0]
        if len(c) < 260 * 4 or c.index[-1] < pd.Timestamp("2025-06-01"):
            continue                                                         # >= 3y tradable after a 1y warm-up
        if r.name.endswith(".US"):                                         # US share/ETF CFD: flat ~$0.31 in hours (§3dh)
            frac = (0.31 / c).clip(upper=0.02); sp = float(frac.iloc[-1] * 1e4)
        else:
            sp = r.spread_bp if np.isfinite(r.spread_bp) and r.spread_bp > 0 else np.nan
            if not np.isfinite(sp):
                continue
            frac = sp / 1e4
        cl, cs = carry_pct(r, float(c.iloc[-1]))
        for side, fc in _recipes(c).items():
            g, k = leg(c, fc, frac, cl, cs)
            g = g.reindex(base.index).fillna(0.0); k = k.reindex(base.index).fillna(0.0)
            if g.std() == 0 or (g != 0).sum() < 750:
                continue
            n = g - k
            s = n.std()
            pg = pd.concat([D0n, (g / s).rename("C")], axis=1).mean(axis=1)    # same scale for gross and net
            pn = pd.concat([D0n, (n / s).rename("C")], axis=1).mean(axis=1)
            sc = base.std() / pn.std()
            dg, dn = pg * sc - base, pn * sc - base                           # matched-vol difference series
            key = f"{r.name}:{side}"
            G[key], K[key] = dg, dg - dn
            n24 = n[n.index >= "2024-01-01"]
            meta.append(dict(key=key, grp=r.grp, yahoo=r.yahoo, spread_bp=sp, carry_l=cl, carry_s=cs,
                             sr_net=float(n.mean() / n.std() * np.sqrt(252)),
                             sr_gross=float(g.mean() / g.std() * np.sqrt(252)),
                             net24=float(n24.sum()), corr_base=float(n.corr(base)),
                             t_add=float(paired_t(pn, base)[0]), sr_port=float(pn.mean() / pn.std() * np.sqrt(252))))
    M = pd.DataFrame(meta).sort_values("t_add", ascending=False)
    fam = family_p(pd.DataFrame(G), pd.DataFrame(K))
    M["pass"] = (fam["p"] < 0.05) & (M.t_add >= 1.65) & (M.net24 > 0)
    OUT.mkdir(parents=True, exist_ok=True)
    M.to_csv(OUT / "T3a_cells.csv", index=False)
    L = [f"T3a CENSUS SCREEN: {len(M)} trials ({M.key.str.split(':').str[0].nunique()} symbols) vs base portfolio "
         f"Sharpe {base.mean() / base.std() * np.sqrt(252):+.3f}",
         f"family max-stat (gross bootstrap, net stat): best {fam['best']} t_net {fam['t_net']:+.2f} p {fam['p']:.3f} "
         f"(null95 {fam['null95']:.2f}; gross max t {fam['t_gross_max']:+.2f} p {fam['p_gross']:.3f})",
         f"median trial t_add {M.t_add.median():+.2f}; trials t_add>=1.65: {(M.t_add >= 1.65).sum()}; PASS: {int(M['pass'].sum())}",
         "by group (median t_add / best):"]
    for g_, x in M.groupby("grp"):
        L.append(f"  {g_:<16} n {len(x):>5}  median {x.t_add.median():+.2f}  best {x.iloc[0].key} {x.t_add.max():+.2f}")
    L.append("top 25:")
    L.append(M.head(25).to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
    (OUT / "report_T3a.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"fetch": cmd_fetch, "screen": cmd_screen}[sys.argv[1]]()
