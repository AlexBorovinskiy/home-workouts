# Orthogonal ankle axes on the registered CT meshes

The two contact sheets show each side at donor zero and the four isolated
talocrural and subtalar endpoints. Every column uses the same orthographic
camera within a side. The three directions are front, lateral and inferior.

The yellow line shows the registered talocrural axis and its center. The
green line shows the subtalar axis carried by the exact talus transform.
The archive contains 30 individual renders and a manifest with the world
axis and camera coordinates for each image. These are engineering views
of posed CT meshes. Anatomical axis localization at individual facets
requires a separate reading of the donor slices.
[Native meshes and checked poses](https://github.com/AlexBorovinskiy/home-workouts/raw/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/ct-ankle-atlas.zip)

The rendering source is
[`c5ce675dc7165ab9006c306e9e61fcf2d2ae3a9c`](https://github.com/AlexBorovinskiy/home-workouts/commit/c5ce675dc7165ab9006c306e9e61fcf2d2ae3a9c).
The archive SHA256 is
`2721673af2177e04e6f181dc4cff42b2da8b4a1304e208c48763917407098313`.

## Reproduce the views

From the rendering source checkout, extract the pinned atlas ZIP into
ATLAS and use an empty OUTPUT directory. Install Pillow and DejaVu Sans
for the contact sheets. The capture uses WebGL in Chromium.

```sh
npm install --no-save --no-package-lock playwright@1.51.1
npx playwright install chromium
npx --yes esbuild@0.25.0 qa/ct-ankle-axis-ortho.mjs --bundle --format=iife --minify --outfile=/tmp/ct-ankle-axis-ortho.js
node qa/render-ct-ankle-axis-views.mjs ATLAS /tmp/ct-ankle-axis-ortho.js OUTPUT
cp ATLAS/CT-SOURCE.txt OUTPUT/
python qa/assemble-ct-ankle-axis-views.py OUTPUT
```
