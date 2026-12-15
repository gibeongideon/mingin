#!/bin/bash
# Weekly bot leaderboard + CSV history -> Telegram. Read-only. Created 2026-12-15.
set -uo pipefail
cd /home/trader/MT5 || exit 1
LOG=data/v5_runs/leaderboard.log
exec 9>/tmp/leaderboard.lock
flock -n 9 || exit 0
echo "===== $(date -u +%FT%TZ) $*" >> "$LOG"
/home/trader/miniconda3/envs/envmt5/bin/python scripts/v5_leaderboard.py "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
