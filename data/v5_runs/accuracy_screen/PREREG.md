# Accuracy screen: how good must a forecast be before modelling it pays? (PREREG 2026-12-22, before results)

Purpose: a degraded-oracle screen. For each candidate forecast target we build a noisy oracle and measure the lift. The signal is the rank-normal score of the true outcome plus Gaussian noise, scaled to a target information coefficient (IC). This measures the book lift as a function of IC, so we know which targets are worth modelling before training anything. No model is fitted.

## Baseline
- Portfolio: equal-risk A + NAS + REV_B (§3fx), with Switch carry (XAU 6.63%/yr, BTC 15%/yr).
  - A = XAU champion + BTC, equal class risk, from `v5_basket_challenge` nets.
  - Gold comes from the Switch-native H4 file (`XAUUSDs_H4_switch3.csv`), not the spliced `XAUUSD_H4_long.csv`.
- Window: 2016-01-01 .. 2026-10-21 (the last local BTC bar). Sleeve normalisers are fixed at baseline values, so a dial's risk change counts.

## Dial
- mult = 1 + 0.5·clip(signal_z, −1, 1), in [0.5, 1.5]. It averages ~1, so the dial is a sizing dial, not a veto.
- The signal is held for a block of H trading days.
- XAU/BTC dials pay extra cost: |Δmult|·|position|·cost_frac on each block change (XAU half-spread + slippage per H4 file; BTC full spread). NAS, REV_B and ZigZag dials scale their own trades and need no extra cost.

## Targets (cells)
| # | Target |
|---|---|
| T1 | XAU sleeve, next-day return (H=1) |
| T2 | XAU sleeve, next-week return (H=5) |
| T3 | BTC sleeve, next-day return (H=1) |
| T4 | BTC sleeve, next-week return (H=5) |
| T5 | NAS ORB, next trade (H=1) |
| T6 | REV_B, next trade (H=1) |
| T7 | All four sleeves, next-month return (H=21), independent noise each: the allocation/rotation target |
| T8 | ZigZag incumbent trade R, per trade, standalone (not in the book): Switch and CME sources |

Not re-run (already closed by oracle): gold range / vol forecasting (§3gg), risk/MAE (risk-oracles memory).

## Grid and outputs
- IC grid: 1.0, 0.30, 0.20, 0.10, 0.07, 0.05, 0.03, 0.02, 0.01, 0. 200 noise draws each.
- Reported: mean ΔSharpe (portfolio; sleeve; ZigZag standalone), P(Δ>0), sign hit rate.
- IC needed for portfolio ΔSharpe +0.10 (IC*), by linear interpolation of the mean curve. For ZigZag, IC* is for standalone +0.10.

## Classification (fixed now)
| Class | Condition |
|---|---|
| PROMISING | IC* ≤ 0.05 |
| MARGINAL | 0.05 < IC* ≤ 0.10 |
| DEAD | IC* > 0.10, or +0.10 unreachable even at IC = 1 |

Reference: the best out-of-sample ICs this repo has reached on return-type targets are ~0.03–0.05 (candle language hit 0.5228; mtf panel). A target needing more than that is unlikely to be modelled.
