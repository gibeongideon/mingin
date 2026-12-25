# Sourced by every FundingPips wrapper. Skips the bot unless the desktop terminal (18812) is logged into
# 21636283 and the account guard has no active flag (day_lock / halt / complete).
FPC_PY=/home/rock/Desktop/2026_Projects/Trader36/MT5/.venv/bin/python
fpc_preflight() {   # $1 = log file, $2 = bot name (Telegram news-skip alert, once per event per bot)
    $FPC_PY scripts/fp_account_guard.py --check --who "${2:-}" >> "$1" 2>&1
    local rc=$?
    if [ $rc -ne 0 ]; then echo "$(date -u +%FT%TZ) preflight rc=$rc -> skip" >> "$1"; exit 0; fi
}
# FPC_DRY=1 in the environment = dry run (no orders). Set per bot below the source line.
# *** NEVER LET A BOT LOG THE TERMINAL IN. *** src/core/mt5_connector.py loads .env (MT5_LOGIN=old FTMO demo + password)
# and passes them to initialize(), which LOGS THE TERMINAL OUT of FundingPips and into that account (happened
# 2026-12-25 02:12 EAT on a dry run). load_dotenv() never overrides variables that already exist, so these win:
export MT5_LOGIN=0 MT5_PASSWORD= MT5_SERVER=
