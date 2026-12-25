#!/bin/bash
# FundingPips 21636283 (LOCAL bridge 18812): trade events -> Telegram. Bots: book 360660, NAS ORB 360661, ZigZag S 360662.
set -uo pipefail
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
export MT5_LOGIN=0 MT5_PASSWORD= MT5_SERVER=
PY=/home/rock/Desktop/2026_Projects/Trader36/MT5/.venv/bin/python
LOG=data/v5_runs/trade-events-fpc.log
exec 9>/tmp/trade-events-fpc.lock
flock -n 9 || exit 0
echo "===== $(date -u +%FT%TZ) $*" >> "$LOG"
$PY scripts/fp_account_guard.py --check --news-min 0 >> "$LOG" 2>&1; [ $? -ge 3 ] && { echo "wrong account/bridge down -> skip" >> "$LOG"; exit 0; }
$PY scripts/v5_trade_events_notify.py --port 18812 --label "FundingPips 100K challenge 21636283 (local)" \
  --bots "360660=Book XAU+BTC,360661=NAS100 ORB,360662=ZigZag S (quarter weight),360690=probe" \
  --milestones "1000,2000,3000,4000,5000,6000,7000,8000" --no-sl-hint --no-prop "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
[ "$(wc -l < "$LOG")" -gt 20000 ] && { tail -8000 "$LOG" > "$LOG.tmp"; mv "$LOG.tmp" "$LOG"; }
exit 0
