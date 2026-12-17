#!/usr/bin/env python3
"""Round 6 (data/v5_runs/round6/PREREG.md): lift the 40082928 portfolio (XAU+BTC book + NAS ORB + REV_B).

Reuses the §3fx harness (scripts/ndx_book_carry.py) so the baseline reproduces exactly, then applies one
pre-registered variant at a time and scores it on the adoption bar.

    python scripts/round6_lab.py T1a        # gold rollover dodge
    python scripts/round6_lab.py T2a T2b    # ...
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import scripts.ndx_book_carry as NB  # noqa: E402  (patches B._load_asset with carry on import)
import scripts.rev15_panel as panel  # noqa: E402
import scripts.rev16_lab as R16  # noqa: E402
from src.evaluation.controls import paired_t  # noqa: E402

B = NB.B
OUT = ROOT / "data" / "v5_runs" / "round6"
L: list[str] = []
END = "2026-06-12"
sr = lambda s: float(s.mean() / s.std() * np.sqrt(252))  # noqa: E731


def out(s=""):
    print(s, flush=True); L.append(s)


_hooks: dict = {}                       # sym -> function(live_pos, net) -> net  (variant hook)
_base_loader = B._load_asset            # = NB.load_with_carry


_EUR_H4 = {}


def eur_h4() -> pd.DataFrame:
    """OANDA XAUEUR M5 -> H4 bars on SERVER time (NY+7), with the classic median spread (0.55 EUR) as spread_px."""
    if "df" not in _EUR_H4:
        d = pd.read_parquet(ROOT / "data/oanda_hf/5/XAUEUR.parquet", columns=["time", "open", "high", "low", "close"])
        d = d[(d.high > 0) & (d.low > 0)]
        srv = (pd.to_datetime(d.time, unit="s", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
               + pd.Timedelta(hours=7))
        d.index = srv.values
        h = d[["open", "high", "low", "close"]].resample("4h").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        h["spread"] = 5.5; h["spread_px"] = 0.55
        h.index.name = "time"
        _EUR_H4["df"] = h
    return _EUR_H4["df"].copy()


def hooked_loader(sym):
    if sym == "XAUEURCHAMP":                                        # T2a: champion recipe on gold priced in EUR
        h4, rate = B.load_h4, NB.CARRY["XAUCHAMP"]
        B.load_h4 = eur_h4; NB.CARRY["XAUCHAMP"] = 4.13
        try:
            return _base_loader("XAUCHAMP")
        finally:
            B.load_h4 = h4; NB.CARRY["XAUCHAMP"] = rate
    lp, net = _base_loader(sym)
    if sym in _hooks:
        net = _hooks[sym](lp, net)
    return lp, net


B._load_asset = hooked_loader


def book_series(classes=None) -> pd.Series:
    return NB.book(classes or {"xau": ["XAUCHAMP"], "crypto": ["BTC"]})


def legs() -> pd.DataFrame:
    live = pd.read_csv(ROOT / "data/v5_runs/dts/combine/sleeves_daily.csv", index_col=0, parse_dates=True)
    r3 = pd.read_csv(ROOT / "data/v5_runs/reversal15/round3_daily.csv", index_col=0, parse_dates=True)
    return live[["NAS"]].join(r3[["REV_B"]], how="outer")


def portfolio(book: pd.Series, other: pd.DataFrame) -> pd.Series:
    D = pd.DataFrame({"BOOK": book}).join(other, how="left")
    D = D[(D.index >= "2016-01-01") & (D.index <= END)].fillna(0.0)
    return (D / D.std()).mean(axis=1)


def score(name: str, var: pd.Series, base: pd.Series, run_acct=True):
    pt = paired_t(var, base)[0]
    a, b = sr(var[var.index >= "2024-01-01"]), sr(base[base.index >= "2024-01-01"])
    out(f"  {name:<44} Sharpe {sr(var):+.3f} (base {sr(base):+.3f}) | 2024+ {a:+.3f} (base {b:+.3f}) | paired t {pt:+.2f}")
    if run_acct:
        panel.L = L
        panel.acct(var, name)
    return pt, a >= b


# ------------------------------------------------------------------ T1a gold rollover dodge
def T1a(base_port, other):
    out("=" * 110 + "\nT1a GOLD ROLLOVER DODGE: flat 16:55 NY -> re-enter after the 18:00 reopen on chosen nights")
    D = R16.load_oanda("XAUUSD")
    days = D["days"]
    c1655 = pd.Series(D["close"][:, 203], index=days).astype(float)
    res = {}
    cfg = {"Wed only": {2}, "every night": {0, 1, 2, 3}, "Wed+Fri": {2, 4}}
    spread_bp = (0.76 + 0.78) / 2                                  # classic per-slot medians 16:55 / 18:0x
    for entry_lab, col in (("18:05 open", 217), ("18:10 open", 218)):
        reo = pd.Series(D["open"][:, col], index=days).astype(float)
        if entry_lab == "18:05 open":
            gap_all = (reo / c1655 - 1)
        # Friday: re-entry is Sunday 18:05 (2 calendar days later)
        reo_sun = reo.shift(-2)
        for vname, dows in cfg.items():
            def hook(lp, net, dows=dows, reo=reo, reo_sun=reo_sun):
                # position HELD at 16:55 NY = target set at the close of the 16:00-server H4 bar
                idx = lp.index
                held = lp.shift(1)
                at = held[(idx.hour == 20)]                         # H4 bar starting 20:00 server = 13:00-17:00 NY
                at.index = at.index.normalize()
                at = at[~at.index.duplicated()]
                px = c1655.reindex(at.index)
                adj = pd.Series(0.0, index=at.index)
                for dw in dows:
                    m = at.index.dayofweek == dw
                    nights = 3 if dw == 2 else 1
                    end = reo_sun if dw == 4 else reo
                    gap = (end.reindex(at.index) / px - 1).fillna(0.0)
                    slip = 2 * B.SLIP_USD / px
                    saved = nights * NB.CARRY["XAUCHAMP"] / 100 / 365
                    adj[m] = (at[m] * (saved - spread_bp / 1e4 - slip - gap))[m]
                return net.add(adj.reindex(net.index).fillna(0.0), fill_value=0.0)
            NB._carry_on["v"] = True
            _hooks["XAUCHAMP"] = hook
            p = portfolio(book_series(), other)
            _hooks.clear()
            res[(entry_lab, vname)] = p
            pt, ok24 = score(f"{vname} (re-enter {entry_lab})", p, base_port, run_acct=(entry_lab == "18:05 open"))
    g = gap_all.dropna(); g = g[g.index.dayofweek < 5] * 1e4
    out(f"  reopen drift 16:55 close -> 18:05 open: mean {g.mean():+.2f}bp (t {g.mean() / g.std() * np.sqrt(len(g)):+.1f}), "
        f"2024+ {g[g.index >= '2024'].mean():+.2f}bp; Wed {g[g.index.dayofweek == 2].mean():+.2f}bp")
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    other = legs()
    NB._carry_on["v"] = True
    base_book = book_series()
    base_port = portfolio(base_book, other)
    NB._carry_on["v"] = False
    nocarry = book_series()
    NB._carry_on["v"] = True
    live = pd.read_csv(ROOT / "data/v5_runs/dts/combine/sleeves_daily.csv", index_col=0, parse_dates=True)
    j = pd.concat([nocarry, live.BOOK], axis=1).dropna()
    out(f"BASELINE: A+NAS+REV_B with carry Sharpe {sr(base_port):+.3f} (§3fx 2.21), 2024+ {sr(base_port[base_port.index >= '2024']):+.3f} "
        f"(1.45); nocarry book vs live BOOK corr {j.corr().iloc[0, 1]:.4f}")
    panel.L = L
    panel.acct(base_port, "BASELINE A+NAS+REV_B (carry)")
    which = sys.argv[1:] or ["T1a"]
    for w in which:
        globals()[w](base_port, other)
    (OUT / f"report_{'_'.join(which)}.txt").write_text("\n".join(L) + "\n")



# ------------------------------------------------------------------ T2b portfolio scaler (symmetric vs downside)
def _scaled(p: pd.Series, downside: bool) -> pd.Series:
    r = p * (0.10 / (p.std() * np.sqrt(252)))                       # the portfolio at a 10% vol book
    if downside:
        rv = np.sqrt(2 * (r.clip(upper=0.0) ** 2).ewm(halflife=20, min_periods=20).mean()) * np.sqrt(252)
    else:
        rv = r.ewm(halflife=20, min_periods=20).std() * np.sqrt(252)
    vol_s = (0.10 / rv).clip(0.0, 3.0)
    eq = (1 + r).cumprod()
    dd_s = (1 + (eq / eq.cummax() - 1) * 3.0).clip(lower=0.5)
    s = (vol_s * dd_s).shift(1).fillna(1.0)                         # causal: yesterday's scaler
    return r * s


def T2b(base_port, other):
    out("=" * 110 + "\nT2b PORTFOLIO SCALER: live-style symmetric vol+DD vs downside semi-deviation vs none")
    sym, dn = _scaled(base_port, False), _scaled(base_port, True)
    score("symmetric vol+DD scaler (live-like)", sym, base_port)
    score("DOWNSIDE semi-dev + DD scaler", dn, base_port)
    pt = paired_t(dn, sym)[0]
    out(f"  downside vs symmetric: paired t {pt:+.2f}; Sharpe {sr(dn):+.3f} vs {sr(sym):+.3f}")


# ------------------------------------------------------------------ T2a multi-numeraire gold
def T2a(base_port, other):
    out("=" * 110 + "\nT2a MULTI-NUMERAIRE GOLD: xau class = XAUUSD + XAUEUR champion (equal risk), BTC unchanged")
    eur_only = NB.book({"xau": ["XAUEURCHAMP"]})
    usd_only = NB.book({"xau": ["XAUCHAMP"]})
    j = pd.concat([usd_only, eur_only], axis=1, keys=["USD", "EUR"]).dropna()
    j = j[j.index >= "2016-01-01"]
    out(f"  gold legs alone (carry): XAUUSD Sharpe {sr(j.USD):+.3f}, XAUEUR {sr(j.EUR):+.3f}, corr {j.corr().iloc[0, 1]:+.3f}")
    p = portfolio(NB.book({"xau": ["XAUCHAMP", "XAUEURCHAMP"], "crypto": ["BTC"]}), other)
    score("XAU leg = XAUUSD+XAUEUR", p, base_port)


# ------------------------------------------------------------------ T1d swap-free account scope
def T1d(base_port, other):
    out("=" * 110 + "\nT1d SWAP-FREE ACCOUNT: re-price the book's carry (swap-free usually covers FX+metals only, not crypto)")
    keep = dict(NB.CARRY)
    try:
        for name, xau, btc in [("gold swap-free (metals scope)", 0.0, 15.0),
                               ("gold at 2%/yr admin fee", 2.0, 15.0),
                               ("gold at 4%/yr admin fee", 4.0, 15.0),
                               ("gold AND BTC swap-free", 0.0, 0.0)]:
            NB.CARRY["XAUCHAMP"], NB.CARRY["BTC"] = xau, btc
            score(name, portfolio(book_series(), other), base_port)
    finally:
        NB.CARRY.clear(); NB.CARRY.update(keep)


# ------------------------------------------------------------------ T3b GLD holdings-flow overlay (one cell)
def T3b(base_port, other):
    out("=" * 110 + "\nT3b GLD HOLDINGS FLOW: XAU leg x1.25 when 20d change in GLD tonnes > 0 else x0.75 (lag 2 days)")
    g = pd.read_csv(ROOT / "data/round6/gld_tonnes.csv", parse_dates=["date"], index_col="date").tonnes
    sig = (g.diff(20) > 0).astype(float).shift(2)                    # published ~06:00 NYT next day: 2-day lag
    def hook(lp, net):
        m = (0.75 + 0.5 * sig.reindex(net.index, method="ffill").fillna(0.5)).fillna(1.0)
        flips = m.diff().abs().fillna(0.0) > 0
        return lp, net * m - flips * 0.5 * 0.57e-4 * lp.abs().reindex(net.index, method="ffill").fillna(0.0)
    _hooks["XAUCHAMP"] = lambda lp, net: hook(lp, net)[1]
    try:
        p = portfolio(book_series(), other)
    finally:
        _hooks.pop("XAUCHAMP", None)
    out(f"  signal on {sig.mean():.0%} of days")
    score("XAU leg x GLD flow", p, base_port)
    for lo, hi in [("2016", "2020-12-31"), ("2021", "2026-12-31")]:
        a, b = p[lo:hi], base_port[lo:hi]
        out(f"  {lo}-{hi[:4]}: Sharpe {sr(a):+.3f} vs base {sr(b):+.3f}, paired t {paired_t(a, b)[0]:+.2f}")


# ------------------------------------------------------------------ T4 FundingPips 2-Step Standard, swap-free add-on
FP_XAU_SWAP, FP_BTC_SWAP = 6.76, 40.1        # live 2026-12-17, FundingPips-Trial bridge 18816 (XAUUSD -67.986 pts, BTCUSD -40.1 %/yr)


def _fp_hooks(gold_comm_rt: float, btc_comm_side: float, fixed_px: float | None = None) -> dict:
    """Commission per unit of traded notional: gold $X per lot round trip (100 oz), crypto a % per side.
    fixed_px: price the gold commission at TODAY's gold price (forward view) instead of the historical price."""
    px = B.load_h4()["close"]
    if fixed_px:
        px = px * 0 + fixed_px

    def xau(lp, net):
        fee = lp.diff().abs().fillna(0.0) * (gold_comm_rt / 2) / (100.0 * px.reindex(lp.index).ffill())
        return net - fee.resample("D").sum().reindex(net.index).fillna(0.0)

    def btc(lp, net):
        fee = lp.diff().abs().fillna(0.0) * btc_comm_side
        return net - fee.resample("D").sum().reindex(net.index).fillna(0.0)
    return {"XAUCHAMP": xau, "BTC": btc}


