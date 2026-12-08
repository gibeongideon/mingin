---
name: skill-vs-beta
description: Split any trend/position strategy's Sharpe into BETA (just holding the asset), VOL-TARGETING (the same engine at constant exposure) and TIMING SKILL (what the rules add), with the matched-vol t and HAC alpha, plus the beta-hedged "pure timing" series. Use when the user asks "is this skill or just being long", "is it beta", "does the strategy beat holding", "where is the edge", "timing value", or before adding any always-in-the-market sleeve.
---

# /skill-vs-beta

The ladder (§3fh/§3fi). It uses the same engine, costs and day filter at every step:

| step | meaning |
|---|---|
| HOLD | buy-and-hold 1x |
| VT | the live vol-target + buffer engine with a CONSTANT forecast equal to the strategy's mean forecast (same average exposure, same costs) |
| STRAT | the live recipe |
| timing | d = vol_match(STRAT, VT) − VT, giving t(d); HAC alpha of STRAT on HOLD |
| hedged | STRAT − trailing-252d beta × HOLD (beta lagged one day, hedge spread + 3%/yr financing): the timing only |

```bash
.venv/bin/python scripts/skill_vs_beta.py ladder BTC            # any data/<SYM>_D1_long.csv
.venv/bin/python scripts/skill_vs_beta.py ladder GC --cme       # Databento CME continuous
.venv/bin/python scripts/skill_vs_beta.py census                # every asset, family p, harvest cells (PREREG)
.venv/bin/python scripts/validate_book_benchmarks.py            # the live book's own ladder (H4 gold + D1 BTC + NAS)
```

## Reading it
- **Timing t ≥ 2 vs VT** is real timing. Below that, the Sharpe is beta plus vol-targeting, which is cheaper to get by holding.
- **Timing depends on the bar size.** Gold's timing exists on the live H4 engine (+0.26 vs VT) but not on D1 (+0.02). Always ladder the exact live implementation.
- **The skill appears in bear markets.** A trend filter matches holding in bull runs, so judge it across a bear period (gold 2011-15).
- Run /sleeve-test on anything you harvest: the slot bar is the matched-vol lift over BOOK+NAS, not the standalone Sharpe.
- **Leak screen:** assets with `intrabar_leak > 0.15` (the FX D1 forward stamp) are excluded automatically.
