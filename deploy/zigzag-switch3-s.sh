#!/bin/bash
# ZigZag arm S at QUARTER weight on the BOOK account 40082928 (bridge 18822, XAUUSDs, magic 360649). Added 2026-12-22 on user request.
# Same rule as 360636 (40082926); risk_frac 0.003 = 1/4 of account risk. See configs/v5_zigzag_switch3_s.json _risk_note.
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1   # 2026-11-06: phone gets only trade events + advisor; this job -> email
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/zigzag-switch3-s.log
mkdir -p data/v5_runs
exec 9>/tmp/zigzag-switch3-s.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
/home/trader/MT5/deploy/zz_slot.sh timeout 900 $PY scripts/v5_zigzag_ftmo.py --config configs/v5_zigzag_switch3_s.json --live --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
