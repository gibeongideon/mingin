#!/bin/bash
# GOLD SCALP BOT (demo) on SWITCH 40080430, bridge 18815, XAUUSDs, magic 360626 — the §3fc ML direction detector,
# LONG ONLY, TP 2A / SL 4A server-side, 240-min exit, 1% of equity at the SL. Every minute at :20 s.
# Pre-registration: data/v5_runs/scalp_bot/PREREG.md. Report: $PY scripts/v5_scalp_executor.py --report --tag switch
# Disarm: systemctl --user disable --now scalp-switch.timer (an open trade keeps its server-side TP/SL; the
# 240-minute exit then needs a manual close).
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/scalp-switch.log
exec 9>/tmp/scalp-switch.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_scalp_executor.py --port 18815 --symbol XAUUSDs --magic 360626 --tag switch --risk 1.0 --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 60000 ]; then tail -20000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
