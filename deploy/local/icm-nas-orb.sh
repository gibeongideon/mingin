#!/bin/bash
# NAS100 ORB (§3fd OR60_atr1_EOD) on IC MARKETS demo 53208145, LOCAL bridge 18812, USTEC, magic 360654, 0.30% balance risk.
# IC USTEC: ~0.37bp spread, no commission (measured 2026-12-23) vs Switch raw 0.55bp all-in, classic 0.66bp.
set -uo pipefail
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/rock/Desktop/2026_Projects/Trader36/MT5/.venv/bin/python
LOG=data/v5_runs/nas-orb-icm.log
exec 9>/tmp/nas-orb-icm.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_nas_orb_executor.py --port 18812 --symbol USTEC --magic 360654 --tag icm --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 40000 ]; then tail -15000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
