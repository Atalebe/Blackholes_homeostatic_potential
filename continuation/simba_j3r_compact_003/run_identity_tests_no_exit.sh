#!/usr/bin/env bash
set -uo pipefail
BH_ORACLE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python3 "$BH_ORACLE_DIR/test_identity_oracle.py"
BH_TEST_RESULT=$?
printf '\nIdentity oracle qualification finished with status %s.\n' "$BH_TEST_RESULT"
if [[ -t 0 ]]; then
  read -r -p 'Press Enter after reviewing the test output...' BH_ACK || true
fi
exit "$BH_TEST_RESULT"
