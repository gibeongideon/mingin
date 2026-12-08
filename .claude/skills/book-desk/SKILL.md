---
name: book-desk
description: >-
  Read-only book desk: the XAU+BTC champion book (target vs held lots, guard state, plan) on both Switch
  accounts, the NAS100 ORB sleeve (range, trigger state, position), account equity and floating P/L per
  magic, and flags. Use when the user asks "how is the book", "book status", "is the NAS ORB in a trade",
  "what does the book want", "equity", "P/L today", or "check the accounts".
---

# book-desk

```bash
ssh trader@68.183.91.240 'cd ~/MT5 && ~/miniconda3/envs/envmt5/bin/python scripts/desk.py --scope book'
```
- **Book lines:**
  - `guards:` shows the day and total P/L against the locks.
  - The symbol table is target leverage / held lot / target lot / action.
  - `PLAN:` is what the last 4-hourly run did.
- **NAS100 ORB:**
  - `waiting` until 17:35 server.
  - `session bars … status wait`: the range is built and no trigger yet.
  - `>> event=none`: no trigger today.
  - `ENTER`: a trade was opened. It exits flat at 22:55 server (15:55 NY).
- Judge a sleeve's value with /sleeve-test, never with the desk's daily P/L.
