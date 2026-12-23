#!/bin/bash
# Double-click to watch your virtual accounts while the market is open.
# It looks again every minute and stops at the close. It reads prices only: it can't place an order.
cd "$(dirname "$0")/.." || exit 1
export PYTHONPATH="$PWD/src"     # works even if iCloud hides the package's link file (see README.md)
if ! uv run quant paper show --live > /dev/null 2>&1; then
  echo "Fetching the finished days first. This takes about a minute."
  uv run quant data update && uv run quant paper step --mine
fi
uv run quant paper show --live --every "${1:-60}"
