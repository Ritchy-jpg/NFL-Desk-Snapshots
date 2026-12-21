#!/usr/bin/env bash
# Launch from the repository root. Each run uses its own quote file.
set -euo pipefail
mkdir -p .astra
exec 9>.astra/refresh.lock
flock -n 9 || exit 75
target=$(mktemp -d .astra/scan-XXXXXXXX)
result=0
python polymarket_scanner.py --nfl-only --output-dir "$target" || result=$?
python -m astra.pipeline --poly "$target/polymarket_quotes.csv"
python -m astra.props
python -m astra.report
exit "$result"
