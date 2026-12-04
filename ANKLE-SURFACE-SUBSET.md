# Bilateral ankle-surface subset

The offline tool checks the original tibia, fibula, talus and calcaneus meshes on both sides at nine fixed-foot stages. It checks all pairs among the eight meshes in both traversal orders. It includes disjoint and intersecting controls.

Download and extract `ct-ankle-atlas.html` from the [pinned CT atlas](https://github.com/AlexBorovinskiy/home-workouts/raw/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas.zip). Use the accompanying `bilateral-articulation.json` for the pose transforms.

```sh
node verify-bilateral-ankle-subset.mjs ct-ankle-atlas.html bilateral-articulation.json > replayed.json
```

The bundle runs offline on Node.js 22+. The source and dependency notices accompany the bundle. SHA256 of the reproduced report is `cf4bd0237c2129d45f9dbd51b6628413bf367691fd5ad702c07a5ef871a1965e`.

These 252 sampled surface pairs cover eight ankle-region bones. The full paired review covers the other leg and pelvic articulation surfaces separately.
