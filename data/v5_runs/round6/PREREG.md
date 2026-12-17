# ROUND 6 PREREG (written 2026-12-17, BEFORE any round-6 result): lift the 40082928 portfolio
**Plan:** `~/.claude/plans/once-again-we-need-ethereal-clover.md`.

**Baseline:** A+NAS+REV_B with Switch carry (`scripts/ndx_book_carry.py`, §3fx): Sharpe 2.21, 2024+ 1.45, 100K sim +$16.8K/yr, P(maxDD > 10K) 0.7%.

**Adoption bar, with carry and real Switch classic costs:**
1. matched-vol paired t vs the baseline ≥ +1.65;
2. 2024+ Sharpe not lower;
3. 100K sim $/yr higher and P(maxDD > 10K) no higher.

Contractual levers (no fitted parameter) need only 2 and 3 plus a cost audit.

## Tier 1: financing and execution
- **T1a gold rollover dodge.**
  - Flat at the last M5 bar before 17:00 NY; re-enter at the first bar ≥ 18:00 NY.
  - Variants, fixed now: {Wednesday only (triple swap), every night, Wed + Fri}.
  - Cost = real classic spread at the exit slot + at the re-entry slot (per-slot median, Apr–Dec 2026).
  - Saving = the swap avoided at −66.8 pts/lot/night (triple Wed).
  - The 16:55 → 18:05 price move while flat is charged to the variant (no assumption it is zero).
- **T1b BTC dodge.** Charge time from the 18822 deal history (swap entries per position). Variants {triple day only, nightly}; cost = classic spread at that minute.
- **T1c BTC proxy.** Census only. A proxy is modelled only if its carry is < half of BTC's −15%/yr AND it tracks BTC with a daily-return correlation ≥ 0.9 in overlapping hours.
- **T1d swap-free.** Zero-carry portfolio minus any published fee: a recommendation.

## Tier 2: structure (one variant each, no tuning)
- **T2a** XAU leg = equal-risk average of the champion recipe on XAUUSD and XAUEUR (and XAUJPY/XAUAUD/XAUGBP if Switch lists them AND a ≥10-year history exists).
- **T2b** Portfolio scaler uses the downside semi-deviation (EWMA halflife 20 on min(r, 0)) in place of the symmetric vol, same target and cap, DD scaler unchanged.
- **T2c** Book rebalance trades landing in the 16:00–16:59 NY H4 bar are deferred to the next bar when REV's signal opposes the trade's direction. Cost model unchanged.

## Tier 3: new assets
- **T3a** Every tradable Switch classic symbol not in the 70-asset study:
  - champion recipe long-only and long/short;
  - real spread + swap;
  - ≥ 3 years of history.
  - Pass: family max-stat p < 0.05 (gross), net 2024+ > 0, `sleeve_test` combined paired t ≥ 1.65 vs the 3-leg portfolio.
- **T3b** One cell: XAU leg × 1.25 when the GLD holdings 20-day change > 0, × 0.75 otherwise. Matched-vol paired t ≥ 1.65 and both halves positive.

**Stopping:** tiers in order; report each tier's null.

## Added 2026-12-17, after T1a's report revealed the reopen drift and BEFORE testing it as a sleeve
- **T1e "reopen drift" sleeve.** Long XAU at the 16:55 NY close, exit at the 18:05 NY open, Mon–Thu (Friday → Sunday excluded).
- **Cost:** classic spread (0.76 + 0.78)/2 + 2 × $0.10 slippage + ONE night's swap (the position crosses the server-00:00 rollover; triple on Wednesday).
- **Pass:** pre-2024 net > 0 with t ≥ 1.65, 2024+ net > 0, then the portfolio adoption bar.
- Being discovered inside T1a, it carries a selection flag either way.

