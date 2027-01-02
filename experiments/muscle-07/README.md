# MUSCLE-07: volumetric layered display muscles (above the pelvis)

Each muscle = union of balls of radius r(u, v) around its fibre sheet (origin -> insertion rows from MUSCLE-06), on a
2 mm voxel grid. Before rasterising, the sheet is moved along the gradient of the signed distance to everything already
occupied (bones + muscles built earlier) until its distance equals r: the inner face lies on the bone or on the deeper
muscle, the outer face 2r away. The voxels are carved by the bones and all earlier muscles, meshed by marching cubes and
Taubin-smoothed. Build order: intercostal layer (closing of the rib cage), paravertebral columns (+ closing of the bands
into one group mass), rotator cuff / scalenes, serratus / pectoralis minor / rhomboids / levator / splenius, then
latissimus, deltoid, pectoralis major, trapezius, sternocleidomastoid.

Thickness (vol_muscles.THICKNESS): published ultrasound belly thickness where available (source in the table), else
flagged provisional. calibrate.py scales the belly thickness of the muscles with MRI volume data (Holzbaur et al. 2007,
J Biomech 40:742) toward the mean volume, capped at the ultrasound mean + 2 SD. Shapes are display approximations;
attachments stay not_confirmed; no force, activation or clinical claims.

Donor data are private: run with BONEHUB_DIR, VHM_MANIFEST and OUT_DIR outside the repository; nothing here writes
meshes into the repo.

    OUT_DIR=/private/out BONEHUB_DIR=... VHM_MANIFEST=... python3 calibrate.py 4      # build + volume calibration
    TOVR=$OUT_DIR/tovr.json OUT=$OUT_DIR/final_LR.pkl python3 run_volumetric.py LR  # final build
    python3 check_volumes.py ; python3 export_usdz.py $OUT_DIR/final_LR.pkl $OUT_DIR/preview.usdz 0.003

## v5.8 (2027-01-01)

- Exact union of balls: per-ball clipped box, squared-distance test. `test_vol_muscles.py` has a counterexample for the
  nearest-centre rule and an exhaustive comparison (XOR = 0). In v5.7 the nearest-centre rule missed 1.69 % of the union
  voxels (worst case: supraspinatus R, 15.9 %).
- Fleshy-origin radius profile (`fleshy_o=True`) for the cuff, deltoid, pectoralis major/minor and serratus: full belly
  radius from the origin, with a taper only toward the insertion tendon.
- Superficial sheets (lat, trapezius, pectoralis major, deltoid, serratus) sit on an outer envelope, i.e. a ball closing
  of the occupied set. The ball is 30 mm for lat and 12 mm for the others. Closing only adds voxels, so the envelope never
  lies inside bone, and carving stays exact. After the carve, a 3-voxel closing removes through-holes.
- Attachment ends: over the first and last 12 % of the fibre parameter, the offset blends toward the signed distance of
  bone alone (not bone + muscles already built). Maximum end shift per muscle, median 9.0 → 4.0 mm; overall maximum 44.5 → 19.5 mm.
- `push_out`: mesh vertices that smoothing pulled into bone are moved back out to 0.5 mm along the voxel bone SDF. The
  v5.8 build moved 61,010 vertices. Voxel SDF >1 mm: 2.16 % → 0 % of vertices. This check uses the same voxel field, so
  it is NOT an exact STL clearance test.
- Paravertebral group: shown as one smoothed display mesh. The per-band meshes stay in the pickle, flagged `hidden`.
- Deltoid: T = 11.9 mm (Kim 2016, a local anterolateral value). It is excluded from volume calibration because no
  validated whole-muscle thickness exists.
- `thickness_calibrated_v58.json`: calibrated thicknesses (mm) only, no geometry. Values for the cuff and lat come from
  log-interpolation toward the Holzbaur 2007 means.

## v5.9 (2027-01-02)

- `push_out(..., f=faces)`: the displacement is spread over the mesh by Laplace diffusion with pushed vertices pinned
  (12 iterations). Then up to 6 untangle rounds: vertices of faces whose normal reversed move to their neighbour
  average and are pushed out again. Measured on the same pre-push meshes: faces with reversed normals 216 (vertex-only)
  → 74 (spreading) → 14 (spreading + untangle); 58,302 vertices moved. Lead #8290957536 reported 32 flips on
  decimated meshes.
- Paravertebral display mesh: sigma 1.4, 30 Taubin iterations (was 1.8 / 40).
- `check_exact_vertices.py`: exact STL ray parity (`real_bones._mesh_parity`, UNKNOWN reported) for every visible
  mesh vertex against every bone, with depth given by `surface_dist`. Controls pass: 500 bone facet points moved 1 mm
  inward are all inside, the same points moved 1 mm outward are all outside (scapula, T7, humerus).
