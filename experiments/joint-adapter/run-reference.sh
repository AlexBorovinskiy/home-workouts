#!/usr/bin/env bash
# Execute the pinned historical benchmark without changing the wrapped mechanism.
set -euo pipefail
cd "$(dirname "$0")"
source=.inputs/claude/experiments/ankle-recalibration
destination=.inputs/reference-replay
mkdir -p "$destination"
cp -a --reflink=auto "$source/." "$destination/"
(
  cd "$destination"
  unset ANKLE_DATA SYMPLANE
  export OPENBLAS_NUM_THREADS=1 SYM_MODE=pure SYM_FRAME=1
  python3 analysis/build_sym.py
  python3 -u analysis/symmetric_check.py
)
