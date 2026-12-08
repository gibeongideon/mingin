---
name: idea-intake
description: >-
  First step for ANY new trading idea in this repo: has it (or its family) already been tested and killed,
  can a retail Switch/Goat account actually execute it, and what must its pre-registration say. Searches
  the memory index, RANK.MD and every V5_FINDINGS section title, classifies hits DEAD/LIVE/LEAD/LAW, checks
  the Switch symbol census (spread bp, swap/carry, tradable), returns NO-GO or GO-WITH-PREREG and can write
  the PREREG.md stub. Use when the user says "what about X strategy", "try this idea", "my friend says",
  "test ICT / SMC / a pattern / an indicator", "new strategy", "has this been done", or before any research code.
---

# idea-intake

Three in four ideas brought here were already closed. Find out in a minute, not a week.

## Run
```bash
.venv/bin/python scripts/idea_intake.py ict sweep                       # ANY word matches; best matches first
.venv/bin/python scripts/idea_intake.py --all weekend flat --symbol XAUUSDs --symbol BRENTs
.venv/bin/python scripts/idea_intake.py gold london breakout \
    --new-angle "judged on book lift, not standalone" --write gold_london_orb   # writes data/v5_runs/<study>/PREREG.md
```

## Then judge (the tool finds; you decide)
1. **Open every DEAD hit and read why it died.** NO-GO stands unless the idea differs in a way that addresses that *mechanism*. Changing a parameter, an indicator or a timeframe does not count (RANK #17: representation is not the bottleneck). A new data type, venue cost or yardstick does count.
2. **Check the laws it must face:** RANK #8 (oracle ceiling first), #10 (beat holding, not zero), #11 (`excess(LONG)+excess(SHORT) = −2×base`: shorts on a drifting asset), #16 (intraday cost wall), #3 (kill the shorts).
3. **Executability** (memory: retail-accessible-only): the symbol must be FULL on the census, the spread in bp must be small next to the expected move, and swap matters for anything held overnight (RANK #1).
4. **GO-WITH-PREREG:** fill in the stub's cells, family size, holdout and pass bar BEFORE running anything. Then use /quant-validate, /intraday-backtest and /sleeve-test.

## Known answers (re-check when the docs change)
NO-GO with the right citation for: `ict sweep` (§3v, §3w), `martingale` (§2, §3l, §3ep), `regime gate` (Do-not-reopen #8, §3u), `--all bull flag` (§3fd).
