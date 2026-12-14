#!/usr/bin/env bash
# Run the test suite under MMB4L, building the interpreter first if needed.
#
#   scripts/test.sh                       everything
#   scripts/test.sh TestWorkflow          one class (or Class.test_name)
#   SOAK_SECONDS=120 SOAK_SEEDS=5 scripts/test.sh TestSoak
#
# Set MMBASIC to use an interpreter built elsewhere.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
if [ -z "${MMBASIC:-}" ]; then
  "$ROOT/scripts/build-interpreter.sh"
  export MMBASIC=$ROOT/.cache/mmb4l/build/mmbasic
fi
cd "$ROOT/tests"
if [ $# -eq 0 ]; then
  exec python3 -m unittest discover -v
else
  exec python3 -m unittest -v "${@/#/test_game.}"
fi
