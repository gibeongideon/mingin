# Sourced by every FundingPips wrapper. Skips the bot unless the desktop terminal (18812) is logged into
# 21636283 and the account guard has no active flag (day_lock / halt / complete).
FPC_PY=/home/rock/Desktop/2026_Projects/Trader36/MT5/.venv/bin/python
fpc_preflight() {   # $1 = log file
    $FPC_PY scripts/fp_account_guard.py --check >> "$1" 2>&1
    local rc=$?
    if [ $rc -ne 0 ]; then echo "$(date -u +%FT%TZ) preflight rc=$rc -> skip" >> "$1"; exit 0; fi
}
# FPC_DRY=1 in the environment = dry run (no orders). Set per bot below the source line.
