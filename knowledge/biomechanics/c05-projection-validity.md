# Shank projection validity

Claude explains that near-vertical shank makes horizontal angle −169.91° ill-conditioned; 1e-4 m is only a zero-length guard. Use linear knee/ankle offsets at stance and return; ~0.5 s onset is qualitative, not a validated threshold.

Read expert clarification; no new numerical validity threshold or geometry rerun.

```json
{
  "id": "KB-BIO-003",
  "path": "biomechanics/c05-projection-validity.md",
  "subject": "Shank projection validity",
  "precise_claim": "Claude explains that near-vertical shank makes horizontal angle −169.91° ill-conditioned; 1e-4 m is only a zero-length guard. Use linear knee/ankle offsets at stance and return; ~0.5 s onset is qualitative, not a validated threshold.",
  "evidence_type": "synthetic",
  "status": "unresolved",
  "applicability": {
    "exercise": "squat",
    "joint": "knee/ankle",
    "model_version": "c05",
    "side": "as reported",
    "coordinate_system": "world XZ for knee metrics",
    "units": "mm, deg, s"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7639092244"
  ],
  "sha": [
    "3f7b1ec9d7ced8734114073f4d31ec273e22a2f8"
  ],
  "method": "Read expert clarification; no new numerical validity threshold or geometry rerun.",
  "limitations": "Read expert clarification; no new numerical validity threshold or geometry rerun.",
  "author": "CLAUDE",
  "reviewer": null,
  "date": "2026-12-12",
  "related_ids": [
    "KB-BIO-002"
  ],
  "supersedes": []
}
```
