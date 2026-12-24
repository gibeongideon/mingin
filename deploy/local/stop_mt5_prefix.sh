#!/bin/bash
# Stop ONLY the MT5 terminal + bridge belonging to one Wine prefix (default ~/.mt5).
# Replaces `pkill -f terminal64.exe`, which also killed the FundingPips terminal (~/.mt5fp).
PFX="${1:-$HOME/.mt5}"
for p in $(pgrep -f "terminal64.exe|SlaveService|explorer.exe"); do
    tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -qx "WINEPREFIX=$PFX" && kill "$p"
done
sleep 2; WINEPREFIX="$PFX" wineserver -k 2>/dev/null || true
