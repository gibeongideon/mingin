#!/bin/bash
# NAS100 ORB sleeve (day-trader-skill survivor OR60_atr1_EOD_v0, V5_FINDINGS §3fd) on SWITCH 40080430 (strategy-monitoring account)
# beside book 360595: bridge 18815, magic 360633, USTECs, 0.30% balance risk per trade.
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1   # problems -> email; trades reach the phone via trade-events
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/nas-orb-switch.log
mkdir -p data/v5_runs
exec 9>/tmp/nas-orb-switch.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_nas_orb_executor.py --port 18815 --symbol USTECs --magic 360633 --tag switch --execute --no-kill >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 40000 ]; then tail -15000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
