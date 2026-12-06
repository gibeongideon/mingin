# day-trader-skill study: pre-registration (written 2026-12-06, before any Phase 2 run)

## Branch, code and controls

- **Branch:** `day-trader-skill`. Plan: `/home/rock/.claude/plans/once-again-we-need-ethereal-clover.md`.
- **Engine:** `scripts/dts_engine.py`, a port of the pack's ORB rule. `tests/test_dts_engine.py` proves it equal to the vendor's own `history_replay` and `exit.compute`.
- **Same-bar rule:** stop first, which is the pack's rule and also the pessimistic bound.
- **Costs** are added deterministically. Bootstraps run on GROSS returns (memory: bootstrap gross, not net).

## Data and holdouts (each holdout opened ONCE, after the discovery verdicts are written)

| Source | Discovery | Holdout |
|---|---|---|
| Switch US-share CFD M5 (`data/us_m5`) | 2024-05-28 .. 2025-11-05 | 2025-11-06 .. 2026-11-05 |
| OANDA M5 indices / FX / metals / BTC (`data/oanda_hf/5`) | start .. 2025-11-13 | 2025-11-14 .. 2026-11-13 |
| Free daily (Stooq/Yahoo) | 2005 .. 2024-12-31 | 2025-01-01 .. 2026-11 |
| House PTR filings | 2014 .. 2023 | 2024 .. 2026 |

## Phase 1 (pure)

- **Rule:** the pack's defaults only. P1 stocks, P2 indices, P3 gold/BTC; 1R and 2R; gross, real-share and CFD costs.
- **Use:** Phase 1 is descriptive, the "pure" verdict. It is NOT a selection step for Phase 2.

## Family A: ORB variants (trial array fixed here)

**Grid: 192 cells per source.**

| Factor | Levels |
|---|---|
| OR minutes | 5, 15, 30, 60 |
| Stop | or_mid, or_low, atr1, atr2 |
| Target | 1R, 2R, 3R, EOD |
| Volume filter X | 0, 1.5, 2 |

Direction is long-only. Sources:
- stocks
- each index
- the 4-index book

**"Stocks in play" overlay** (stocks only), applied to the default and the best-discovery cell:
- top 20 by prior-session relative tick volume, or
- top 20 by absolute opening gap

**Both directions** (short = mirror): one extra arm on the default cell per source.

**Statistic:** daily net Sharpe of the book (pack sizing: 1% risk per trade, 3 per day for stocks, 1 per index per day).

**Family test:** signed max-stat over the 192 cells, using a GROSS stationary bootstrap of daily returns (block mean 5 days, 1,000 resamples, seed 19), costs re-applied deterministically.

**Pass bar (all must hold):**
- family-adjusted p < 0.05
- net Sharpe > 0 in both halves of discovery
- net Sharpe still > 0 at 2× cost
- beats the RAND baseline (random-slot long to 15:55, same sessions, same R)
- positive on the holdout

## Family B: the pack's daily tags

**Tags:** `breakout_20d`, `bull_flag`, `reclaim_ma20`, `oversold_bounce`. Definitions are verbatim from `scan.py::find_setups` (closes only).

**(B1) Standalone swing:**
- Enter at the next open, hold N ∈ {1, 5, 10} days, 2×ATR(14) stop.
- Long-only, equal risk.
- Universe: S&P 500 + Nasdaq 100 current members (survivorship noted as a bias in their favour), plus index / gold / BTC dailies.
- 4 tags × 3 holds = 12 cells. Max-stat as above. Benchmark: hold the same names over the same days.

**(B2) Tags as pre-filters on the Family A default cell (stocks):**
- Keep only names tagged on the prior close.
- Scored against a random same-count filter (1,000 draws). Pass = above the 95th percentile.

## Family C: Time Machine as a gate (stocks, default cell)

- **Gate:** take a trade only if TM verdict share p_t/(p_t+p_s) exceeds breakeven 1/(1+R) by ≥ 5 points.
- **Port:** the pack's i.i.d. same-slot bootstrap (±2 slots, 59 prior sessions), 2,000 replays per trade.
- **Controls:**
  - the event set is fixed (all triggered trades)
  - versus a random same-count drop (1,000 draws)
  - pass = above the 95th percentile and positive in both halves
- **Second arm, "improved TM":** a stationary block bootstrap of whole prior sessions (keeps vol clustering), scored the same way.
- **Prior:** TM ≈ barrier geometry, so we expect no lift (control #8).

## Family D: event feeds

- **(D1) House PTR purchases:** long the ticker at the next open after the FILING date, hold 5 / 20 / 60 trading days. Benchmark: SPY over the same days, plus a random-ticker placebo on the same filing dates. 3 cells.
  - Pass = family p < 0.05, both halves, holdout positive.
- **(D2) Earnings / 8-K item 2.02 exclusion** on the Family A default cell (stocks): drop trades on filing days. Versus a random same-count drop.

## Family E: transfer

- **Input:** the single best Family A cell by DISCOVERY net Sharpe on the 4-index book. This is picked once and written here before E runs.
- **Run it on:** the 25-symbol OANDA M5 panel, each instrument at its own NY-session open, plus the London-open variant for DE30/UK100.
- **Per instrument:** the pass bar as Family A, with a family max-stat over instruments.

## Phase 3: combination

- **Survivors only.** Equal-risk combination with the live XAU+BTC book, PDH and NQ long-only.
- **Report:**
  - matched-vol paired t of book+sleeves versus book
  - combined SR, deflated by the total trial count recorded here: 192 × sources + 12 + 3 + controls
  - prop pass rate

## Trial count ledger

- Phase 1: 2 targets × 3 costs × (stocks + 4 indices + gold + BTC). Descriptive; does not count for selection.
- Phase 2: A 192 per source (stocks, 4 indices, 4-index book = 6 sources → 1,152), SIP 4, both-directions 6, B 12 + 4 filters, C 2, D 4, E ≈ 27.
