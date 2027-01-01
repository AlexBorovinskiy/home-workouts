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
