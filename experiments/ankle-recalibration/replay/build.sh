#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
  printf 'Usage: bash replay/build.sh OUTPUT_DIRECTORY\n' >&2
  exit 2
fi

mkdir -p "$1"
output=$(cd "$1" && pwd)
cd "$(dirname "$0")/.."
repo=$(git rev-parse --show-toplevel)
vendor="$repo/opensim-lab/vendor"

ANKLE_DATA="$PWD/data" ./fetch-inputs.sh
ANKLE_DATA="$PWD/data" SYM_MODE=pure SYM_FRAME=1 python3 analysis/build_sym.py
r3=01717f7f568d9c03990b8d25de9eb3b5b095019c
git cat-file -e "$r3^{commit}" 2>/dev/null || git fetch --no-tags --depth=1 origin "$r3"
git show "$r3:experiments/ankle-recalibration/results/squat_frames_v5d_r3.json" > data/squat_frames_v5d_r3.json
OPENBLAS_NUM_THREADS=1 python3 replay/export_r3.py data/squat_frames_v5d_r3.json "$output"

npm_cache=$(mktemp -d)
trap 'rm -rf -- "$npm_cache"' EXIT
npm_config_cache="$npm_cache" npx --yes --package esbuild@0.25.0 esbuild "$vendor/three-anatomy.mjs" \
  --bundle --format=iife --global-name=THREE --minify --outfile="$output/three-offline.js"
cp replay/index.html replay/viewer.js "$vendor/THREE-MIT-LICENSE.txt" "$output/"
