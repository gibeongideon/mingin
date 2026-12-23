#!/bin/bash
# Telegram trade events for IC Markets demo 53208145, LOCAL bridge 18812 (runs on the desktop). Created 2026-12-23.
# Credentials: .env.notify (copied from the VPS, mode 600, git-ignored).
set -uo pipefail
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
PY=/home/rock/Desktop/2026_Projects/Trader36/MT5/.venv/bin/python
LOG=data/v5_runs/trade-events-icm.log
exec 9>/tmp/trade-events-icm.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) $*" >> "$LOG"
$PY scripts/v5_trade_events_notify.py --port 18812 --label "IC Markets 53208145 (local)" --bots "360653=Scalper,360654=NAS100 ORB,360655=ZigZag S (quarter weight)" --milestones "50,100,200,300,400,500,600,700,800,900,1000" --no-sl-hint --no-prop "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
