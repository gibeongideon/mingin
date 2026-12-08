---
name: forward-audit
description: >-
  Turn every live forward test into a decision: KEEP / KILL / UNDECIDED with the number of trades still
  needed. Compares each arm's live record (R from the executor's own log for PDH, NAS ORB and the scalpers;
  net bp from MT5 deal history for the ZigZag variants) with its backtest expectation, plus the ZigZag
  B-vs-V A/B. Use when the user asks "is it working live", "should we keep X", "kill or keep", "how are the
  forward tests doing", "live vs backtest", or weekly.
---

# forward-audit

```bash
ssh trader@68.183.91.240 'cd ~/MT5 && ~/miniconda3/envs/envmt5/bin/python scripts/forward_audit.py'
```

## How it decides
- `t live = mean / (sd/√n)`. `t vs bt = (mean − backtest mean) / (sd/√n)`.
- `need = ((1.96+0.84)·sd / backtest mean)²` is the trade count needed to see the backtest edge against zero with 80% power.
- **KILL** if `t vs bt < −2.5`, i.e. live is significantly worse than promised. For ZigZag, whose edge was never established, KILL means `t live < −2.5`.
- **KEEP** if `t live > 2`. Otherwise **UNDECIDED** (shows the trades remaining).
- With fewer than 10 trades the backtest sd is used, so early results cannot look decisive by luck.

## What it has taught us
- Edges of a few hundredths of an R (PDH +0.039R, scalper ~+0.034R) need **1,200–3,400 trades** to confirm live. Forward tests of them are a fill-quality and plumbing check, not an edge test. Decide them on cost and slippage (memory: stop-slippage-is-a-venue-property), not on P&L.
- The NAS ORB (+0.10R, sd 2.28) needs about 4,000 trades. It too is undecidable by P&L for years.
- Report KILL flags to the user as decisions. Never disable a bot from this tool.

## Add an arm
Append to `R_ARMS` (CSV with `event=closed` rows carrying R) or `BP_ARMS` (port, magic) in `scripts/forward_audit.py`, with the backtest expectation and its source section.
