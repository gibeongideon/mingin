#!/bin/bash
# ZigZag arm S (B + circuit breaker + vol taper + LIN prob sizing; V5_FINDINGS 3fp) on FUNDINGPIPS-TRIAL 40000521513,
# bridge 18816, XAUUSD (+EURUSD/GBPUSD/USDJPY pooled), magic 360647. Added 2026-12-18 at user request
# ("add the best ZigZag"); config copied verbatim from Switch 360636. Avg risk 0.25%, no TP lock, 3-ATR trail.
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1   # trades reach the phone via trade-events-fp
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/zigzag-fp-s.log
mkdir -p data/v5_runs
exec 9>/tmp/zigzag-fp-s.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
flock -w 1500 /tmp/zigzag-global.lock timeout 900 $PY scripts/v5_zigzag_ftmo.py --config configs/v5_zigzag_fp_s.json --live --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -8000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
