#!/bin/bash
# NAS100 ORB sleeve (day-trader-skill survivor OR60_atr1_EOD_v0, V5_FINDINGS §3fd) on SWITCH 40082929
# added 2026-12-18 at user request: bridge 18823, magic 360646, USTEC (raw-group name, no s), 0.30% balance risk per trade.
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1   # problems -> email; trades reach the phone via trade-events-switch4
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/nas-orb-switch4.log
mkdir -p data/v5_runs
exec 9>/tmp/nas-orb-switch4.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_nas_orb_executor.py --port 18823 --symbol USTEC --magic 360646 --tag switch4 --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 40000 ]; then tail -15000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
