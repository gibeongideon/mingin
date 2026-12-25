#!/bin/bash
# FundingPips 21636283: ZigZag S at quarter weight, magic 360662, configs/v5_zigzag_fpc_s.json (risk_frac 0.0015).
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
source deploy/local/fpc-preflight.inc
FPC_EXEC="--live --execute"; [ -n "${FPC_DRY:-}" ] && FPC_EXEC=""
export NOTIFY_NO_TELEGRAM=1
LOG=data/v5_runs/zigzag-fpc-s.log
exec 9>/tmp/fpc-zigzag.lock; flock -n 9 || exit 0
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
fpc_preflight "$LOG" "ZigZag S"
timeout 900 $FPC_PY scripts/v5_zigzag_ftmo.py --config configs/v5_zigzag_fpc_s.json $FPC_EXEC >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
[ "$(wc -l < "$LOG")" -gt 40000 ] && { tail -15000 "$LOG" > "$LOG.tmp"; mv "$LOG.tmp" "$LOG"; }
exit 0
