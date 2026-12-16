#!/bin/bash
# §3fs COMPETITION PYRAMID, ENTER-NOW variant, on FUNDINGPIPS-TRIAL 40000521513 ($100K), bridge 18816, magic 360641.
# Goal (user 2026-12-16): reach +10% as fast as possible. No signal wait: opens a pyramid whenever flat.
# 4% risk at a 3-ATR stop; same-size adds every +1.5 ATR (max 4); all legs trail 3 ATR below the peak; 240 h exit.
# Guards: +10% over 100,000 -> flatten and halt for good; -4% vs day-start equity -> flatten, no trading until next server day.
# Every minute at :55 s. Disarm: systemctl --user disable --now pyramid-fp.timer
set -uo pipefail
cd /home/trader/MT5 || exit 1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/pyramid-fp.log
echo "===== $(date -u +%FT%TZ)" >> "$LOG"
$PY scripts/v5_pyramid_executor.py --port 18816 --symbol XAUUSD --magic 360641 --risk 0.04 --enter-now \
    --target-pct 10 --daily-stop-pct 4 --initial-balance 100000 \
    --state data/v5_runs/pyramid_fp_state.json --lock /tmp/pyramid-fp.lock "$@" >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
