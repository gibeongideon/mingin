"""§3fn crypto-specific structure hunt. Prereg: data/v5_runs/crypto/PREREG.md"""
from __future__ import annotations
import argparse, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from skill_vs_beta import sleeve_lift  # noqa: E402
from src.evaluation.controls import family_p, sharpe  # noqa: E402

OUT = ROOT / "data/v5_runs/crypto"
D0, D1, HO = "2018-01-01", "2023-12-31", "2024-01-01"
CB, FIN, TV = dict(BTC=5.3e-4, ETH=10e-4), 0.15 / (365 * 24), 0.10


def load():
    c = {s: pd.read_parquet(ROOT / f"data/binance_1m/{s}USDT_H1.parquet")["c"] for s in ("BTC", "ETH")}
    P = pd.DataFrame(c).asfreq("h").ffill(limit=3).dropna()
    D = P.resample("D").last()
    lev = {s: (TV / (D[s].pct_change().ewm(span=60, min_periods=40).std() * np.sqrt(365)).clip(lower=0.05))
           .shift(1).reindex(P.index, method="ffill") for s in P}
    return P, D, pd.DataFrame(lev)


def run(W: pd.DataFrame, P: pd.DataFrame, lev: pd.DataFrame):
    """W = signed unit exposure per asset decided at bar t (held over t+1)."""
    W = (W.reindex(P.index).fillna(0.0) * lev[W.columns]).fillna(0.0)
    held = W.shift(1).fillna(0.0)
    g = (held * P[W.columns].pct_change().fillna(0.0)).sum(axis=1)
    c = sum(W[s].diff().abs().fillna(0.0) * CB[s] for s in W) + held.abs().sum(axis=1) * FIN
    return g.resample("D").sum(), c.resample("D").sum(), W


def cells(P, D, lev):
    ix, b = P.index, P["BTC"]
    out = {}
    # C1 CME gap fade
    w = pd.Series(0.0, ix)
    for sun in ix[(ix.dayofweek == 6) & (ix.hour == 23)]:
        fri = sun - pd.Timedelta(hours=50)
        if fri not in b.index: continue
        ref, now = b[fri], b[sun]
        gap = now / ref - 1
        if abs(gap) <= 0.01: continue
        d = -np.sign(gap)
        end = sun + pd.Timedelta(hours=22)
        seg = b.loc[sun:end]
        hit = seg[(seg - ref) * d >= 0]
        stop = hit.index[0] if len(hit) else end
        w.loc[sun:stop - pd.Timedelta(hours=1)] = d
    out["C1_CME_GAP_FADE"] = pd.DataFrame({"BTC": w})
    # C2 US session
    out["C2_US_SESSION"] = pd.DataFrame({"BTC": ((ix.hour >= 13) & (ix.hour < 20) & (ix.dayofweek < 5)).astype(float)}, index=ix)
    # daily signals mapped to hours (decided at day close -> held next day)
    def daily(sig: pd.Series) -> pd.Series:
        # D is labelled at day START but holds that day's CLOSE: usable only from the next day 00:00
        return sig.shift(1, freq="D").reindex(ix, method="ffill").fillna(0.0)
    r = D.pct_change(); ratio = D["ETH"] / D["BTC"]
    s3 = np.sign(ratio.rolling(20).mean() - ratio.rolling(100).mean()).fillna(0)
    out["C3_ETHBTC_TREND"] = pd.DataFrame({"ETH": daily(s3), "BTC": -daily(s3)})
    z = r["BTC"] / r["BTC"].ewm(span=60, min_periods=40).std().shift(1)
    s4 = pd.Series(np.where(z < -2, 1.0, np.where(z > 2, -1.0, 0.0)), D.index)
    out["C4_BTC_SHOCK_REV"] = pd.DataFrame({"BTC": daily(s4)})
    ym = D.index.to_period("M"); sd = pd.Series(D.index, D.index)
    tom = ((sd.groupby(ym).cumcount(ascending=False) == 0) | (sd.groupby(ym).cumcount() <= 2)).astype(float)
    out["C5_BTC_TOM"] = pd.DataFrame({"BTC": tom.reindex(ix, method="ffill").fillna(0.0)})   # calendar: known in advance
    wk = -np.sign(ratio.pct_change(7)).fillna(0)
    wk = wk.where(D.index.dayofweek == 6).ffill().fillna(0)
    out["C6_ETHBTC_REV"] = pd.DataFrame({"ETH": daily(wk), "BTC": -daily(wk)})
    return {k: run(v, P, lev) for k, v in out.items()}


def main(open_holdout: bool) -> int:
    P, D, lev = load()
    C = cells(P, D, lev)
    G = pd.DataFrame({k: v[0] for k, v in C.items()}).loc[D0:D1].fillna(0)
    K = pd.DataFrame({k: v[1] for k, v in C.items()}).loc[D0:D1].fillna(0)
    fam = family_p(G, K)
    L = [f"§3fn CRYPTO HUNT {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ}",
         f"DISCOVERY {D0}..{D1}: best {fam['best']} net t {fam['t_net']:+.2f} p {fam['p']:.3f} null95 {fam['null95']:.2f}",
         f"{'cell':<18}{'grossSR':>8}{'netSR':>7}{'mirror':>7}{'h1':>7}{'h2':>7}{'net t':>7}{'cost%/yr':>9}{'turn/yr':>8}"]
    passers, lifts = [], []
    for k in G:
        n = G[k] - K[k]; m = -G[k] - K[k]; h = len(n) // 2
        turn = C[k][2].diff().abs().sum(axis=1).loc[D0:D1].sum() / 6
        L.append(f"{k:<18}{sharpe(G[k], 365):+8.2f}{sharpe(n, 365):+7.2f}{sharpe(m, 365):+7.2f}{sharpe(n.iloc[:h], 365):+7.2f}"
                 f"{sharpe(n.iloc[h:], 365):+7.2f}{fam['t_net_all'][k]:+7.2f}{100 * K[k].mean() * 365:9.2f}{turn:8.0f}")
        s = n * (TV / (n.std() * np.sqrt(365)))
        lifts.append(sleeve_lift(k, s.loc[D0:D1], D0, D1))
        if fam["t_net_all"][k] >= fam["null95"] and n.iloc[:h].sum() > 0 and n.iloc[h:].sum() > 0:
            passers.append(k)
    L += ["\nBOOK LIFT vs BOOK+NAS 2018..2023:"] + ["  " + x for x in lifts] + [f"\nPASSERS: {passers or 'none'}"]
    if open_holdout:
        log = OUT / "HOLDOUT_LOG"
        if log.exists():
            print("HOLDOUT ALREADY OPENED:", log.read_text()); return 1
        log.write_text(f"opened {datetime.now(timezone.utc):%Y-%m-%dT%H:%MZ} for {passers or 'ALL (informational)'}\n")
        L.append(f"\nHOLDOUT {HO}..{P.index[-1]:%Y-%m-%d}:")
        for k, v in C.items():
            g, c = v[0].loc[HO:], v[1].loc[HO:]
            L.append(f"  {k:<18} net SR {sharpe(g - c, 365):+.2f} gross {sharpe(g, 365):+.2f}")
    txt = "\n".join(L); print(txt)
    (OUT / ("report_holdout.txt" if open_holdout else "report.txt")).write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--open-holdout", action="store_true")
    raise SystemExit(main(ap.parse_args().open_holdout))
