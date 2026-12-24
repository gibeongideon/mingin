#!/bin/bash
# FundingPips 21636283: account-level guard every minute (all bot magics 360660/1/2). See scripts/fp_account_guard.py.
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=0
LOG=data/v5_runs/fpc-guard.log
exec 9>/tmp/fpc-guard.lock; flock -n 9 || exit 0
{ echo "== $(date -u +%FT%TZ)"; timeout 50 .venv/bin/python scripts/fp_account_guard.py --enforce --execute; echo "exit=$?"; } >> "$LOG" 2>&1
[ "$(wc -l < "$LOG")" -gt 60000 ] && { tail -20000 "$LOG" > "$LOG.tmp"; mv "$LOG.tmp" "$LOG"; }
exit 0
