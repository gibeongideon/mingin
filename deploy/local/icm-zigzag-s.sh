#!/bin/bash
# ZigZag S (incumbent: P>=0.60, 3 ATR trail, TP 4.3R, hold 120, breaker, vol taper, LIN sizing) on IC MARKETS demo 53208145,
# LOCAL bridge 18812, magic 360655, risk 0.30% (quarter weight, as 360636/360649).
set -uo pipefail
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/rock/Desktop/2026_Projects/Trader36/MT5/.venv/bin/python
LOG=data/v5_runs/zigzag-icm-s.log
exec 9>/tmp/zigzag-icm-s.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
timeout 900 $PY scripts/v5_zigzag_ftmo.py --config configs/v5_zigzag_icm_s.json --live --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 40000 ]; then tail -15000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
