#!/bin/bash
# FundingPips 21636283: account-level guard every minute (all bot magics 360660/1/2). See scripts/fp_account_guard.py.
# Also the terminal WATCHDOG (laptop restarts, crashed terminal):
#   rc 4 (bridge down / not logged in / not connected) for 3 consecutive minutes -> restart mt5-terminal.service,
#        at most once per 15 min, Telegram alert. At boot the terminal can start before the desktop session and die
#        while the oneshot unit still reads "active"; this is what brings it back.
#   rc 3 (WRONG ACCOUNT logged in) -> Telegram alert once, NO restart (a restart would resume the same login).
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
export NOTIFY_NO_TELEGRAM=0 MT5_LOGIN=0 MT5_PASSWORD= MT5_SERVER=
PY=.venv/bin/python
LOG=data/v5_runs/fpc-guard.log
WD=data/v5_runs/fpc_watchdog.state      # "<consecutive bad minutes> <last restart epoch> <alerted 0/1>"
exec 9>/tmp/fpc-guard.lock; flock -n 9 || exit 0
echo "== $(date -u +%FT%TZ)" >> "$LOG"
timeout 50 $PY scripts/fp_account_guard.py --enforce --execute >> "$LOG" 2>&1
rc=$?
echo "exit=$rc" >> "$LOG"

read -r bad last alerted < "$WD" 2>/dev/null || { bad=0; last=0; alerted=0; }
now=$(date +%s)
tg() { $PY -c "import sys; sys.path.insert(0,'.'); from scripts.v5_notify import notify; notify(sys.argv[1], sys.argv[2], short=sys.argv[1]+'\n'+sys.argv[2])" "$1" "$2" >> "$LOG" 2>&1; }

if [ $rc -eq 4 ] || [ $rc -eq 124 ]; then
    bad=$((bad + 1))
    if [ $bad -ge 3 ] && [ $((now - last)) -ge 900 ]; then
        echo "WATCHDOG: terminal down ${bad} min -> restarting mt5-terminal.service" >> "$LOG"
        systemctl --user stop mt5-terminal.service >> "$LOG" 2>&1
        systemctl --user reset-failed mt5-terminal.service 2>/dev/null
        systemctl --user start mt5-terminal.service >> "$LOG" 2>&1
        last=$now
        tg "FundingPips 21636283: terminal restarted" "The MT5 terminal/bridge was down or logged out for ${bad} min; the watchdog restarted it. Bots skip until it is back on 21636283."
        alerted=1
    fi
elif [ $rc -eq 3 ]; then
    bad=0
    if [ "$alerted" != "3" ]; then
        tg "FundingPips: WRONG ACCOUNT on the terminal" "The desktop MT5 terminal is not on 21636283. All FundingPips bots are skipping. Log it back in: File > Login to Trade Account."
        alerted=3
    fi
else
    if [ "$alerted" != "0" ] && [ $rc -ne 1 ]; then
        tg "FundingPips 21636283: terminal back" "Terminal on 21636283 and connected; bots resume on their next slot."
    fi
    bad=0; alerted=0
fi
echo "$bad $last $alerted" > "$WD"
[ "$(wc -l < "$LOG")" -gt 60000 ] && { tail -20000 "$LOG" > "$LOG.tmp"; mv "$LOG.tmp" "$LOG"; }
exit 0
