#!/bin/bash
# Weekly PSI drift report for the ML scalper (magic 360626, Switch 40080430, bridge 18815) -> Telegram.
# Read-only: --drift never touches orders. Disarm: systemctl --user disable --now scalp-drift-weekly.timer
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/scalp-drift-weekly.log
OUT=$(timeout 300 $PY -W ignore scripts/v5_scalp_executor.py --drift --port 18815 --symbol XAUUSDs 2>&1 | tail -16)
echo "===== $(date -u +%FT%TZ)" >> "$LOG"; echo "$OUT" >> "$LOG"
SHORT=$(echo "$OUT" | grep '^VERDICT' | head -1)
OUT="$OUT" SHORT="$SHORT" $PY -c 'import os,sys; sys.path.insert(0,"scripts"); from v5_notify import notify; notify("Scalper drift (weekly)", os.environ["OUT"], os.environ["SHORT"] or None)' >> "$LOG" 2>&1
