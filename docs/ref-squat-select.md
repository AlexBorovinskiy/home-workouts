# REF-SQUAT-SELECT — source screening, 2026-11-30

REFERENCE-FIRST. Lead input f33a4e9acd0cb3411e694da1b07e168da0d7ca82; claim #7263725165. Status: partial source audit, no accepted cycle.

## Candidate: Georgia Tech 2023

Scherpereel et al., Scientific Data 10:924, DOI https://doi.org/10.1038/s41597-023-02840-6. Dataset record https://repository.gatech.edu/entities/publication/20860ffb-71fd-4049-a033-cd0ff308339e (CC BY 4.0). Lab description https://www.epic.gatech.edu/a-human-lower-limb-biomechanics-and-wearable-sensors-dataset-during-cyclic-and-non-cyclic-activities/ confirms raw optical markers, processed inverse kinematics and real force-plate GRF; insoles are simulated, not measured. Paper Fig. 5 shows aggregated loaded squat (25 lb), not an individual shallow unloaded trial. Do not use its normalized mean as original timing. Individual trial ID, raw file hash, sample grid, calibration, centre definitions, bilateral force assignment and heel/forefoot contact remain NOT TESTED. Force plates alone do not prove heel contact. Dataset is a candidate, not a selected reference.

## Existing comparators

E09 raw 35782c2c6372fc060d300413dde1180dd4ffd68c, 233 samples at 100 Hz; handoff reports heel travel and unresolved centre/contact calibration. OpenCap fixture 63546b73ab2a3c6dd6c95a05d66e0527bab873c7 is video-derived, not optical ground truth; handoff reports 77–79 degree estimated knee flexion and foot movement. Neither is accepted here.

## Next acceptance step

Obtain one individual unloaded squat trial with original timestamps, raw marker and force files and subject-specific model/calibration. Record file names, SHA256 and units. Segment standing-to-standing without time warping; report bilateral knee excursion relative to standing, endpoints and heel/toe motion, synchronized force evidence and centre provenance. Compare against E09 using homologous definitions, not pelvis orientation as knee angle. If no shallower complete trial exists, reject candidate. No CT replay or CI requested.

Reproduction of this limited audit: open DOI, repository rights record and lab description above; compare handoff at pinned lead SHA. No raw trial execution or numerical acceptance claimed.
