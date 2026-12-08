---
name: xau-desk
description: >-
  Read-only gold desk: what every live XAUUSD strategy holds and wants RIGHT NOW. Covers the champion book's
  gold leg, the PDH buy stop (level, order state), the ZigZag variants (P(bottom), open trades, action),
  both scalpers (p), the XAU advisor state, and positions per magic on every Switch/Darwinex account, plus
  flags (stale bot, error, manual position, forward-audit KILL/KEEP). Use when the user asks "what is gold
  doing", "what do the bots want", "any gold trades", "status of XAU", "is the PDH order on", "desk", or
  "morning brief".
---

# xau-desk

```bash
ssh trader@68.183.91.240 'cd ~/MT5 && ~/miniconda3/envs/envmt5/bin/python scripts/desk.py --scope xau'
```
- `scripts/desk.py` sends no orders and never calls `shutdown()`.
- Intent comes from the last run block of each bot's own log, so it shows exactly what the bot decided on its latest pass.
- Positions come from `positions_get()` on each bridge.
- Add `--no-audit` for speed. The forward audit takes about 60 s.

## Reading it
- **MANUAL (yours) = magic 0.** Report it, never touch it (memory: manual-positions-user-managed). Hand trades move the bot guards.
- **STALE:** a bot has not run for 3× its interval on a weekday. Check its timer (/mt5-deploy).
- **AUDIT KILL:** the arm's live record is significantly negative. It is a decision for the user, not an automatic action.
- **The champion book is continuous sizing:** "hold" with a target lot is normal.

The daily Telegram version runs Mon–Fri 13:00 UTC (`desk-brief.timer`, `--scope all --send`).
