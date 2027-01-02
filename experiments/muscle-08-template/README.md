# MUSCLE-08: anatomical template muscles fitted to the donor skeleton

Owner feedback on 2027-01-02: MUSCLE-07 muscles were built from fibre lines plus a union of balls. That construction
produced lumps, tongues, a short pectoralis major and a deltoid without its distal half. This experiment changes
the approach: the **shape** now comes from a modelled anatomical template, and the project's exact checks stay as the
**acceptance** step.

Template: **BodyParts3D 4.0**.
Attribution: *BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International.*
License page: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html (updated 2025-02-27).
Inputs downloaded 2027-01-02 from https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/ (not committed):
- `isa_BP3D_4.0_obj_99.zip`, sha256 ac7d9ab0b3d75b4c75445f0f39e3782f309bbb321d2191f449773107ae504793
- `partof_BP3D_4.0_obj_99.zip`, sha256 1fba9424c85fafa28ccebf939fd4a6b36cce216f51ae5936f790b0419cccee11

The fitted output is derived from the donor skeleton, so it is **PRIVATE**. No fitted geometry is committed.

## Pipeline
1. `bp3d_io.py` loads the OBJ files. The template frame is LPS in mm; the project frame is +x anterior, +y superior,
   +z right, in metres (a pure rotation). Exact duplicate vertices are welded: the raw OBJ files are split at polygon
   groups, and after welding the muscles are closed 2-manifolds.
2. `fit_template.py`:
   - global similarity from the paired bone centroids;
   - per-bone similarity ICP, matching donor points to template points and trimming to 90 %, so a partial donor bone
     (the humerus with no CT elbow) still fits. Median donor-to-template distance: 1.6–2.6 mm for vertebrae, ribs and
     scapula, 3.4 mm for clavicle and sternum, 4.4 mm for humerus;
   - each muscle is warped by an inverse-distance (p = 3) blend of the similarity transforms of **its own attachment
     bones only** (per-muscle list in `ATT`). A belly vertex therefore interpolates between the origin and insertion
     transforms, which handles the difference in arm pose;
   - a Gaussian-interpolated residual from the template bone surface to the donor bone surface is added.
3. `surface_pipeline.py`:
   - midpoint subdivision (at most 2 levels);
   - `push_out` from donor bone (voxel SDF), except the intercostals, which lie between ribs inside the dilated
     occupancy;
   - `clean_mesh`.
4. `export_usdz_v2.py`: donor bones come from the STL triangles (smooth), meshes get vertex normals, muscles are
   decimated by vertex clustering.

## Status (v6.0 pilot)
- 94 template muscle objects (47 per side), from the pectoralis group, deltoid, trapezius, serratus, rotator cuff,
  rhomboids and levator down to the neck, erector/semispinalis, arm and intercostals.
  **Latissimus dorsi is not in BodyParts3D**; the MUSCLE-07 lat is kept.
- Not yet done:
  - exact checks and the topology gate on the fitted surfaces;
  - about 23k faces (about 2 %) reversed their normal in `push_out`;
  - muscle-muscle overlap;
  - tendon/aponeurosis materials and fibre texture.
- The template is a muscular male. Pectoralis and deltoid volumes are above the population MRI means, and the
  pectoralis stands well in front of the ribs.

## v6.1 (2027-01-02): deformation without folding
- The topology gate on v6.0 showed 93 of 96 objects INVALID, with 106,683 strict self-crossings. The cause was my
  processing, not the template. Raw template → after the per-vertex warp: pectoralis sternocostal 8 → 78, intercostales
  151 → 9,180. The two faces of a thin sheet received different bone weights. Vertex-wise `push_out` then added more
  (pectoralis → 1,797).
- `fit_template.warp_field`: the same deformation is evaluated on a 5 mm grid, the displacement is smoothed with a
  Gaussian (σ = 1.2 cells), det(I + ∇D) is reported per muscle, and the field is interpolated trilinearly. After this
  warp: pectoralis 10, intercostales 179 (template 8 and 151).
- `push_field.py`: bone clearance as a smooth field (normalized Gaussian convolution of the required push, 8 rounds)
  instead of per-vertex moves. Intercostals are not pushed.
- v6.1: 96 objects in total; strict self-crossings 3,981; gate 23 VALID / 73 INVALID (T5 on 73 objects,
  T6 orientation-vs-depth on 18). Still inside the voxel bone (dilated superset) after clearance: 1,682 vertices.
  Lowest det J: −0.137 (R longissimus thoracis), −0.133/−0.123 (R intercostals). Exact STL checks not run yet.

## v6.2 (2027-01-02)
- `warp_field` is smoothed more (σ 1.2 → 2 → 3 → 4.5 cells) until det J > 0.05 on the grid. Every object now has min
  det J ≥ 0.055 (v6.1 had −0.137).
- `push_field`: each round is scaled down until det(I + ∇D) ≥ 0.5 on the grid (orientation-preserving rounds,
  σ 1.8, 10 rounds).
- Intercostals: solid from z-scanline parity of the closed template (`solid_remesh.py`, 1.2 mm), minus donor bone,
  then marching cubes. Before this step they overlapped the donor ribs (about 48k vertices inside bone).
- `tendon_map.py` (a local-thickness heuristic for a tendon material) was tried and **rejected by visual check**: the
  white patches were scattered and not anatomical. It is not used.
- v6.2 author static checks (96 objects, 1,748,856 edges, 580,836 vertices):
  - strict self-crossings: 2,630. 1,991 of them are in 44 objects whose raw template already self-crosses; 639
    (21 objects) were introduced by processing. Gate: 31 VALID / 65 INVALID (T5 on 65, T6 on 18);
  - muscle vertices in bone: 333 (max 5.6 mm, at SCM and trapezius attachments); 0 UNKNOWN;
  - muscle edges through bone: 3,143 strict / 0 boundary-only;
  - bone edges through muscle faces: 24,552 strict / 0 boundary-only, out of 18,442,878;
  - bone vertices inside VALID muscles: 37,337 (R infraspinatus alone 14,420: the donor scapular blade passes
    through the fitted muscle), 0 UNKNOWN.
  The reverse direction shows that the fit around thin bone (scapular blade, acromion) is wrong. This is the next
  target.