def _fp_legs(other: pd.DataFrame, gold_comm_rt: float, fixed_px: float | None = None) -> pd.DataFrame:
    """REV_B pays the FundingPips gold commission on every trade (it was priced at Switch raw 0.55bp, spread ~equal)."""
    px = B.load_h4()["close"].resample("D").last().ffill()
    if fixed_px:
        px = px * 0 + fixed_px
    o = other.copy()
    rb = o["REV_B"].fillna(0.0)
    fee = gold_comm_rt / (100.0 * px.reindex(rb.index).ffill().bfill())
    o["REV_B"] = rb - fee.where(rb != 0, 0.0)
    return o


def T4(base_port, other):
    out("=" * 110 + "\nT4 FUNDINGPIPS 2-STEP STANDARD: live FP swaps + commissions (swap-free covers FX+metals ONLY)")
    keep_c, keep_h = dict(NB.CARRY), dict(_hooks)
    cells = [("FP no add-on ($5/lot, gold+BTC swap)", FP_XAU_SWAP, FP_BTC_SWAP, 5.0, True),
             ("FP + SWAP-FREE ($10/lot, BTC still -40%)", 0.0, FP_BTC_SWAP, 10.0, True),
             ("FP + SWAP-FREE, book WITHOUT BTC", 0.0, FP_BTC_SWAP, 10.0, False),
             ("what-if: FP swap-free AND BTC swap-free", 0.0, 0.0, 10.0, True)]
    try:
        for name, xs, bs, comm, with_btc in cells:
            NB.CARRY["XAUCHAMP"], NB.CARRY["BTC"] = xs, bs
            _hooks.clear(); _hooks.update(_fp_hooks(comm, 4e-4))
            classes = {"xau": ["XAUCHAMP"], "crypto": ["BTC"]} if with_btc else {"xau": ["XAUCHAMP"]}
            bk = book_series(classes)
            o = _fp_legs(other, comm)
            out(f"  {name}: book alone Sharpe {sr(bk[(bk.index >= '2016') & (bk.index <= END)]):+.3f}, REV_B alone {sr(o.REV_B['2016':END]):+.3f}")
            score(name, portfolio(bk, o), base_port)
    finally:
        NB.CARRY.clear(); NB.CARRY.update(keep_c)
        _hooks.clear(); _hooks.update(keep_h)
    out(f"  (Switch REV_B alone {sr(other.REV_B['2016':END]):+.3f}; base book alone {sr(book_series()['2016':END]):+.3f})")


