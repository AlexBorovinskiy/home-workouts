# MUSCLE-06 on the donor's real bones (BoneHub VHM, donor pose)

Private inputs, never committed: `BONEHUB_DIR` (BoneHub male STL files, SHA-256 checked against the dataset's LFS ids)
and `VHM_MANIFEST` (`data/vhm/manifest-world.json`, `donorToReference`). `OUT_DIR` receives JSON aggregates only.

    BONEHUB_DIR=... VHM_MANIFEST=... OUT_DIR=... python3 run_full_spine.py L   # or R
    ... run_fan_vol.py LR | run_cuff.py LR | run_neck.py LR | run_lat.py LR

Metrics (all exact segment/triangle crossings, no sampling between probes): route centerline inside-intervals deeper
than 2 mm; built volume = folds (fan_validity), volume edges with inside-intervals > 2 mm, bone vertices inside the
volume deeper than 2 mm (two-ray parity, exact point-triangle distance). Own-anchor neighbourhoods 6 mm are excluded.
Donor pose only; display geometry, not mechanics; attachments not_confirmed.
