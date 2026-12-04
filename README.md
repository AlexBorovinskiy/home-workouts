# Offline CT ankle surface-intersection replay

Extract the [pinned CT atlas ZIP](https://github.com/AlexBorovinskiy/home-workouts/raw/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas.zip) and this QA package. Run the following command with Node.js 22 or later from the unpacked QA folder.

```sh
node verify-ct-ankle-atlas-collisions.mjs /path/to/ct-ankle-atlas.html check.json
```

The standalone script bundles the pinned Three.js and three-mesh-bvh dependencies. It verifies the HTML and eight position buffers by SHA256, validates every rigid pose matrix, builds fresh BVHs, and tests the six mesh pairs in both direction orders. The computed results are compared with the embedded flags after the casts. The controls include separated and intersecting boxes and a rejected reflection.

The observed result is zero surface intersections and zero flag differences across 532 isolated poses, 3192 geometric pair tests and 6384 directed casts. The grids contain samples every 0.25°. Coordinates use metres with +X anterior, +Y superior and +Z anatomical right. The results describe isolated sampled poses on these CT meshes. Load-bearing contact, intermediate poses and physiological ranges require separate evaluation. [Verifier source](https://github.com/AlexBorovinskiy/home-workouts/blob/b66082ab0dbd15e75741b0f082a4c29ee06c1c74/qa/verify-ct-ankle-atlas-collisions.mjs)