def T4b(base_port, other):
    """The add-on combinations a FundingPips 2-Step Standard buyer actually chooses between.
    Swing (needed to hold through weekends on the Master account) ALSO moves forex/metals commission to $10/lot."""
    out("=" * 110 + "\nT4b FUNDINGPIPS ADD-ON CHOICES (historical-price commission | today's-price commission $3,672)")
    keep_c, keep_h = dict(NB.CARRY), dict(_hooks)
    cells = [("Swing only ($10/lot, gold+BTC swap)", FP_XAU_SWAP, 10.0, ["BOOK", "NAS", "REV_B"]),
             ("Swing + SWAP-FREE (all 3 legs)", 0.0, 10.0, ["BOOK", "NAS", "REV_B"]),
             ("Swing + SWAP-FREE, BOOK + NAS only", 0.0, 10.0, ["BOOK", "NAS"]),
             ("no add-on ($5/lot), BOOK + NAS only", FP_XAU_SWAP, 5.0, ["BOOK", "NAS"])]
    try:
        for fixed in (None, 3672.0):
            tag = "today-px" if fixed else "hist-px"
            for name, xs, comm, legs_ in cells:
                NB.CARRY["XAUCHAMP"], NB.CARRY["BTC"] = xs, FP_BTC_SWAP
                _hooks.clear(); _hooks.update(_fp_hooks(comm, 4e-4, fixed))
                bk = book_series({"xau": ["XAUCHAMP"], "crypto": ["BTC"]})
                o = _fp_legs(other, comm, fixed)
                o = o[[c for c in o.columns if c in legs_]]
                if "REV_B" in legs_:
                    out(f"  [{tag}] REV_B alone Sharpe {sr(o.REV_B['2016':END]):+.3f}, 2024+ {sr(o.REV_B['2024':END]):+.3f}")
                score(f"[{tag}] {name}", portfolio(bk, o), base_port)
    finally:
        NB.CARRY.clear(); NB.CARRY.update(keep_c)
        _hooks.clear(); _hooks.update(keep_h)


if __name__ == "__main__":
    main()
