# NDX back in the book? (written 2026-12-17, BEFORE any result)
**Question (user):** NDX was dropped 2026-10-19 (§3br) because it cut the challenge pass rate 72.4% → 67.7%. The goal is now ONE funded-account portfolio, so re-test with carry.

**Books:** `v5_basket_challenge.build` (long-only champion recipe, equal class risk, buffered positions, spread + slippage), classes:
- **A:** {xau, crypto} = the live BOOK;
- **B:** {xau, crypto, eq_us: NDX}.

**Carry:** Switch, measured live 2026-12-17, charged on the long position each bar (rate / bars per year):
- XAU −6.63%/yr (−66.8 pts/lot/night on 100 oz at ~$3,679);
- NDX −5.59%/yr (−40.69 pts × 0.1 on 1 contract at ~26,577);
- BTC −15%/yr (interest mode).

**Portfolio:** each book + NAS (NAS100 ORB, sleeves_daily) + REV_B (gold 16:00 reversal, round3_daily), equal risk, 2016-01-01 → the last date ALL legs have data (NDX/XAU files end 2026-06).

**Decision rule — B replaces A only if ALL hold, with carry:**
1. B+NAS+REV_B vs A+NAS+REV_B matched-vol paired t ≥ +1.65;
2. 2024+ Sharpe not lower;
3. funded-stage 100K sim (`rev15_panel.acct`: 10K max DD, 5K daily; vol dial set for 95th-pct 12-month DD ≤ 8%): mean $/yr higher and P(maxDD > 10K) not higher.

**Reported, not decisive:**
- the FP 2-step pass rate (challenge objective);
- the without-carry figures;
- the NDX-trend vs NAS-ORB correlation.

## OUTCOME (2026-12-17) — V5_FINDINGS §3fx: KEEP A (no NDX). All three rules fail.
1. Paired t **−0.60** (needs +1.65).
2. 2024+ Sharpe **1.36 vs 1.45** (lower).
3. Funded sim: $/yr +17.5K vs +16.8K (higher), but P(maxDD > 10K) **1.1% vs 0.7%** (higher) → fails.

Reported, not decisive:
- The 4-equal variant (A + NDX as its own sleeve + NAS + REV_B) has the best FP 2-step pass (95% vs 88%) and the lowest max DD ($7.2K), but Sharpe 2.02 and +16.3K/yr.
- NDX trend vs NAS ORB correlation: 0.27.
