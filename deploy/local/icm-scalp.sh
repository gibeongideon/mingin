#!/bin/bash
# ML gold scalper (§3fc/§3fj live cell, TP2A/SL4A, long-only) on IC MARKETS demo 53208145, LOCAL bridge 18812, magic 360653.
# Runs on this desktop, not the VPS (the account is restricted on the VPS). 0.5% risk at SL, as on 40082926.
# Model trained locally (sklearn 1.9.1): 99.7% fire agreement with the VPS model on 20,000 training rows.
set -uo pipefail
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/rock/Desktop/2026_Projects/Trader36/MT5/.venv/bin/python
LOG=data/v5_runs/scalp-icm.log
exec 9>/tmp/scalp-icm.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_scalp_executor.py --port 18812 --symbol XAUUSD --magic 360653 --tag icm --risk 0.5 --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 60000 ]; then tail -20000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
