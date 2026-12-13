# CODEX-63-01 — engineering contract and first KINEMATICS evidence

Owner approved GPT-6.3 Astra for new/resumed engineering tasks where supported; at most two top-level streams (KINEMATICS P0, MUSCLE P1). Existing gates, roles, donor, pin and main protections remain. Goals and native video only if supported. Engineering completion is not independent acceptance.

## Reported execution (Nord)
Task 6b1ec7b2-ac3c-83eb-9d59-4f66a04e3082; run 01a2703c-2fc1-7425-8aa1-8806dec8b95e. Selector confirmed GPT-6.3 Astra, default low; independent runtime tag unavailable. Branch nord/c07-glideb-diagnostic, commit 30aaeb8ba7ce7d840b0dad693869e99fc9aeda10. Authored report: 329 configurations, depth 423.759 mm, hold 2–2.5 s, 24 right ankle probes without crossings; negative control A at solver k=26 found 8 pairs. Six-zone saved-gap support 329/329, not measured force/contact. Chromium localhost; four views, 91 rendered frames at 20 fps, not real-device smoothness. [Manifest](https://github.com/AlexBorovinskiy/home-workouts/blob/30aaeb8ba7ce7d840b0dad693869e99fc9aeda10/c07/manifest.json) / [audit](https://github.com/AlexBorovinskiy/home-workouts/blob/30aaeb8ba7ce7d840b0dad693869e99fc9aeda10/c07/audit.json).

## Independent QA scope (reported by QA)
Independent JS calculation on authored sampled depths, not independent render or mesh execution: slopes 330.903→264.390 mm/s, −20.10%; injected +5 mm midpoint detected; 12 descent samples match reflected ascent within 1.14e−13 mm. Transition 1.29013 s between 20 fps frames 25 and 26: temporal aliasing hypothesis, visual materiality unresolved. GPU, independent geometry, ZIP verification NOT RUN. See QA source for reproducer. No release or clinical PASS.

## MUSCLE P1
Owner contract retains approved c06 9936071 / 309 poses, right-leg muscle registry and paths, attachment provenance, length curves and sweep/negative tests; no invented physiological parameters. No actual muscle run/model/result established in reviewed sources. Follow up with Nord; do not infer launch from approval.

```json
{
  "id": "KB-DEC-002",
  "path": "decisions/codex-63-01.md",
  "subject": "CODEX-63-01 and first KINEMATICS diagnostic",
  "precise_claim": "Owner approved GPT-6.3 Astra for new Codex engineering work; c07 diagnostic was reported completed with selector-confirmed model, not independently verified runtime model or release acceptance.",
  "evidence_type": "decision",
  "status": "verified_within_scope",
  "applicability": {
    "model_version": "c07 diagnostic; c06 muscle baseline",
    "exercise": "squat",
    "side": "right ankle for sampled geometry",
    "units": "mm, s, mm/s"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7675045965",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7675958792",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7676155420",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7676687304"
  ],
  "sha": [
    "30aaeb8ba7ce7d840b0dad693869e99fc9aeda10",
    "9ac9c89ccf5bf45157ca49bfce58f40f0cced02f",
    "eedef776b13b8c27151698ec2cf9e58aa9085359"
  ],
  "method": "Read owner decision, Nord launch/result and QA report; no independent execution by archivist.",
  "limitations": "Runtime model tag unavailable; muscle execution/result not established; sampled geometry and authored rendering do not establish continuous or release acceptance.",
  "author": "Owner / Elias; Nord; QA",
  "reviewer": null,
  "date": "2026-12-13",
  "related_ids": [
    "KB-DEC-001",
    "KB-VAL-010"
  ],
  "supersedes": []
}
```
