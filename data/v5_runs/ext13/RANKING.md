# 13 external sources ranked against our body of work (§3ff, 2026-12-08)

**Yardstick.** What our 150+ studies need from a source:
- (1) an exact, testable rule on instruments a retail Switch/Goat account can trade
- (2) evidence that is honest about costs, out-of-sample data and controls
- (3) something not already closed in V5_FINDINGS
- (4) tooling we lack

**Score:** 0–10. Our own repo, as the reference, would score ~9: every claim has a PREREG, a family p, matched-vol t and a one-shot holdout.

| Rank | Source | What it is | Edge claimed / evidence | Testable on our instruments | Intake → test result | Tooling taken | Score |
|---|---|---|---|---|---|---|---|
| 1 | tradermonty/claude-trading-skills | ~95 US-equity swing skills, unit-tested, point-in-time | None; says itself its thresholds are "uncalibrated" | DD tiers, FTD, momentum burst, crypto regime | DD overlay on NAS ORB: t −1.22 / −1.57. FTD: t −1.25, loses to hold, NO SLOT (book 1.89→1.67). Burst: NO-GO §3bi. Crypto regime: NO-GO §3u/§3ea | **HAC residual alpha → sleeve_test; blocking reasons → verdict_card** | 5 |
| 2 | HKUDS/Vibe-Trading | LLM agent harness, 478-alpha zoo, 20 brokers | None; ledger parity is an engine check, and the README admits survivorship bias | Alpha101 formulas, BTC funding | Formulas: NO-GO §3ak (21,300-trigger null). Funding: NO-GO §3ea | Pattern only: fee/slippage reruns and 3-level live permissions (we already gate this) | 4 |
| 3 | agiprolabs/claude-trading-skills | 68 skills, Solana/DeFi heavy, 119 real scripts | None | ATR-pct × trend regime grid | NO-GO (regime-gate family §3u) | None: its CSCV `overfit_detector` = our `pbo_cscv` | 3 |
| 4 | everything-claude-trading | 82 textbook SKILL.md notes | Book Sharpe figures (0.3–0.5 net trend) | MVRV filter, Turtle skip-after-winner | MVRV half-size >3.5: t −0.04, scalar t −0.30, fail. Skip-after-winner: NO-GO §3bo (signs serially independent) | None | 3 |
| 5 | Agensi marketplace | 31 skills, listings only | None | BTC MVRV / 200-week MA scalar | Same test as above: fail (MVRV > 3.5 on only 1.1% of 2016+ days) | None | 2 |
| 6 | ariadng/metatrader-mcp-server | MT5 MCP, ~25 tools, no auth | n/a (tool) | n/a | n/a | Deferred: unsafe close-all tools, no read-only mode; xau-desk/book-desk already cover reads | 2 |
| 7 | TradingAgents (paper + repo) | Multi-agent LLM "trading firm" | Sharpe 5.6–8.2 on a 3-month, 3-ticker window, no costs; authors flag their own AAPL result | LLM-as-trader | NO-GO: memory claude-llm-h4-trader-no-edge (50% hit, net < hold) | None (bull/bear debate pattern noted only) | 2 |
| 8 | virattt/ai-hedge-fund | Educational LLM persona voting on stocks | None | Single-stock fundamentals | Not applicable to XAU/BTC/NAS CFDs | None | 1 |
| 9 | FinGPT | Fine-tuned sentiment LLMs | F1 scores only, no trading result | Headline sentiment | NO-GO: foundation-models-no-gold-direction (§3ew) | None | 1 |
| 10 | jakeschincariol/trader-skill | Investor sibling of day-trader-skill | None | 13F copycat | NO-GO: same family as congress-following (§3fd D1 dead) | None (the day-trader sibling already gave the NAS ORB) | 1 |
| 11 | hayatoy/ml-forex-prediction | 2017 GBM notebook on EURUSD | 58.8% on 114 days, leaky | Lagged-return classifier | NO-GO: leaks (full-sample scaling, NaN label); weaker than our killed ML (§3r, ZigZag) | None | 1 |
| 12 | Snyk article | List of Claude finance tools | None | None | n/a | None | 0 |
| 13 | MQL5 product 39150 | Manual trade-manager panel | None | None | n/a | None | 0 |

**Summary.**
- **Ideas:** 8 extracted. 5 were stopped at intake with the right citations (the intake script works as designed). 3 were tested as a 5-cell family: **family p 0.942, 0 survivors**. The holdout (opened once) agreed: all cells have |t| < 1.
- **Tooling:** 2 tools adopted (HAC residual alpha, blocking reasons). 1 rejected as a duplicate (CSCV). 1 deferred (MCP).
- **Against our work:** no external source holds a cost-aware, out-of-sample-validated edge on our instruments. The ones that look strongest on paper (TradingAgents Sharpe 8) have the weakest evidence. The best use of these packs is as an *idea list to run through intake*, and our controls are what separate signal from story.