- `check_exact_edges.py`: exact segment/triangle test (`_segs_cross`, strict vs boundary) for every visible mesh edge.
  The prefilter is an exact superset: edge midpoint within half the edge length plus the largest triangle centroid
  radius. An earlier 3 mm endpoint prefilter was NOT a superset for edges longer than 6 mm and has been replaced.
- Static, full resolution, v5.9: 488,210 vertices, 0 inside bone, 0 UNKNOWN. 1,464,564 edges, **24 strict
  crossings** (L paravertebral display 20, R 3, R latissimus 1) and 0 boundary-only. These are process tips passing
  through the smoothed display surface. Two repairs were tried and rejected: pushing edge endpoints makes spikes of
  up to 25 mm, and splitting edges increases the count (the bone passes through faces, not only edges).
- Decimated or posed meshes are not covered by these checks.

## v5.10 (2027-01-02)

- `mesh_of(..., clear=bone_occ)`: the Gaussian-smoothed field is set to 0 on bone voxels before marching cubes, so the
  iso-surface cannot bridge over a bone tip that passes through the muscle mask. For the paravertebral display mesh the
  bone mask is first dilated by one voxel (`BONE_D1`).
- `check_exact_reciprocal.py` (QA #8294559076): (a) bone edges vs muscle triangles (`_segs_cross`, strict / boundary-only);
  (b) bone vertices inside muscle solids (`_mesh_parity`, UNKNOWN reported separately), run only on closed meshes
  (boundary-edge count is reported). The synthetic control is QA's fixture type (a narrow box passing through both faces
  of a broad box, placed off the face diagonals, no vertex of either inside the other) and must give forward 0 and reverse
  8, plus a separated control. `ONLY` and `OUTJ` env vars allow batch runs.
- v5.9 under the reciprocal audit: 223 strict bone-edge crossings and 150 bone vertices inside muscle solids (L/R
  paravertebral display, R latissimus), which the forward direction alone did not show. v5.10, 51 visible objects, all
  closed: forward edges 0 strict / 0 boundary (1,476,177 edges), muscle vertices in bone 0 / UNKNOWN 0 (492,003),
  bone edges 0 strict / 0 boundary (9,783,194), bone vertices in muscle 0 / UNKNOWN 0 (3,205,653).
- Remaining: 14 faces with reversed normals after `push_out`. The scope is static and full resolution only; decimated
  or posed meshes are not covered.

## v5.11 (2027-01-02)

- `topology_gate.py`: a precondition for ray-parity containment, following QA #8297673003 and Nord #8297820206. A mesh
  is VALID only if all of the following hold:
  - T1: no degenerate faces;
  - T2: no duplicate faces, by index or by exact geometry (this catches coincident shells);
  - T3: undirected edge incidence is exactly 2 and every directed edge is unique (consistent orientation);
  - T4: each vertex link is a single fan (manifold);
  - T5: no edge meets a non-incident face of the same mesh, either strictly or only at its boundary (boundary contact
    is UNKNOWN);
  - T6: every component has nonzero volume, no outward shell lies inside another outward shell, and inward
    components are accepted only as cavities inside exactly one outward shell.
  The verdict is VALID, INVALID or UNKNOWN. `check_exact_reciprocal.py` runs parity only on VALID meshes.
- `test_topology_gate.py`: 10 controls of QA's classes, built independently: single box, disjoint boxes, open box,
  duplicated faces, coincident shells with separate indices, overlapping outward shells, nested outward shells, a valid
  cavity, a pinched vertex and a flipped face.
- The gate found on the real v5.10 meshes: 24 of 51 objects INVALID. The cause was marching cubes winding faces
  inward (238 components, negative volume), plus specks (92 components, 1,292 faces), 16 degenerate faces and duplicate
  geometric faces in intercostales and L trapezius.descending. `clean_mesh` runs after `push_out`: it drops degenerate
  faces, drops components under 1 mm³ or with fewer than 8 faces, and orients every component outward.
- v5.11: all 51 visible objects are VALID. Forward checks: 0 of 1,474,779 muscle edges cross bone; 0 of 491,399 muscle
  vertices are in bone (0 UNKNOWN). Reverse checks: 0 of 9,745,289 bone edges cross muscle faces (0 boundary-only); 0 of
  3,193,392 bone vertices are inside muscle (0 UNKNOWN). Tested with `untangle=30`: faces with a normal reversal against
  the pre-push normal went from 14 to 16, so 6 rounds are kept. Those 14 faces are not self-contacts (T5 = 0).
