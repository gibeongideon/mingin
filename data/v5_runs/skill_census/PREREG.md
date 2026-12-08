# PREREG: skill census, harvesting TIMING skill rather than beta (§3fi)
Written 2026-12-08T20:11:33Z, before any result. Script: scripts/skill_vs_beta.py

## Why
§3fh: about half the book's Sharpe is beta (holding gold and BTC). The trend rules add +0.37 (t 2.07) over a
vol-targeted hold. The earlier breadth test (§3ah) chose assets by RAW Sharpe, which rewards beta. This test
chooses them by TIMING skill only.

## Universe and data
- Every data/*_D1_long.csv.
- Excluded if controls.intrabar_leak > 0.15 (the FX D1 forward-stamp leak) or fewer than 1,500 days.
- Replication: Databento CME H1 → daily close (single source, 2010+).
- Recipe: the LIVE champ_recipe_lo, vol target, buffer, D1 spread floored at the median, no change of any parameter.

## Per asset
- STRAT = the live recipe.
- VT = the same engine with a CONSTANT forecast equal to STRAT's mean forecast in discovery.
- HOLD = buy and hold.
- Timing statistic: d = vol_match(STRAT, VT) - VT. Report t(d) and HAC alpha of STRAT on HOLD.

## Windows
- Discovery: 2010-01-01 .. 2024-12-31.
- Holdout: 2025-01-01 onward, opened ONCE after the discovery verdicts.

## Family
Gross max-stat over all assets' d columns (controls.family_p): is ANY timing skill real beyond chance?

## Harvest cells (pre-registered, 4)
- **H1 skill sleeve:** equal-risk STRAT of the assets with discovery t(d) >= 2.0, excluding XAU/GOLD and BTC
  (already in the book).
- **H2a hedged timing, all assets:** per asset r = STRAT - beta*HOLD, where beta is the trailing 252-day OLS beta,
  lagged one day. The hedge charges a spread on |delta beta| plus 3%/yr financing on |beta|. Then equal risk
  across ALL eligible assets, with no selection.
- **H2b hedged timing:** the same as H2a, restricted to the H1 assets.
- **H2c hedged timing of gold and BTC** themselves (more timing, less beta) as a sleeve next to the book.

## Pass bar per cell
- sleeve_test vs BOOK,NAS in discovery: matched-vol t >= 1.65, both halves positive.
- Holdout: lift > 0.
- H1/H2b depend on the selection, so their discovery t is optimistic; the holdout is the judge.
