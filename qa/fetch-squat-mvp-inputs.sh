#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
  printf 'Usage: bash qa/fetch-squat-mvp-inputs.sh INPUT_DIRECTORY\n' >&2
  exit 2
fi
mkdir -p "$1"
cd "$1"
repo='https://raw.githubusercontent.com/AlexBorovinskiy/home-workouts'
experiment='experiments/ankle-recalibration/results'
version=cc7d6f65a1d58d902d168050c1b3f79180124bbf

fetch() {
  local revision="$1" path="$2" destination="$3"
  if ! test -s "$destination"; then
    curl --fail --silent --show-error --location --retry 3 "$repo/$revision/$path" -o "$destination.part"
    mv "$destination.part" "$destination"
  fi
}

fetch "$version" "$experiment/squat_frames_v5d_r5.json" r5.json
fetch "$version" "$experiment/trunk_arms_r5.json" trunk-ARMS.json
fetch 6309a8e16901ff50dd711ded0eb6657ea7ecd2bf ct-bilateral-axial-track.json standing.json
fetch 98ad7a6740a0426716cf8b7e65f95a59229377c3 plantar-regions.json plantar.json
fetch ec3719a19d590fa33bcc8db076a003affad42cda "$experiment/symplane.json" symplane.json
fetch 169b76f07659ab42af49269371012bfa35414e73 ct-hip.zip hip.zip
fetch 504ad08d145f71fc34325f439d035761530cb5f6 bilateral-lumbar-trial.zip lumbar.zip
fetch d7de2e6a5a7c49f88b7e3d2f56f496e25ff2f375 claude-v5d-r3.zip lower.zip

extract() {
  local archive="$1" entry="$2" destination="$3"
  unzip -p "$archive" "$entry" > "$destination.part"
  mv "$destination.part" "$destination"
}
extract hip.zip ct-hip.json ct-hip.json
extract lumbar.zip ct-bilateral-lumbar-track.json lumbar.json
extract lower.zip replay-data.js lower.js
extract lower.zip three-offline.js three-offline.js
extract lower.zip THREE-MIT-LICENSE.txt THREE-MIT-LICENSE.txt