**T2b note (before running):** the backtest book has no portfolio scaler, but the live executor applies `risk_scalar` (symmetric EWMA vol target hl 20, cap 3, DD scaler floor 0.5). So T2b reports (i) symmetric = live-like vs the baseline and (ii) downside semi-deviation vs (i). The adoption bar applies to (ii) vs the baseline.

**T2a specifics (before running):** Switch lists only XAUEURs among the gold crosses (no JPY/AUD/GBP/CHF), so T2a = XAUUSD + XAUEUR, equal risk inside the xau class. XAUEUR comes from OANDA M5 → H4 on server time (NY+7). Cost = the classic median spread in price units + the same $0.10-equivalent slippage. Carry = −39.04 pts/lot/night (≈ −4.13%/yr).

## T3a specifics (2026-12-17, BEFORE the screen ran)
- **Data:** Yahoo daily adjusted closes (the VPS D1 pull was abandoned: one symbol took 5 min and wedged bridge 18822). Universe = every trade_mode-4 Switch classic share/ETF/index/crypto/FX symbol that maps to a Yahoo ticker and is NOT in the 70-asset study; futures/metals/energies excluded (studied or orphan-rolling). VIX excluded (the CFD tracks futures, not the spot index).
- **Costs:** spread = the per-symbol `spread_bp` from the Oct-2026 full census (partly off-hours snapshots → conservative); a symbol with no recorded spread is dropped. Carry = today's census swaps (mode 6/5 = %/yr; mode 1 points → % of price × 365) on |pos|, long and short rates separately.
- **Trial:** recipe LO and LS (LS = signed EWMAC+breakout, each normalised by its expanding mean |fc|, clip ±2), 10% vol buffered position, from 2016-01-01 to 2026-06-12. Needs ≥ 4y of history, data through 2025-06, ≥ 750 active days.
- **Statistic:** candidate added as a 4th equal-risk leg; matched-vol paired t of (portfolio + candidate) vs the base. Family max-stat = `controls.family_p` (gross bootstrap, net statistic) over ALL trials.
- **Pass:** family p < 0.05 AND t ≥ 1.65 AND candidate net 2024+ > 0. Survivorship: today's listed symbols only (bias in favour of the candidates, noted).
- **Amendment (before running):** the Oct census share spreads are off-hours snapshots (100-750bp), so for US shares and US ETFs the spread is the §3dh in-hours measurement, a flat $0.31 per share → 0.31/close per unit turnover (capped 200bp). EU shares keep the census value (no in-hours measurement; conservative).

