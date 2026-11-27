#!/usr/bin/env bash
set -uo pipefail
BH_TRANSPORT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python3 -m unittest discover -s "$BH_TRANSPORT_DIR" -p test_range_transport.py -v
BH_STATUS=$?
printf '\nRange-transport qualification exited with status %s.\n' "$BH_STATUS"
if [[ -t 0 ]]; then read -r -p 'Press Enter after reviewing the results...' BH_ACK || true; fi
exit "$BH_STATUS"
