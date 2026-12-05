#!/usr/bin/env bash
# Stage immutable originals outside the committed experiment and run Claude's verifier.
set -euo pipefail
cd "$(dirname "$0")"
root=$(git rev-parse --show-toplevel)
experiment=$PWD
baseline=06ababdf2422a8d177bdf0bd4c829d3841e59604
claude=87989c59a0b44d2ce71337f7402fc110ad10aa03
data=b1b581763ff0e81d5fd57ceab7972d336b751d5d
for revision in "$baseline" "$claude" "$data"; do
  git cat-file -e "$revision^{commit}" 2>/dev/null || git fetch --no-tags --depth=1 origin "$revision"
done
mkdir -p .inputs/{baseline,claude}
git -C "$root" archive "$baseline" qa/ct-ankle-motion.mjs opensim-lab/vendor/three-anatomy.mjs |
  tar -x -C .inputs/baseline
git -C "$root" archive "$claude" experiments/ankle-recalibration | tar -x -C .inputs/claude
sha256sum --check pinned-source.sha256
claude_root=.inputs/claude/experiments/ankle-recalibration
(cd "$claude_root" && bash fetch-inputs.sh)
printf '%s\n' \
  "99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc  $claude_root/data/ct-hip.json" \
  "7fcacc9b0aaebb137390912db7d271d368662bdd2ac13ab1d29abe5ecab42406  $claude_root/data/ct-knee.json" |
  sha256sum --check
(cd "$claude_root/data/foot" && sha256sum --check "$experiment/pinned-mesh-files.sha256")
