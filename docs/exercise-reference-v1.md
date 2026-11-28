# Exercise reference interchange v0.1 (proposal)

Neutral input for comparison/retargeting, not a solver or anatomical acceptance test. Preserve raw source separately. One trial per JSON document.

- source.kind: measured_markers, reconstructed_video, synthetic, or model_estimate. Mixed pipelines must identify the origin of each channel in source.channelProvenance (map channel ID to method, source and processing version). Reconstructed coordinates are not direct measurements. For real trials require exact source URL, dataset version/file or checksum, license (unknown explicitly null; no redistribution until permission verified), trial ID and processing/tool version. Record subject stature only if known and permitted.
- Coordinates: right-handed X forward, Y up, Z right; metres and seconds. Explicit source axes, units and conversion in calibration metadata; sourceToCanonical maps converted source points by p'=R p+t, row-major proper rotation, translation in metres. For a left-handed source first document axis reflection separately. Unknown calibration or scale must remain unknown; never imply metric accuracy. For video record camera intrinsics/extrinsics, synchronization and scale method if known, otherwise null. No inference of force or muscle activation.
- Frames: strictly increasing actual timestamps; phase standing/descent/bottom/ascent/return/unknown, derived phase method recorded in source metadata. Missing samples are null, not zero. Markers use stable anatomical IDs, position [x,y,z] or null, confidence [0,1] or null (document estimator meaning; not a calibrated probability by default), occluded true/false/null. Optional segments map IDs to origin and quaternion [x,y,z,w] (unit, local-to-canonical active rotation), each nullable, with same confidence/occlusion and explicit local anatomical basis. Do not transfer raw Euler angles between rigs. Record per-channel definitions and side.
- Contacts: left/right state contact/no_contact/unknown, method (force plate, visual estimate, etc.) or null, optional heel/toe states and confidence. A landmark near floor does not establish force or sole contact.
- Normalization: retain original metric coordinates, record source height, target height 1.82 m, scale method and any applied transform separately. Retarget by segment mapping, preserving target bone lengths and joint constraints. Record target rig SHA and differences in segment definitions/axes; no silent scaling or interpolation. Unknown stature is not 1.82 m.
- Validation: reject nonfinite values, nonmonotonic time, malformed vectors/quaternions, unknown units or undeclared axes for metric comparisons; do not fill occlusions silently. Report missing channels and matched timestamps. Synthetic fixture tests interchange only, never counts as human reference or functional QA.

## Synthetic JSON fixture (not measured, not an exercise trajectory)

```json
{
  "schemaVersion": "0.1",
  "exercise": "squat",
  "trialId": "SYNTHETIC-FORMAT-ONLY",
  "source": {
    "url": null,
    "version": "fixture-1",
    "license": null,
    "kind": "synthetic",
    "method": "handwritten serialization fixture; not human motion",
    "toolVersion": null
  },
  "coordinates": {
    "units": "m",
    "timeUnits": "s",
    "handedness": "right",
    "axes": {
      "x": "forward",
      "y": "up",
      "z": "right"
    },
    "sourceToCanonical": {
      "rotationRowMajor": [
        1,
        0,
        0,
        0,
        1,
        0,
        0,
        0,
        1
      ],
      "translationM": [
        0,
        0,
        0
      ]
    },
    "calibration": {
      "method": "none; synthetic",
      "scaleKnown": false
    }
  },
  "normalization": {
    "sourceHeightM": null,
    "targetHeightM": 1.82,
    "method": "none",
    "rigSha": null,
    "rigDifferences": "No segment mapping or retargeting performed"
  },
  "frames": [
    {
      "t": 0,
      "phase": "unknown",
      "markers": {
        "pelvis": {
          "position": [
            0,
            1,
            0
          ],
          "confidence": null,
          "occluded": false
        },
        "heelR": {
          "position": null,
          "confidence": null,
          "occluded": true
        }
      },
      "contacts": {
        "left": {
          "state": "unknown",
          "method": null
        },
        "right": {
          "state": "unknown",
          "method": null
        }
      }
    },
    {
      "t": 0.1,
      "phase": "unknown",
      "markers": {
        "pelvis": {
          "position": null,
          "confidence": null,
          "occluded": true
        },
        "heelR": {
          "position": null,
          "confidence": null,
          "occluded": true
        }
      },
      "contacts": {
        "left": {
          "state": "unknown",
          "method": null
        },
        "right": {
          "state": "unknown",
          "method": null
        }
      }
    }
  ]
}
```

Fixture smoke check: JSON parse, two strictly increasing timestamps, synthetic provenance and null missing marker preserved. No real dataset, adapter, schema validator or rig execution yet. Next: ANATOMY supplies exact permitted trial/channel definitions; DEV maps one actual export; QA verifies one matched channel independently.
