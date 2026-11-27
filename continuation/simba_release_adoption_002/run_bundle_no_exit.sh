#!/usr/bin/env bash
# Keep an interactive terminal open after success or failure.
set -uo pipefail
BH_STAGE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python3 "$BH_STAGE_DIR/run_bundle.py" "$@"
BH_RESULT=$?
printf '\nBlack-hole release-adoption bundle finished with status %s.\n' "$BH_RESULT"
if [[ -t 0 ]]; then
  read -r -p 'Press Enter when you have reviewed the output...' BH_ACK || true
fi
exit "$BH_RESULT"
