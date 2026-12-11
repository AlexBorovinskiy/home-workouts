# KB-BIO-001 — Plantar support

```json
{
  "id": "KB-BIO-001",
  "subject": "r5 plantar support",
  "precise_claim": "Saved r5 model gaps show pre-existing heel/MT1 elevation relative to stance-fixed plane; Claude interprets this as baseline roll, not dynamic heel lift.",
  "evidence_type": "synthetic",
  "status": "verified_within_scope",
  "applicability": {
    "exercise": "squat",
    "joint": "foot",
    "model_version": "r5; c05 linkage reported by Claude",
    "side": "bilateral",
    "units": "mm gaps; m floor; s time"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/blob/4b6823cc0f6b4f3b60a4e49560063eba13472d2d/experiments/ankle-recalibration/results/plantar_gaps_squat_frames_v5d_r5.json",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7622109310"
  ],
  "sha": "4b6823cc0f6b4f3b60a4e49560063eba13472d2d",
  "method": "Parse JSON, recompute min/max for each region from 337 rows per morphology; compare stored ranges.",
  "limitations": "Not a geometry rerun; player floorY and full input checksum not checked; no force balance or release verdict.",
  "author": "Claude",
  "reviewer": null,
  "date": "2026-12-11",
  "related_ids": [
    "KB-ANK-001",
    "KB-VAL-005"
  ],
  "supersedes": null
}
```

Archived numerical consistency check (not independent biomechanics):

```json
{
  "bone-only": {
    "ranges": {
      "r-heel": [
        11.975212563107407,
        13.918158398011915
      ],
      "r-mt1": [
        14.29433734594998,
        14.29433734594998
      ],
      "r-mt5": [
        0,
        0
      ],
      "l-heel": [
        11.975212563107407,
        13.918158398011915
      ],
      "l-mt1": [
        14.29433734594998,
        14.29433734594998
      ],
      "l-mt5": [
        0,
        0
      ]
    },
    "first": {
      "t": 0,
      "pelvis_drop_mm": 0,
      "gap_mm": {
        "r-heel": 13.918158398011915,
        "r-mt1": 14.29433734594998,
        "r-mt5": 0,
        "l-heel": 13.918158398011915,
        "l-mt1": 14.29433734594998,
        "l-mt5": 0
      }
    },
    "bottom": {
      "t": 2.000168,
      "pelvis_drop_mm": 446.31262514971297,
      "gap_mm": {
        "r-heel": 11.975212563107963,
        "r-mt1": 14.29433734594998,
        "r-mt5": 0,
        "l-heel": 11.975212563107963,
        "l-mt1": 14.29433734594998,
        "l-mt5": 0
      }
    },
    "floor_y_m": -0.9536784269669563
  },
  "nominal": {
    "ranges": {
      "r-heel": [
        9.952960158951418,
        10.600767041526126
      ],
      "r-mt1": [
        10.945107827721845,
        10.945107827721845
      ],
      "r-mt5": [
        0,
        0
      ],
      "l-heel": [
        9.952960158951418,
        10.600767041526126
      ],
      "l-mt1": [
        10.945107827721845,
        10.945107827721845
      ],
      "l-mt5": [
        0,
        0
      ]
    },
    "first": {
      "t": 0,
      "pelvis_drop_mm": 0,
      "gap_mm": {
        "r-heel": 10.600767041526126,
        "r-mt1": 10.945107827721845,
        "r-mt5": 0,
        "l-heel": 10.600767041526126,
        "l-mt1": 10.945107827721845,
        "l-mt5": 0
      }
    },
    "bottom": {
      "t": 2.000168,
      "pelvis_drop_mm": 446.31262514971297,
      "gap_mm": {
        "r-heel": 9.95296015895153,
        "r-mt1": 10.945107827721845,
        "r-mt5": 0,
        "l-heel": 9.95296015895153,
        "l-mt1": 10.945107827721845,
        "l-mt5": 0
      }
    },
    "floor_y_m": -0.9638010885490839
  },
  "medial-thick": {
    "ranges": {
      "r-heel": [
        5.2976028645475015,
        5.760760945560994
      ],
      "r-mt1": [
        5.3307310743446745,
        5.3307310743446745
      ],
      "r-mt5": [
        0,
        0
      ],
      "l-heel": [
        5.2976028645475015,
        5.760760945560994
      ],
      "l-mt1": [
        5.3307310743446745,
        5.3307310743446745
      ],
      "l-mt5": [
        0,
        0
      ]
    },
    "first": {
      "t": 0,
      "pelvis_drop_mm": 0,
      "gap_mm": {
        "r-heel": 5.760760945560994,
        "r-mt1": 5.3307310743446745,
        "r-mt5": 0,
        "l-heel": 5.760760945560994,
        "l-mt1": 5.3307310743446745,
        "l-mt5": 0
      }
    },
    "bottom": {
      "t": 2.000168,
      "pelvis_drop_mm": 446.31262514971297,
      "gap_mm": {
        "r-heel": 5.297973913319209,
        "r-mt1": 5.3307310743446745,
        "r-mt5": 0,
        "l-heel": 5.297973913319209,
        "l-mt1": 5.3307310743446745,
        "l-mt5": 0
      }
    },
    "floor_y_m": -0.9608810900157778
  },
  "vhm-donor-median": {
    "ranges": {
      "r-heel": [
        7.1355817484145545,
        7.372699793804949
      ],
      "r-mt1": [
        7.761061577698625,
        7.761061577698625
      ],
      "r-mt5": [
        0,
        0
      ],
      "l-heel": [
        7.870039848329902,
        8.156008376324685
      ],
      "l-mt1": [
        7.207976460086862,
        7.207976460086862
      ],
      "l-mt5": [
        0.28135712552967984,
        0.28135712552967984
      ]
    },
    "first": {
      "t": 0,
      "pelvis_drop_mm": 0,
      "gap_mm": {
        "r-heel": 7.372699793804949,
        "r-mt1": 7.761061577698625,
        "r-mt5": 0,
        "l-heel": 8.156008376324685,
        "l-mt1": 7.207976460086862,
        "l-mt5": 0.28135712552967984
      }
    },
    "bottom": {
      "t": 2.000168,
      "pelvis_drop_mm": 446.31262514971297,
      "gap_mm": {
        "r-heel": 7.201479590551285,
        "r-mt1": 7.761061577698625,
        "r-mt5": 0,
        "l-heel": 7.909305326273541,
        "l-mt1": 7.207976460086862,
        "l-mt5": 0.28135712552967984
      }
    },
    "floor_y_m": -0.9655187070043452
  }
}
```

Source blob 66358491516723cd6357042dda87478438b57657. Thresholds are model parameters: {"gapMm":5,"penetrationMm":0.02}. QA/Trainer/owner retain acceptance authority.
