#!/usr/bin/env python3
"""ZigZag "probe at 0.55, add at 0.60" pyramid (user 2026-12-22). Prereg data/v5_runs/zigzag_probe_pyramid/PREREG.md.

Base = variant B + same-day circuit breaker (P >= .60), unchanged. A small PROBE leg opens at P >= T_probe while the
account is flat; the main 0.60 fire is the add. Same exits for both legs (Sim.trade). Both sources.

    .venv/bin/python scripts/v5_zigzag_probe_pyramid.py cme
    .venv/bin/python scripts/v5_zigzag_probe_pyramid.py switch
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_zigzag_fall_gate import circuit, daily  # noqa: E402
from scripts.v5_zigzag_frequency import Sim, paired_t, reality_check  # noqa: E402
from scripts.v5_zigzag_long_history import OUT, RISK, SPREAD, SRC, THR, load, sharpe  # noqa: E402

OUTD = ROOT / "data" / "v5_runs" / "zigzag_probe_pyramid"
CELLS = {"A25_55": (0.55, 0.25, 1.0), "A50_55": (0.55, 0.50, 1.0), "PRE_55": (0.55, 0.30, 0.70),
         "A25_50": (0.50, 0.25, 1.0), "A50_50": (0.50, 0.50, 1.0), "PRE_50": (0.50, 0.30, 0.70)}
N_RAND = 500


def mains(sim, fire, spread):
    out, busy_until = [], -1
    for i in np.flatnonzero(fire):
        if i >= sim.n - 1 or i < busy_until:
            continue
        s, j, R = sim.trade(int(i), spread)
        busy_until = j
        out.append((int(i), s, j, R))
    return out


def probes(sim, cand, main_busy, spread):
    """One probe at a time, only when no main is open at the decision bar."""
    out, busy_until = [], -1
    for i in np.flatnonzero(cand & ~main_busy):
        if i >= sim.n - 1 or i < busy_until:
            continue
        s, j, R = sim.trade(int(i), spread)
        busy_until = j
        out.append((int(i), s, j, R))
    return out


def ret(sim, legs, size):
    r = np.zeros(len(sim.days))
    if legs:
        j = np.array([x[2] for x in legs])
        R = np.array([x[3] for x in legs])
        np.add.at(r, sim.days.get_indexer(sim.t[j].normalize()), RISK * size * R)
    s = pd.Series(r, index=sim.days)
    return s[s.index.dayofweek < 5]


def busy_mask(n, legs):
    b = np.zeros(n, bool)
    for i0, _, j, _ in legs:
        b[i0 + 1:j] = True            # a main decided on bar i0 is open for decisions i0 < i < j
    return b


def main() -> int:
    src = sys.argv[1]
    cfg = SRC[src]
    start = pd.Timestamp(cfg["start"])
    g = load(src, cfg["gold"])
    p = pd.read_csv(OUT / src / "probs.csv", index_col=0, parse_dates=True).iloc[:, 0].reindex(g.index).to_numpy()
    sim = Sim(g, start, cfg["swap"])
    cb = circuit(g, daily(g), 1.0, "day")
    live = np.isfinite(p) & ~cb & sim.ok
    fire = live & (p >= THR)
    L = [f"ZigZag PROBE PYRAMID, {src.upper()} gold H1, {start.date()} -> {g.index[-1]}"]

    res = {}
    for spread in (SPREAD, 2 * SPREAD):
        M = mains(sim, fire, spread)
        mb = busy_mask(sim.n, M)
        base = ret(sim, M, 1.0)
        res[spread] = dict(M=M, base=base, cells={})
        for name, (tp, k, m) in CELLS.items():
            P = probes(sim, live & (p >= tp), mb, spread)
            res[spread]["cells"][name] = dict(P=P, r=ret(sim, M, m) + ret(sim, P, k))
    M, base = res[SPREAD]["M"], res[SPREAD]["base"]
    RM = np.array([x[3] for x in M])
    L.append(f"base (B + breaker, 0.25%): {len(M)} trades, Sharpe {sharpe(base):+.2f}, expectancy {RM.mean():+.3f}R")

    # ---- diagnostics on the user's premise (T_probe 0.55)
    P55 = res[SPREAD]["cells"]["A25_55"]["P"]
    pi = np.array([x[0] for x in P55])
    prev_exit = -1
    same, earlier = 0, []
    for i0, s, j, _ in M:
        k = np.flatnonzero((pi <= i0) & (pi >= prev_exit))
        if len(k):
            q = P55[k[-1]]
            if q[0] == i0:
                same += 1
            else:
                earlier.append(((sim.o[s] - sim.o[q[1]]) / sim.a[q[0]], i0 - q[0]))
        prev_exit = j
    E = np.array(earlier) if earlier else np.zeros((0, 2))
    main_fire_bars = np.array([x[0] for x in M])
    went = np.array([np.any((main_fire_bars >= x[0]) & (main_fire_bars < x[2])) for x in P55])
    PR = np.array([x[3] for x in P55])
    L += ["", "PREMISE CHECK (probe at 0.55):",
          f"  main trades with a probe on the SAME bar (P jumped straight past 0.60): {same}",
          f"  main trades with an EARLIER probe: {len(E)}, median {np.median(E[:, 1]) if len(E) else 0:.0f} bars earlier",
          f"  main entry minus earlier probe entry: mean {E[:, 0].mean() if len(E) else 0:+.3f} ATR "
          f"(t {E[:, 0].mean() / E[:, 0].std() * np.sqrt(len(E)) if len(E) > 2 else 0:+.2f}); positive = the probe bought cheaper",
          f"  probes that went on to a 0.60 fire: n {went.sum()}, expectancy {PR[went].mean():+.3f}R",
          f"  probes that never did:               n {(~went).sum()}, expectancy {PR[~went].mean():+.3f}R"]

    # ---- cells
    rows, D = [], []
    for name, c in res[SPREAD]["cells"].items():
        r = c["r"]
        t, d = paired_t(r, base)
        D.append(d.to_numpy())
        h = len(d) // 2
        th1 = d[:h].mean() / d[:h].std() * np.sqrt(h)
        th2 = d[h:].mean() / d[h:].std() * np.sqrt(len(d) - h)
        r2, b2 = res[2 * SPREAD]["cells"][name]["r"], res[2 * SPREAD]["base"]
        eq = (1 + r).cumprod()
        rows.append(dict(cell=name, probes=len(c["P"]), probe_R=round(np.mean([x[3] for x in c["P"]]), 3),
                         SR=round(sharpe(r), 2), dSR=round(sharpe(r) - sharpe(base), 2), t=round(t, 2),
                         t_h1=round(th1, 2), t_h2=round(th2, 2), SR_2x=round(sharpe(r2), 2), base_2x=round(sharpe(b2), 2),
                         maxDD=round(100 * (1 - eq / eq.cummax()).max(), 2)))
    A = pd.DataFrame(rows)
    obs, mx = reality_check(np.column_stack(D))
    pfam = float((mx >= obs).mean())
    eqb = (1 + base).cumprod()
    L += ["", f"CELLS vs base (matched-vol paired t; base maxDD {100 * (1 - eqb / eqb.cummax()).max():.2f}%)",
          A.to_string(index=False), f"family reality check (6 cells): max t {obs:+.2f}, p {pfam:.3f}"]

    # ---- random-probe control for the best cell
    best = A.loc[A.t.idxmax()]
    tp, k, m = CELLS[best.cell]
    mb = busy_mask(sim.n, M)
    elig = live & ~mb
    n_target, ne = int(best.probes), int(elig.sum())
    rng = np.random.default_rng(23)
    rate = n_target / ne
    for _ in range(6):                                    # calibrate the candidate rate to hit the probe count
        got = np.mean([len(probes(sim, elig & (rng.random(sim.n) < rate), mb, SPREAD)) for _ in range(5)])
        rate *= n_target / max(got, 1)
    base_m = ret(sim, M, m)
    nul = np.array([sharpe(base_m + ret(sim, probes(sim, elig & (rng.random(sim.n) < rate), mb, SPREAD), k))
                    for _ in range(N_RAND)])
    L += ["", f"RANDOM-PROBE CONTROL for best cell {best.cell} (Sharpe {best.SR:+.2f}, {n_target} probes): random "
          f"probes median {np.median(nul):+.2f}, 95th {np.percentile(nul, 95):+.2f}, percentile of real "
          f"{100 * (nul < best.SR).mean():.0f}"]
    ok = pfam < 0.05 and best.t >= 1.65 and best.t_h1 > 0 and best.t_h2 > 0 and best.SR > np.percentile(nul, 95) \
        and best.SR_2x >= best.base_2x
    L.append(f"\nVERDICT {src.upper()}: {'PASS (' + best.cell + ')' if ok else 'FAIL'}")
    txt = "\n".join(L)
    print(txt)
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / f"report_{src}.txt").write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
