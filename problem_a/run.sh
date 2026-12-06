#!/usr/bin/env bash
# Usage: ./run.sh register_a.csv register_b.csv matches.csv
# Needs only python3 (3.8+), standard library. No internet, no pip.
set -euo pipefail
if [ "$#" -ne 3 ]; then
  echo "usage: $0 register_a.csv register_b.csv matches.csv" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -I "$HERE/src/reconcile.py" "$1" "$2" "$3"
