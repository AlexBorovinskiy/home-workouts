#!/usr/bin/env bash
# Extract the pinned CT inputs from this repository's history into ./data and verify them.
# Usage: run from experiments/ankle-recalibration/ inside a full clone (git fetch origin if a commit is missing).
set -euo pipefail
mkdir -p data
for c in 89238d8e1c87b0c94fe23db3c7b277b44e0b4265 6309a8e16901ff50dd711ded0eb6657ea7ecd2bf 98ad7a6740a0426716cf8b7e65f95a59229377c3; do
  git cat-file -e "$c^{commit}" 2>/dev/null || git fetch --no-tags --depth=1 origin "$c"
done
git show 89238d8e1c87b0c94fe23db3c7b277b44e0b4265:ct-ankle-atlas.zip > data/atlas.zip
git show 6309a8e16901ff50dd711ded0eb6657ea7ecd2bf:ct-bilateral-axial-track.json > data/axial-track.json
git show 98ad7a6740a0426716cf8b7e65f95a59229377c3:plantar-regions.json > data/plantar.json
( cd data && sha256sum -c - <<'SUMS'
f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba  atlas.zip
461f115e40c6066153e9171d3c9138d8641121de6adcaa41edd646352a89c701  axial-track.json
8348f8fb97852e1669727176a075cc5c9763b12147b9d1112e06378e0b0686ff  plantar.json
SUMS
)
python3 analysis/prepare_data.py
