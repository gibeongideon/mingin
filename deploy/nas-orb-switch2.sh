#!/bin/bash
# NAS100 ORB sleeve (day-trader-skill survivor OR60_atr1_EOD_v0, V5_FINDINGS §3fd) on SWITCH 40082926
# beside the book 360650 (curated account, raw): bridge 18821, magic 360651, USTEC, 0.30% balance risk per trade.
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1   # problems -> email; trades reach the phone via trade-events-switch2
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/nas-orb-switch2.log
mkdir -p data/v5_runs
exec 9>/tmp/nas-orb-switch2.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_nas_orb_executor.py --port 18821 --symbol USTEC --magic 360651 --tag switch2 --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 40000 ]; then tail -15000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
