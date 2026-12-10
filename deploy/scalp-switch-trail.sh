#!/bin/bash
# §3fk forward-test ARM: the live scalper entries with a 3-ATR trailing stop and NO take-profit (wins only in the
# 2023+ trending regime in backtest: +7.6bp vs +4.5bp; flat in 2012-22). Switch 40080430 (monitoring account),
# magic 360635, beside the fixed-exit scalper 360626. No kill rule (monitoring account).
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/scalp-switch-trail.log
exec 9>/tmp/scalp-switch-trail.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_scalp_executor.py --port 18815 --symbol XAUUSDs --magic 360635 --tag switch-trail --risk 1.0 --trail-k 3 --no-kill --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 60000 ]; then tail -20000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
