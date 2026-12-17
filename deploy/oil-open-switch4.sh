#!/bin/bash
# OIL OPEN FADE forward test (§3fu round 4, docs/REVERSAL15.md §5d) on SWITCH 40082929 (raw), bridge 18823, WTI, magic 360644.
# Fade the 08:00-09:00 NY move at EXACTLY 09:00:00 NY (a run starting <=90 s early prepares then sleeps to the second),
# exit 09:30 NY. 2-ATR(H1) safety stop sized to 0.5% of equity; skip if spread > 4bp or the newest tick is > 10 s old.
# Every minute at :20 s, Mon-Fri. Trades: data/v5_runs/reversal15/trades_oil4.csv (entry delay + slippage logged).
# Disarm: systemctl --user disable --now oil-open-switch4.timer (an open trade keeps its server-side stop;
# close it by hand before ~10:00 NY if the bot is off).
set -uo pipefail
cd /home/trader/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=1
PY=/home/trader/miniconda3/envs/envmt5/bin/python
LOG=data/v5_runs/oil-open-switch4.log
touch "$LOG"
exec 9>/tmp/oil-open-switch4.wrap.lock
flock -n 9 || exit 0
$PY scripts/v5_reversal15_executor.py --port 18823 --symbol WTI --magic 360644 --tag oil4 --comment oil09 \
    --sig-hm 08:00 --entry-hm 09:00 --exit-hm 09:30 --max-spread-bp 4 --risk 0.5 --execute "$@" > /tmp/oil-open-switch4.out 2>&1
rc=$?
grep -q "outside entry window" /tmp/oil-open-switch4.out || { echo "===== $(date -u +%FT%TZ) rc=$rc" >> "$LOG"; cat /tmp/oil-open-switch4.out >> "$LOG"; }
if [ "$(wc -l < "$LOG")" -gt 20000 ]; then tail -5000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"; fi
