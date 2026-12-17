#!/bin/bash
# §3fs COMPETITION PYRAMID (experimental, NOT a validated edge) on SWITCH 40080430, bridge 18815, magic 360639.
# Entry = the ZigZag bot's own signal on this account (state file); 5% risk at a 3-ATR stop; same-size adds every
# +1.5 ATR (max 4); all legs trail 3 ATR below the peak; 240 h time exit. Every 5 minutes at :45 s.
# Disarm: systemctl --user disable --now pyramid-switch.timer (open legs keep their server-side SL).
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/pyramid-switch.log
echo "===== $(date -u +%FT%TZ)" >> "$LOG"
$PY scripts/v5_pyramid_executor.py --port 18815 --symbol XAUUSDs --magic 360639 --risk 0.05 "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
