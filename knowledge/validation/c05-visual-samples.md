# Independent QA visual samples

QA reports no gross separation at spine indices 114/136 and side/rear samples 40–49; elevated heels visible. Index 136 lacks overlay/control, so contact equivalence not established.

Archivist did not inspect PNGs; QA did not verify SHA256 bytes, GPU or remaining cycle. Counts are not penetration depth.

```json
{
  "id": "KB-VAL-005",
  "path": "validation/c05-visual-samples.md",
  "subject": "Independent QA visual samples",
  "precise_claim": "QA reports no gross separation at spine indices 114/136 and side/rear samples 40–49; elevated heels visible. Index 136 lacks overlay/control, so contact equivalence not established.",
  "evidence_type": "donor_measurement",
  "status": "unresolved",
  "applicability": {
    "exercise": "squat",
    "joint": "spine and foot",
    "model_version": "c05",
    "side": "side/rear",
    "units": "s"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7621672900",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/f8b3170729c6526815b2b5f7118be9a1ce36ff32/release03-c05-frames/manifest.json"
  ],
  "sha": [
    "f8b3170729c6526815b2b5f7118be9a1ce36ff32",
    "3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c",
    "3304428ca4c7045fde05f967fbfabae8302e54cf"
  ],
  "method": "QA inspected spine-index114.png, spine-index136.png, side-rear-05.png at pinned commit; archivist read manifest (55 front, 91 side/rear frames).",
  "limitations": "Archivist did not inspect PNGs; QA did not verify SHA256 bytes, GPU or remaining cycle. Counts are not penetration depth.",
  "author": "QA",
  "reviewer": null,
  "date": "2026-12-11",
  "related_ids": [
    "KB-VAL-001",
    "KB-VAL-004"
  ],
  "supersedes": []
}
```
