#!/bin/bash
# §3fs COMPETITION PYRAMID (experimental) on PEPPERSTONE RAZOR DEMO 61654487 (50K), bridge 18824, magic 360640.
# Signal = the Switch 40080430 ZigZag state file (same gold bottom signal); 5% risk, same-size adds every +1.5 ATR (max 4),
# 3-ATR trail on all legs, 240 h exit. Every 5 minutes at :50 s.
# Disarm: systemctl --user disable --now pyramid-pepper.timer
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/pyramid-pepper.log
echo "===== $(date -u +%FT%TZ)" >> "$LOG"
$PY scripts/v5_pyramid_executor.py --port 18824 --symbol XAUUSD --magic 360640 --risk 0.05 \
    --zz-state data/v5_runs/zigzag_trail_switch_state.json --signal-from-other-account \
    --state data/v5_runs/pyramid_pepper_state.json --lock /tmp/pyramid-pepper.lock "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
