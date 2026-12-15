# PREREG: near-TP runner (§3fr)
Written 2026-12-15T08:35:54Z, BEFORE results. Script: scripts/v5_tp_runner.py

## Why
User, 2026-12-15: when a trade is super close to its TP, remove the TP, put the SL just below,
then trail aggressively to catch big moves. The user's hypothesis: the original move is still captured.
That hypothesis is NOT taken for granted. A trade that touches the trigger and then pulls back is now
stopped at the lock price, which is below the TP. Under the base rule the same trade would have
been filled AT the TP. Measured here.

## Systems (the live bots that have a TP; Book, NAS ORB and PDH have none)
- **S1, the gold ML scalper:** OANDA M1 2012..2026-11.
  - Cached walk-forward p (scalp_v2/p.npy), entry when p crosses 0.60, LONG, TP 2A / SL 4A, 240 min.
  - Goat cost $0.34.
- **S2, the §3fq basket:** six instruments on OANDA M5, cached walk-forward p (scalp_panel/p_*.npy), same rule, census spread.
- **S3, ZigZag B + circuit breaker:** CME 2012+ and Switch 2018+ H1.
  - Cached probs, p ≥ 0.60, 3-ATR trail, TP 4.3R, 120 bars.
  - Spread $0.25 / $0.34, Switch swap.

## Runner rule (all variants; one trade at a time, so entries re-sequence honestly)
1. Trigger when the bar high reaches entry + f × (TP distance).
2. From then on there is NO TP. Stop = max(current stop, trigger − 0.25·A).
3. The stop is then raised to peak − k·A, where peak uses closed bars only.
   - The stop is checked BEFORE the peak update in each bar, which is the pessimistic bar order.
   - A = the system's ATR unit: scalper A, ZigZag ATR14 at the signal bar.
4. Time cap is Hx.

## Cells (12 per system)
- f ∈ {0.90, 0.95}
- k ∈ {0.5, 1.0, 2.0}
- Hx ∈ {base cap, 3 × base cap}

## Judgement (per system, vs its own base rule on the same data)
- Daily P&L difference (runner − base), net of costs.
- Family: gross max-stat over the 12 cells' daily differences (controls.family_p).
- PASS needs all of:
  1. family p ≤ 0.05;
  2. best cell's daily-diff t ≥ 2;
  3. both halves of the sample positive;
  4. Sharpe not lower than base.
- Halves: S1 2012-22 / 2023-26; S2 2012-18 / 2019-26; S3 first and second half of each source.
- Also reported:
  - TP-hit trades that would now close BELOW the TP (the cost);
  - the share of runners that ran past 2× the TP distance (the prize).
- No virgin holdout. Exit overlays are judged on full history with the both-halves rule, so say so.

## Addendum 2026-12-15T09:18:57Z, BEFORE results: breakeven-near-TP (§3fr-b)
User: "what if I have SL break even when approaching TP".
- **Rule:** keep the TP unchanged. When the high reaches entry + f × (TP distance), with f ∈ {0.50, 0.75, 0.90},
  move the SL to entry, effective from the NEXT bar (pessimistic).
- **Fixed event set:** the base rule's own entries are replayed one by one, as the §3co rule requires.
- **Judged on mean net bp/trade vs base:** paired t ≥ 2, both halves > 0, and the family max-stat on 3 cells.
- **Systems:** S1, S2 and S3 as above.
