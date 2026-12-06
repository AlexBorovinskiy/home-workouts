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
OPENBLAS_NUM_THREADS=1 python3 replay/export.py "$output"

npm_cache=$(mktemp -d)
trap 'rm -rf -- "$npm_cache"' EXIT
npm_config_cache="$npm_cache" npx --yes --package esbuild@0.25.0 esbuild "$vendor/three-anatomy.mjs" \
  --bundle --format=iife --global-name=THREE --minify --outfile="$output/three-offline.js"
cp replay/index.html replay/viewer.js "$vendor/THREE-MIT-LICENSE.txt" "$output/"
