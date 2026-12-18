# PREREG — TIB + HMM-gated dynamic ATR grid on gold (friend's bot), 2026-12-18

Written BEFORE any result. Script: `scripts/v5_tib_hmm_grid.py`.

## Idea (as described by the friend)
Dynamic grid with ATR-scaled spacing; a Hierarchical HMM regime filter that trades only when the regime
posterior is > 80%, with the neutral regime switched off; built on Tick Imbalance Bars (TIBs).

## Prior closures this must answer (idea-intake NO-GO hits)
- §3df: a grid's lower drawdown is its lower EXPOSURE. It must beat a constant mix at its own average
  signed exposure, not buy-and-hold.
- §3dz/§3u: HMM regime gates carried no information on gold (bear-state days fell 47.7% vs 49.1%).
- §3ag: activity-clock bars did not de-noise gold (tick bars t +0.13).
Materially new here: imbalance-triggered sampling (not activity bars), and the grid+gate as ONE system.

## Data / approximations (stated limits)
- OANDA XAUUSD 5-second bars (mid), 2019-01-01..2026-11-14. Tick proxy: each 5S bar contributes
  b·v, where b = tick-rule sign of its close change (carried when 0) and v = its tick count.
  Real per-tick signs are not available (the friend's own stated blocker).
- TIB per Lopez de Prado: close the bar when |Σ b·v| ≥ E[T]·|E[b·v]|, both EWMAs (span 100 bars);
  E[T] clamped to [0.25×, 4×] of the initial calibration. The initial threshold is calibrated so the
  first 2019 month averages ~30 min per bar.
- Control bars: TIME bars with the SAME average duration as the TIB sample (whole pipeline re-run).

## Regime model
- A 3-state Gaussian HMM on [bar log return, log bar range] (a flat HMM approximates the HHMM; noted).
  Walk-forward: refit at each month start on the trailing 6,000 bars. States are labelled by mean
  return: bull = highest, bear = lowest, neutral = middle. The FILTERED (forward-only) posterior is
  read at each bar close; no smoothing, no lookahead.
- Gate: long grid only if P(bull) > 0.80; short grid only if P(bear) > 0.80; otherwise no new grid.

## Grid engine
- On a gated bar close with no basket open: anchor A = close; limit orders at A ∓ i·k·ATR14(bars),
  i = 1..N (N = 5). Each filled leg has TP = fill ± k·ATR. Basket stop at A ∓ (N+1)·k·ATR.
- Equal units sized so a full basket at its stop loses 1% of equity.
- Pessimistic bar order: adds fill before TPs; a leg cannot fill and TP in the same bar; the stop
  is checked before TPs.
- If the regime flips to the OPPOSITE side, flatten at the close. If the gate merely drops below 0.8,
  pendings are cancelled and open legs keep their TP/stop.
- Costs: 0.65bp per leg (Switch classic $0.24 spread at ~$3,700), swap long −5.75%/yr, short −1%/yr
  of notional per day held.

## Cells (family = 4)
{TIB, TIME} × k ∈ {0.5, 1.0}.

## Controls
1. **GATE NULL:** the same grid with the regime-label series circularly shifted by a random offset
   (same on-fraction and long/short mix), 200 draws; family max-stat p.
2. **EXPOSURE:** a constant mix holding gold at the cell's own average signed exposure, same costs.
3. **BAR TYPE:** TIB vs TIME at matched duration.

## Pass bar (all required, on the dev sample 2019-01..2024-06, then the holdout opened ONCE)
- Family max-stat gate p ≤ 0.05.
- Net Sharpe > the matched-exposure mix's Sharpe.
- Holdout 2024-07..2026-11: the best dev cell's net Sharpe > 0 and > its matched mix.
- TIB claim: TIB beats TIME at the same k in dev AND holdout.

## AMENDMENT 1 (2026-12-18, before any grid result was seen)
The López de Prado EWMA threshold (E[T]·|E[b·v]|) collapsed on this data: |E[b·v]| shrinks toward zero, so
4.9M bars averaged 0.6 min against a 30 min target (a known instability of the original rule). The
run was stopped before the grid stage. Replacement (the same idea, stable): close the bar when
|Σ b·v| ≥ a·σ, where σ = EWMA std of the per-5S signed flow b·v (span 20,000 5S slices ≈ 1 day).
Under random signs the hitting time is ≈ a² slices; one-sided flow closes bars sooner, which is the
TIB property. `a` is calibrated on Jan 2019 for a ~30 min average bar. Everything else is unchanged.
The only output seen from the broken run: gate-conditioned next-bar returns of +0.10/−0.01bp
(TIB) and −0.02/+0.04bp (TIME) on the collapsed bars — no grid or P&L numbers.
