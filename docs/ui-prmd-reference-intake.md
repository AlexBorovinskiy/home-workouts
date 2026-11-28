# UI-PRMD trial intake (REF-SHANK-01)

Source: [UI-PRMD v1.0](https://doi.org/10.5281/zenodo.23104965), [paper](https://doi.org/10.3390/data3010002), PDDL-1.0. Select m01_s02_e01 (correct segmented deep squat, subject s02, stature 1.80 m, not the target 1.82 m). Use Vicon positions rather than Kinect; paper table 2 lists 39 surface markers, 100 Hz, millimetres. Published archive MD5 is pinned.

Run `python3 qa/ui_prmd_intake.py --selftest` then `python3 qa/ui_prmd_intake.py --archive /path/to/Segmented.zip`. The isolated workflow downloads and verifies the official archive, checks dimensions and finite values, preserves the original selected trial and produces a quality report. No trial is considered validated until the real run succeeds.

**Do not feed the raw marker positions into the CT joint-centre mapping.** LKNE/RKNE and LANK/RANK are external anatomical landmarks. LTOE/RTOE are single markers, not necessarily the CT metatarsal midpoint. Confirm source axis conventions and absolute position semantics, derive documented centre proxies or use a validated reconstruction, and distinguish force-confirmed contact from positional estimates. Until then only raw marker distances/coordinate ranges are reported; no signed shank claim, clinical angles, or retarget acceptance.

No changes to the rig, main, Codex, or agent branch. No expansion of joint bounds.
