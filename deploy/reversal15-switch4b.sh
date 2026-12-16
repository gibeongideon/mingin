#!/bin/bash
# NY-15:00 REVERSAL forward test (§3ft, docs/REVERSAL15.md) on SWITCH 40082929 (raw), bridge 18823, XAUUSD, magic 360643.
# At NY 16:00 fade the closed 15:00 H1 bar; exit NY 16:30 (ARM B); 2-ATR safety stop sized to 0.5% of equity; skip if spread > 1bp.
# Every minute at :05 s. Trades: data/v5_runs/reversal15/trades_switch4b.csv
# Disarm: systemctl --user disable --now reversal15-switch4b.timer (an open trade keeps its server-side safety stop
# but then needs a manual close before NY 17:00).
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/reversal15-switch4b.log
touch "$LOG"
exec 9>/tmp/reversal15-switch4b.wrap.lock
flock -n 9 || exit 0
# quiet outside NY 15:55-17:05 (server 22:55-00:05): only log runs that can act
$PY scripts/v5_reversal15_executor.py --port 18823 --symbol XAUUSD --magic 360643 --risk 0.5 --tag switch4b --exit-hm 16:30 --execute "$@" > /tmp/rev15-switch4b.out 2>&1
rc=$?
grep -q "outside entry window" /tmp/rev15-switch4b.out || { echo "===== $(date -u +%FT%TZ) rc=$rc" >> "$LOG"; cat /tmp/rev15-switch4b.out >> "$LOG"; }
if [ "$(wc -l < "$LOG" 2>/dev/null || echo 0)" -gt 20000 ]; then tail -5000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
