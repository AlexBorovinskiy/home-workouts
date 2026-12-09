# ENGINE-01C · bilateral calf raise

Base `7213e68e235987e297bc8a2f38be5eeae770ed07`. The v2 commit resolved from the Git history of calf_raise_v2.json is `86a8e460928eb1dd84c17bbb1f86dcbad890d24e`. Use a detached source tree and new output directories. Inputs and generated matrices stay local. Requires Python with NumPy and SciPy, Node and the tools used by Claude's fetch-inputs.sh.

```sh
v2=86a8e460928eb1dd84c17bbb1f86dcbad890d24e
trainer=e6f54d24f8d57eaa9ce92676164a764cab261cfd
git fetch --depth=1 origin "$v2" "$trainer"
git worktree add --detach /tmp/calf-v2 "$v2"
src=/tmp/calf-v2/experiments/ankle-recalibration
fixture=/tmp/calf-fixture.json
git show "$trainer:docs/exercise-technique/bilateral-calf-raise-reference-v01.json" > "$fixture"
(cd "$src" && bash fetch-inputs.sh && python3 analysis/build_sym.py)
node motion-core/solve.mjs --calf-v2 "$src" "$fixture" 5 /tmp/core-calf-5
node motion-core/solve.mjs --calf-v2 "$src" "$fixture" 10 /tmp/core-calf-10
node motion-core/check-calf.mjs "$src" "$fixture" /tmp/core-calf-5 /tmp/core-calf-10
```

Each call runs the v2 high-gear, levelled-forefoot solver on the 161 TRAINER rows. At each positive pitch the solver finds plantarflexion for its sagittal mass-model target, then solves the toe poses. Both runs use the neutral matrices in row zero of the pinned v2 control. The same matrix-delta and common forward kinematics functions as ENGINE-01B reconstruct all 24 output transforms, including v2's aggregate phalanges proxy and five individual toe transforms per side. No whole-body skeleton is exported.

Samples occur at i/40 seconds for i=0..160. Rows 0..9 are stance, 10..149 rise_hold_lower, 150..160 return. Both forefoot landmarks are required throughout. Both heel landmarks are required in stance and return, and free in the middle. The forefoot landmark is the MT1 head centre on the high-gear hinge axis. The heel is Claude's tracked heel point. Each is mapped to its link in the v2 neutral and evaluated on the core output, with mirrored left landmarks. These are displacement proxies. The MT1 hinge centre is above the plantar surface. The test cannot establish pressure, actual ground contact, forces, dynamic balance or clinical validity.

| Output | 5 mm control | 10 mm target |
|---|---:|---:|
| Plantarflexion at peak pitch, degrees | 29.213029 | 28.871613 |
| Peak heel rise, mm | 67.740259 | 67.740259 |
| Maximum required landmark drift, mm | 4.34e-12 | 4.34e-12 |
| Original v2 checks passing | 9/9 | 8/9 |

The changed target misses the original shank-tilt tolerance of 3 degrees relative to the fixture. The peak prescribed pitch remains 30 degrees. The maximum difference between tibial origins on the two cycles is 2.871 mm. Both cycles return exactly to their starting matrices. The maximum absolute matrix coefficient difference against the stored v2 control over both sides and the full baseline cycle is 3.01e-10 (translation coefficients in metres). Removing FR at 2.000 s fails the CLI with exit 1. An offset of −1 mm returns infeasible with exit 2.
