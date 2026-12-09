# ENGINE-01B — isolated pelvis and bilateral leg probe

From the repository root, prepare the pinned v5d local inputs once. The fetch script verifies the published atlas, track, plantar regions and foot buffers. NumPy, SciPy, Node, Git, Bash and tar are required. Use a fresh path for the detached worktree and each output directory.

```sh
git fetch origin f3a5a607dc7fe99ad9018e5f69f1261878ec3343 e91dccb109bcef1b7f5bbb61a1977845700087db
git worktree add --detach /tmp/engine-v5d-src f3a5a607dc7fe99ad9018e5f69f1261878ec3343
data=/tmp/engine-v5d-src/experiments/ankle-recalibration
(cd "$data" && bash fetch-inputs.sh && OPENBLAS_NUM_THREADS=1 python3 analysis/build_sym.py)
node motion-core/solve.mjs --v5d "$data" 16 /tmp/engine-control
node motion-core/solve.mjs --v5d "$data" 10.3 /tmp/engine-changed
node motion-core/solve.mjs --v5d "$data" -1 /tmp/engine-invalid
# The previous command must exit 2.
python3 motion-core/check-v5d.py /tmp/engine-control /tmp/engine-changed /tmp/engine-invalid
```

The numeric input specifies the additional knee flexion after the coupled phase (degrees, 1–16 for this probe). Both profiles run the original v5d optimizer in private temporary directories. The 32 free-trunk steps divide the requested excursion. At each angle the upstream least-squares problem solves tibial rotation and trunk pitch for hip width and sagittal balance. The pelvis rhythm uses the fresh leg and arm-balance solutions. Only timing, mesh IDs and row-zero transforms enter from the MVP-11 control archive. All poses use that control's neutral and sample clock, including its bottom hold. The changed run uses the same clock to isolate the spatial effect. For each link the adapter computes the local matrix delta as `inverse(W_parent) × W_child × inverse(B)`. The core validates each near-rigid delta and evaluates `W_parent × delta × B` through its common forward-kinematics traversal. Keeping the measured matrix coefficients preserves the precision of the pinned bind frames during this round trip. The same traversal handles all 43 links, including moving links and supports.

The exported chain covers the pelvis root and 21 links per leg. The thorax and arms participate in the balance calculation only. Planted links are the five metatarsals and five toe links on each side. The signed minimum gap from v5d covers the foot pairs sampled by that solver. Other mesh pairs, forces, friction, tissue compression and continuous-time contacts are outside this measurement. Keep input data and generated world samples local. Source and scalar results suffice for review.
