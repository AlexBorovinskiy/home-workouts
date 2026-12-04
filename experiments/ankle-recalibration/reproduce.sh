#!/usr/bin/env bash
# Full reproduction. QUICK=1 skips the axis-family grid (about 10 min per side) and the optimiser.
set -euo pipefail
cd "$(dirname "$0")"
[ -f data/atlas-data.json ] || ./fetch-inputs.sh
python3 analysis/clinical.py | tee results/clinical.txt
if [ "${QUICK:-0}" != 1 ]; then
  python3 analysis/family.py r & python3 analysis/family.py l & wait
fi
python3 analysis/final.py
python3 analysis/planted.py
python3 analysis/planted2.py
python3 analysis/render2.py
python3 analysis/render_planted.py
node --test module/ct-ankle-anatomical.test.mjs
