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
