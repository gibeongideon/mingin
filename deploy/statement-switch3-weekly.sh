#!/bin/bash
# Weekly MT5 ACCOUNT STATEMENT image for the Switch BOOK account 40082928 (bridge 18822) -> Telegram photo.
# Read-only (no orders). Added 2026-12-18 at user request. Plotting libs live in ~/MT5/.pylib_report (isolated).
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/statement-switch3.log
exec 9>/tmp/statement-switch3.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ)" >> "$LOG"
$PY scripts/v5_statement_report.py --port 18822 --tag switch3 --title "Switch Book · XAU+BTC trend + NAS100 ORB" --send "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
