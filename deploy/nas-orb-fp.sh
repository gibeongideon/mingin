#!/bin/bash
# NAS100 ORB sleeve (day-trader-skill survivor OR60_atr1_EOD_v0, V5_FINDINGS §3fd) on FUNDINGPIPS-TRIAL 40000521513
# added 2026-12-18 (user: add the best ZigZag and NAS ORB): bridge 18816, magic 360648, NDX100 (contract 20), FundingPips plan sizing 0.20% risk, notional cap 2.5x.
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1   # problems -> email; trades reach the phone via trade-events-fp
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/nas-orb-fp.log
mkdir -p data/v5_runs
exec 9>/tmp/nas-orb-fp.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
$PY scripts/v5_nas_orb_executor.py --port 18816 --symbol NDX100 --magic 360648 --tag fp --risk 0.002 --max-notional-x 2.5 --execute >> "$LOG" 2>&1
echo "exit=$?" >> "$LOG"
if [ "$(wc -l < "$LOG")" -gt 40000 ]; then tail -15000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
