#!/bin/bash
# Detached finisher for the day-trader-skill phase: waits for the two downloads, fetches PTR-only tickers,
# runs Family D1 and the corrected Family B1. Log: data/v5_runs/dts/finish.log
cd /home/rock/Desktop/2026_Projects/Trader36/MT5 || exit 1
LOG=data/v5_runs/dts/finish.log
PY=.venv/bin/python
echo "===== start $(date)" >> "$LOG"
while pgrep -f "fetch_daily_free.py|fetch_house_ptr.py" >/dev/null; do sleep 30; done
echo "downloads done $(date)" >> "$LOG"
tail -2 data/v5_runs/dts/fetch_daily.log >> "$LOG"; grep -E "^20[0-9]{2}:" data/v5_runs/dts/fetch_ptr.log >> "$LOG"
EXTRA=$($PY - <<'PY'
import sys; sys.path.insert(0, ".")
from pathlib import Path
from scripts.dts_family_d import events
cols = {p.stem for p in Path("data/daily_free").glob("*.parquet")}
_, cov = events(cols)
print(" ".join(cov["missing"]))
PY
)
echo "fetching $(echo $EXTRA | wc -w) PTR-only tickers $(date)" >> "$LOG"
$PY scripts/fetch_daily_free.py $EXTRA > data/v5_runs/dts/fetch_daily_extra.log 2>&1
tail -1 data/v5_runs/dts/fetch_daily_extra.log >> "$LOG"
echo "D1 $(date)" >> "$LOG"
$PY scripts/dts_family_d.py >> "$LOG" 2>&1
echo "B1 (corrected daily data) $(date)" >> "$LOG"
$PY scripts/dts_family_b.py > data/v5_runs/dts/family_b/b1_run.log 2>&1
tail -40 data/v5_runs/dts/family_b/b1_run.log >> "$LOG"
echo "===== ALL DONE $(date)" >> "$LOG"
