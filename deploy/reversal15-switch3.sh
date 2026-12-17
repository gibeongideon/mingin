#!/bin/bash
# NY-15:00 REVERSAL ARM B (exit NY 16:30) on SWITCH 40082928 (classic, `s` suffix), bridge 18822, XAUUSDs, magic 360645.
# Third leg of the funded-portfolio account: XAU+BTC book (360629) + NAS100 ORB (360632) + this (§3fx/§3fu).
# At NY 16:00 fade the closed 15:00 H1 bar; FIXED 0.86 lot (backtest size, §3fx 100K sim), 2-ATR safety stop capped at 4% of equity; skip if spread > 1bp
# (classic XAUUSDs at 16:00: median 0.76bp, p99 0.91bp). Timer fires ONLY NY 15:55-17:05 (+18:05-18:15 catch-up).
# Trades: data/v5_runs/reversal15/trades_switch3b.csv
# Disarm: systemctl --user disable --now reversal15-switch3.timer (an open trade keeps its server-side safety stop).
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/reversal15-switch3b.log
touch "$LOG"
exec 9>/tmp/reversal15-switch3b.wrap.lock
flock -n 9 || exit 0
$PY scripts/v5_reversal15_executor.py --port 18822 --symbol XAUUSDs --magic 360645 --lots 0.86 --max-risk 4 --tag switch3b --exit-hm 16:30 --comment rev15B3 --execute "$@" > /tmp/rev15-switch3b.out 2>&1
rc=$?
grep -q "outside entry window" /tmp/rev15-switch3b.out || { echo "===== $(date -u +%FT%TZ) rc=$rc" >> "$LOG"; cat /tmp/rev15-switch3b.out >> "$LOG"; }
if [ "$(wc -l < "$LOG" 2>/dev/null || echo 0)" -gt 20000 ]; then tail -5000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
