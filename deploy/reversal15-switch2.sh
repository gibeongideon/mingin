#!/bin/bash
# NY-15:00 REVERSAL ARM B (exit NY 16:30) on SWITCH 40082926 (RAW, no suffix), bridge 18821, XAUUSD, magic 360652.
# Leg of the curated account: book (360650) + NAS100 ORB (360651) + ZigZag S (360636) + scalper (360634) + this (§3fx/§3fu).
# At NY 16:00 fade the closed 15:00 H1 bar; FIXED 0.86 lot (backtest size, §3fx 100K sim), 2-ATR safety stop capped at 4% of equity; skip if spread > 1bp
# (raw XAUUSD at 16:00: ~0.36bp + $7/lot commission). Timer fires ONLY NY 15:55-17:05 (+18:05-18:15 catch-up).
# Trades: data/v5_runs/reversal15/trades_switch2b.csv
# Disarm: systemctl --user disable --now reversal15-switch2.timer (an open trade keeps its server-side safety stop).
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/reversal15-switch2b.log
touch "$LOG"
exec 9>/tmp/reversal15-switch2b.wrap.lock
flock -n 9 || exit 0
$PY scripts/v5_reversal15_executor.py --port 18821 --symbol XAUUSD --magic 360652 --lots 0.86 --max-risk 4 --tag switch2b --exit-hm 16:30 --comment rev15B2 --execute "$@" > /tmp/rev15-switch2b.out 2>&1
rc=$?
grep -q "outside entry window" /tmp/rev15-switch2b.out || { echo "===== $(date -u +%FT%TZ) rc=$rc" >> "$LOG"; cat /tmp/rev15-switch2b.out >> "$LOG"; }
if [ "$(wc -l < "$LOG" 2>/dev/null || echo 0)" -gt 20000 ]; then tail -5000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
