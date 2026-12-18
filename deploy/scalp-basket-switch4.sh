#!/bin/bash
# SCALP BASKET (demo, §3fq) on SWITCH RAW 40082929, bridge 18823, magic 360637: the live gold ML scalper rule
# (LONG ONLY, p crosses 0.60, TP 2A / SL 4A server-side, 240-min exit) on 5-minute bars with one model per symbol,
# on the pre-registered survivors. 2026-12-18 forward audit: BRENT dropped (its backtest edge was the
# 17-18 NY reopen; outside it net -3.5bp) and NO new entries server 23:50-01:10 (rollover fills cost ~10bp). 0.5% of equity at the SL per trade, one position per symbol.
# Every 5 minutes at :25 s. Prereg data/v5_runs/scalp_panel/PREREG.md (+ FORWARD.md).
# Report: for s in XAUEUR BRENT EURUSD USDCAD EURJPY GBPJPY; do $PY scripts/v5_scalp_executor.py --report --tag basket_$s; done
# Disarm: systemctl --user disable --now scalp-basket-switch4.timer (open trades keep server-side TP/SL;
# their 240-minute exit then needs a manual close).
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/scalp-basket-switch4.log
exec 9>/tmp/scalp-basket-switch4.lock
flock -n 9 || { echo "$(date -u +%FT%TZ) previous run still going, skipping" >> "$LOG"; exit 0; }
echo "===== $(date -u +%FT%TZ) =====" >> "$LOG"
for S in XAUEUR EURUSD USDCAD EURJPY GBPJPY; do
  $PY scripts/v5_scalp_executor.py --tf M5 --port 18823 --symbol "$S" --magic 360637 --tag "basket_$S" \
      --risk 0.5 --max-lots 8 --block-server 23:50-01:10 --execute >> "$LOG" 2>&1
  echo "$S exit=$?" >> "$LOG"
done
if [ "$(wc -l < "$LOG")" -gt 60000 ]; then tail -20000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
