# PREREG: ZigZag "probe at 0.55, add at 0.60" pyramid (2026-12-22, written before any cell ran)

User, 2026-12-22: "the ZigZag fires over 60 percent after signalling 55+, meaning it enters a bit late. Can you
backtest a version that pyramids on this but small lot, such that when 55+ arrives it enters a small position then adds".

## Prior results this must face
- §3fo (15-min cadence): entering EARLIER on the same signal got WORSE prices (still falling), t +0.26.
- §3ee: threshold 0.50 adds low-probability fires with expectancy −0.002R; frequency is not a free dial.
- xau-scalein-is-leverage: 54 scale-in variants lose to plain base at matched CAGR.
- §3eh: probability-scaled sizing (LIN) is a weak positive lead (+0.06..0.14 SR, family p 0.021 CME / 0.061 Switch).
- **What is new here:** the 0.60 trades stay EXACTLY as they are (same event set); only a small extra leg is added
  at the 0.55 crossing. That separates "is the 0.55 bar a cheaper entry" from "fewer/other trades".

## Engine (unchanged, `scripts/v5_zigzag_frequency.Sim`)
- Base = variant B + same-day circuit breaker k=1.0: P ≥ 0.60, entry next open + $0.25 spread, 3 ATR stop + trail,
  TP 4.3R, max hold 120 H1 bars, one main position at a time, 0.25% risk. Cached walk-forward probabilities,
  CME GC 2012-26 and Switch XAUUSDs 2018-26 (swap −6%/yr).
- **Probe leg:** on bar i with P ≥ T_probe, the circuit breaker off, and NO main and NO probe position open: open a
  probe at size k × 0.25% with the identical exit rules from its own entry. The main leg fires exactly as in the base
  (it is "the add"). P ≥ 0.60 also satisfies P ≥ T_probe, so a probe opens on the main bar itself when P jumps straight
  past 0.60 and the account is flat.

## Cells (family K = 6)
| cell | T_probe | probe size k | main size m | meaning |
|---|---|---|---|---|
| A25_55 | 0.55 | 0.25 | 1.0 | small extra probe (the user's idea) |
| A50_55 | 0.55 | 0.50 | 1.0 | bigger probe |
| PRE_55 | 0.55 | 0.30 | 0.70 | same total risk as base when both legs fill: isolates the "better average entry" from extra exposure |
| A25_50, A50_50, PRE_50 | 0.50 | as above | | sensitivity to an earlier probe |

## Diagnostics (reported, not gates)
1. For main trades preceded by a probe in the same flat spell: (main entry − probe entry) / ATR. Positive = the
   probe bought cheaper (the user's premise).
2. Probe expectancy (R) split: episodes that went on to a 0.60 fire vs probes that never did.

## Pass bar (all of these, in BOTH sources)
1. Family: White reality check over the 6 cells' matched-vol daily differences vs base, p < 0.05.
2. Best cell: matched-vol paired t vs base ≥ +1.65, positive in both halves.
3. Random-probe control: the best cell's Sharpe beats the 95th percentile of 500 runs where the same number of probes
   at the same size open at RANDOM eligible bars (flat, breaker off), so "any small extra long on gold" is not credited.
4. At 2× spread, the cell's Sharpe is still ≥ the base's.

## Expectation (written down so the result can surprise)
Most likely 0/6. §3fo says the price is still falling between the 0.55 and 0.60 bars, so the probe buys higher, not
lower. Probes that never reach 0.60 are §3ee's losing low-probability fires. PRE_55 is the honest cell; A-cells mostly
add exposure, which the matched-vol t removes.
