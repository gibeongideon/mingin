#!/bin/bash
# Run "$@" holding one of N ZigZag slots (2026-12-21). One global lock serialised 8 hourly runs of 5-7 min each
# under load, so the last ones hit the 25-min wait and skipped the hour. N=2 keeps peak RAM ~520 MB (was 1.95 GB
# with all 8 at once) and clears the queue in ~25 min. Gives up after 50 min (exit 98).
N=${ZZ_SLOTS:-2}
deadline=$((SECONDS + 3000))
while [ $SECONDS -lt $deadline ]; do
  for s in $(seq 1 "$N"); do
    flock -n -E 99 "/tmp/zigzag-slot-$s.lock" "$@"; rc=$?
    [ $rc -ne 99 ] && exit $rc
  done
  sleep 5
done
echo "zz_slot: no free ZigZag slot after 50 min - run skipped" >&2
exit 98
