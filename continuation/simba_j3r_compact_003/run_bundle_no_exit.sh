#!/usr/bin/env bash
set -uo pipefail
BH_J3R_STAGE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BH_J3R_PYTHON="${BH_J3R_PYTHON:-/home/satal/.venvs/bh-j3r-custody/bin/python}"
timeout --signal=TERM --kill-after=10s 600s "$BH_J3R_PYTHON" -B "$BH_J3R_STAGE/j3r_bundle.py" "$@"
BH_J3R_STATUS=$?
printf '\nJ3R bundle finished with status %s.\n' "$BH_J3R_STATUS"
if [[ -t 0 ]]; then
  read -r -p 'Press Enter when you have reviewed the output...' BH_J3R_ACK || true
fi
exit "$BH_J3R_STATUS"
