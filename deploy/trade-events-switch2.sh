#!/bin/bash
# Telegram trade events for Switch 40082926 (bridge 18821). Created 2026-12-03. 2026-12-23: curated book + best account.
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/trade-events-switch2.log
mkdir -p data/v5_runs
exec 9>/tmp/trade-events-switch2.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) $*" >> "$LOG"
$PY scripts/v5_trade_events_notify.py --port 18821 --label "Switch Book+Best 40082926" --bots "360650=Book XAU+BTC,360651=NAS100 ORB,360652=Gold 16h reversal B,360636=ZigZag S (quarter weight),360634=Scalper,360627=ZigZag B (retired 12-23),360628=ZigZag V (retired 12-23)" --milestones "50,100,200,300,400,500,600,700,800,900,1000,1100,1200,1300,1400,1500" --no-sl-hint "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
