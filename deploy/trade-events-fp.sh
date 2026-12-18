#!/bin/bash
# Telegram trade events for FundingPips trial 40000521513 (bridge 18816). Created 2026-12-16.
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/trade-events-fp.log
mkdir -p data/v5_runs
exec 9>/tmp/trade-events-fp.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) $*" >> "$LOG"
$PY scripts/v5_trade_events_notify.py --port 18816 --label "FundingPips trial 40000521513" --bots "360641=PYRAMID enter-now (target +10% hit - halted),360647=ZigZag S (B+CB+taper+LIN),360648=NAS100 ORB (OR60 ATR1 EOD)" --milestones "50,100,200,300,400,500,600,700,800,900,1000,1100,1200,1300,1400,1500" --no-sl-hint "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
