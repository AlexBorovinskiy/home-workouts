#!/bin/sh
# Run only inside an authorized home-workouts clone.
set -eu
cd "$(dirname "$0")"
command -v git >/dev/null || { echo "GIT_MISSING" >&2; exit 10; }
py=${SOL_PYTHON:-python3}
command -v "$py" >/dev/null || { echo "PYTHON_MISSING" >&2; exit 11; }
"$py" -EB -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null ||
    { echo "PYTHON_UNUSABLE (need Python 3.8+)" >&2; exit 11; }
export GIT_TERMINAL_PROMPT=0 GIT_NO_REPLACE_OBJECTS=1 GIT_NO_LAZY_FETCH=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
exec "$py" -EB access.py "$@"
