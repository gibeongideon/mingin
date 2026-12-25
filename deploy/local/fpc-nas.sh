#!/bin/bash
# FundingPips 21636283: NAS100 ORB (OR60_atr1_EOD_v0, §3fd), NDX100 contract 20, magic 360661,
# 0.19% risk (account dial 7.0%, equal risk with the book inside 3/4), notional cap 2.5x (indices 1:5 with Swing/Swap-free).
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
source deploy/local/fpc-preflight.inc
FPC_EXEC="--execute"; [ -n "${FPC_DRY:-}" ] && FPC_EXEC=""
export NOTIFY_NO_TELEGRAM=1
LOG=data/v5_runs/nas-orb-fpc.log
exec 9>/tmp/fpc-nas.lock; flock -n 9 || exit 0
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
fpc_preflight "$LOG" "NAS100 ORB"
$FPC_PY scripts/v5_nas_orb_executor.py --port 18812 --symbol NDX100 --magic 360661 --tag fpc \
    --risk 0.0019 --max-notional-x 2.5 $FPC_EXEC >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
[ "$(wc -l < "$LOG")" -gt 40000 ] && { tail -15000 "$LOG" > "$LOG.tmp"; mv "$LOG.tmp" "$LOG"; }
exit 0