## OUTCOMES so far (2026-12-17)
- **T1a gold Wednesday rollover dodge: PASSES** (contractual). Sharpe 2.211 → 2.229, 2024+ 1.447 → 1.452, paired t +3.70, +$143/yr, P(maxDD>10K) unchanged at 0.7%. Every-night (t −2.46) and Wed+Fri (t −0.40) fail. Superseded by T1f if the futures ticket is adopted (no swap to dodge).
- **T1e reopen-drift sleeve: DEAD** once one night's swap is charged (2024+ net −1.58bp, t −2.73).
- **T1b BTC dodge: CLOSED.** Classic BTCUSDs spread is 4.88bp at every hour (rollover included) vs ~4.1bp of swap per night (15%/365). Swap accrues nightly with no triple day: the 360629 0.07-lot position shows −19.32 over ~14 nights ≈ $1.3/night = the −15%/yr model.
- **T1c BTC proxies: NOT TESTED.** The census lists no IBIT/MSTR/COIN/BITO equivalents with lower carry: US share/ETF CFDs charge −4%/yr long (mode 6), but none tracks BTC at corr ≥ 0.9 over US hours AND weekends. Recorded as no candidate.
- **T1d swap-free account (repricing):** gold swap-free → Sharpe 2.36 (2024+ 1.59), +$2.6K/yr; gold+BTC swap-free 2.44 (+$3.4K/yr); still ahead with an admin fee up to ~4%/yr. Swap-free usually covers FX + metals only (FundingPips add-on ≈ +10% fee, $10/lot commission; Switch Islamic = FX + metals, country-restricted, fee schedule unpublished).
- **T1f (follows from T1d; contractual) gold futures CFD ticket: PASSES 2 and 3.** §3cr closed this for "orphan" contracts. The 2026-12-17 census shows Switch DID roll: GC.Z6s → GC.G7s (G7 listed ~11-19, 3–4 days before Z6 expired), and every index future moved Z6 → H7. Realised carry of a long futures CFD vs spot, measured from the daily roll-check log: −4.29%/yr (Z6, 31 days) and −4.24%/yr (G7, 21 days), vs spot swap −6.63%. Priced at 4.3%/yr all-in (roll + extra spread): Sharpe 2.263, 2024+ 1.497, +$429/yr, P(DD) 0.7% unchanged (range 3.0–5.0%/yr → 2.29–2.25).
- **T2a XAUUSD+XAUEUR: LEAD, fails** (t +1.43; Sharpe 2.268, 2024+ 1.521; P(DD) 0.8% > 0.7%).
- **T2b downside scaler: FAILS** (t +0.47; worse than symmetric, t −0.98). The symmetric live-like scaler: 2.323, t +1.39. It is already what the live executor does (`risk_scalar`), so it is not a new lever.
- **T2c rebalance timing: NOT APPLICABLE.** The book's H4 bars close at 13:00 and 17:00 NY, never inside the 16:00 REV window, so no book trade lands in the 16:00–16:59 bar.
- **T3b GLD holdings flow: FAILS** (Sharpe 2.228, t +0.75; halves +0.50 / +0.44).
- **T3a census: 0 PASS.** 3,154 trials (1,577 symbols: 1,391 shares, 89 ETFs, 45 crypto, 45 FX, 7 indices), family p 1.000 (best WKHS LS t_net +1.23 vs null95 4.46), median trial t_add −3.74, zero trials with t ≥ 1.65. Best liquid names: RHM.DE LO +0.82, CAT LO +0.32, LLY LO +0.21.

## T4 / T4b FundingPips pricing (2026-12-17, after the user chose a FundingPips swap-free account)
Not an adoption test. It re-prices the same portfolio at FundingPips' costs.
- **Costs:** live FundingPips-Trial swaps: XAUUSD −67.986 pts/lot/night ≈ −6.76%/yr; BTCUSD −40.1%/yr (triple Friday). Commission: $5/lot (standard) or $10/lot (Swing or Swap-free) on FX + metals; crypto 0.04% per side. Swap-free covers FX + metals ONLY.
- **REV_B** was priced at Switch raw 0.55bp, so FundingPips adds its gold commission per trade, at both the historical and today's ($3,672) gold price.

**Results** (FP 2-Step Standard @ 5% daily, 100K):

| setup | Sharpe | $/yr | pass |
|---|---|---|---|
| no add-on, 3 legs | 1.79 | 12.4K | 92% |
| swap-free, 3 legs (historical price) | 1.67 | 11.5K | 91% |
| Swing only, 3 legs | 1.52 (hist) / 1.81 (today) | | |
| Swing + swap-free, 3 legs (today) | 1.96 | 13.6K | 93% |
| **Swing + swap-free, BOOK + NAS** | **1.68** | **13.5K** | **98% in 11.2 mo** |
| no add-on, BOOK + NAS | 1.49 | 11.1K | 96% |
| what-if: BTC also swap-free (not offered) | 1.90 | | |

- **REV_B at FundingPips** has Sharpe 0.52 (historical) / 1.03 (today's price), 2024+ 0.45–0.52, vs 1.47 at Switch. A ~220-trades/yr, 0.9bp/trade leg cannot carry a fixed $/lot commission.
- **The book at FundingPips swap-free** has Sharpe 1.107 (Switch 1.104): the gold swap saved roughly equals the extra BTC carry (−40% vs −15%).
