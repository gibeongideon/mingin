# Skills in this repo: the research-to-desk pipeline

Our pack is a **portfolio pipeline**, not a one-trade pipeline: a sleeve earns money by what it adds to the
book at equal risk, and an idea earns research time only if it is not already closed.

| step | skill | what it answers |
|---|---|---|
| 1 | /idea-intake | Was this tried? Can a retail account execute it? Write the PREREG. |
| 2 | /intraday-backtest | Session rules on M5/M1 with the verified engine and venue costs. |
| 3 | /quant-validate | Does it pass the controls (`src/evaluation/controls.py`, `verdict_card`)? |
| 4 | /sleeve-test | Does it earn a slot in BOOK+NAS (matched-vol t ≥ 1.65)? |
| 5 | /prop-sim | What does it do to the prop pass rate and the left tail? |
| 6 | /mt5-deploy | Demo forward test on the VPS, dry-run first. |
| 7 | /forward-audit | Is the live result consistent with the backtest? KEEP / KILL / UNDECIDED. |
| 8 | /xau-desk, /book-desk | What does every live strategy want right now? (also a daily Telegram brief) |

The day-trader-skill pack (`trader-*`) is installed verbatim for reference. §3fd closed all of it except the NAS100 ORB.
- `/skill-vs-beta`: splits any always-in sleeve into beta / vol-targeting / timing (`scripts/skill_vs_beta.py`, §3fh/§3fi). Run it before adding any trend sleeve.
- `/candle-clock`: XAUUSD candle structure by NY hour, no ML (`scripts/candle_clock.py`, §3ft). Atlas, a scan with the controls built in, and a live read of the last candle.
