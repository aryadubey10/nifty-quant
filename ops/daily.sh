#!/bin/bash
# The scheduled job: ops/daily.sh morning   or   ops/daily.sh evening
# It reads prices and writes files. It never sends an order.
set -u
cd "$(dirname "$0")/.." || exit 1
if [ -e STOP ]; then echo "The STOP file exists, so nothing was run."; exit 3; fi
if [ -f .env ]; then set -a; . ./.env; set +a; fi
export PYTHONPATH="$PWD/src"     # works even if iCloud hides the package's link file (see README.md)
wait_seconds="${RETRY_SECONDS:-1800}"
for attempt in 1 2 3; do
  uv run quant daily "${1:?morning or evening}"
  code=$?
  # Code 2 means yesterday's official prices are not there yet. Try again at 8:00 and 8:30.
  if [ "$code" -ne 2 ] || [ "$1" = evening ] || [ "$attempt" -eq 3 ]; then exit "$code"; fi
  sleep "$wait_seconds"
done
