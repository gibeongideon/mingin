#!/bin/bash
# Telegram trade events for Switch Scalp+ZigZag 40082929 (bridge 18823). Created 2026-12-03.
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/trade-events-switch4.log
mkdir -p data/v5_runs
exec 9>/tmp/trade-events-switch4.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) $*" >> "$LOG"
$PY scripts/v5_trade_events_notify.py --port 18823 --label "Switch Scalp+ZigZag 40082929" --bots "360630=ZigZag B (TP 4.3R + breaker),360631=Scalp (ML detector long TP 2A SL 4A),360637=Scalp BASKET (XAUEUR BRENT EURUSD USDCAD EURJPY GBPJPY; M5),360642=NY-15h REVERSAL A (exit 16:50),360643=NY-15h REVERSAL B (exit 16:30),360644=OIL 09:00 open fade,360646=NAS100 ORB (OR60 ATR1 EOD)" --milestones "50,100,200,300,400,500,600,700,800,900,1000,1100,1200,1300,1400,1500" --no-sl-hint "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
