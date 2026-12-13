# CODEX-63-01 — engineering contract and first KINEMATICS evidence

Owner approved GPT-6.3 Astra for new/resumed engineering tasks where supported; at most two top-level streams (KINEMATICS P0, MUSCLE P1). Existing gates, roles, donor, pin and main protections remain. Goals and native video only if supported. Engineering completion is not independent acceptance.

## Reported execution (Nord)
Task 6b1ec7b2-ac3c-83eb-9d59-4f66a04e3082; run 01a2703c-2fc1-7425-8aa1-8806dec8b95e. Selector confirmed GPT-6.3 Astra, default low; independent runtime tag unavailable. Branch nord/c07-glideb-diagnostic, commit 30aaeb8ba7ce7d840b0dad693869e99fc9aeda10. Authored report: 329 configurations, depth 423.759 mm, hold 2–2.5 s, 24 right ankle probes without crossings; negative control A at solver k=26 found 8 pairs. Six-zone saved-gap support 329/329, not measured force/contact. Chromium localhost; four views, 91 rendered frames at 20 fps, not real-device smoothness. [Manifest](https://github.com/AlexBorovinskiy/home-workouts/blob/30aaeb8ba7ce7d840b0dad693869e99fc9aeda10/c07/manifest.json) / [audit](https://github.com/AlexBorovinskiy/home-workouts/blob/30aaeb8ba7ce7d840b0dad693869e99fc9aeda10/c07/audit.json).

## Independent QA scope (reported by QA)
Independent JS calculation on authored sampled depths, not independent render or mesh execution: slopes 330.903→264.390 mm/s, −20.10%; injected +5 mm midpoint detected; 12 descent samples match reflected ascent within 1.14e−13 mm. Transition 1.29013 s between 20 fps frames 25 and 26: temporal aliasing hypothesis, visual materiality unresolved. GPU, independent geometry, ZIP verification NOT RUN. See QA source for reproducer. No release or clinical PASS.

## MUSCLE P1 — reported execution and handoff (2026-12-13)
Nord [execution](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7677922262): task 6b1ee3b8-25a8-83eb-8222-05bdf7529083, run 01a270a9-a2a1-7763-9e34-22e1641f18d8, selector GPT-6.3 Astra/default low, runtime tag unavailable. PARTIAL at e31083e80772824b1b467d9bb3700a5b60445518: five synthetic paths, shared Achilles segment, length curves on 309 exact c06 poses, two isolation tests, four negative controls, offline Chromium localhost. Donor attachments, wrapping, crossings, moment arms and heel raise not validated. [README](https://github.com/AlexBorovinskiy/home-workouts/blob/e31083e80772824b1b467d9bb3700a5b60445518/muscle-01/README.md).

[ANATOMY review](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7678450841) is qualitative regional expertise, not independent geometry execution: GM/GL posterior distal femur, SOL posterior proximal fibula/tibia, all to posterior calcaneus via Achilles with distinct subtendon identities; TA anterior ankle to medial cuneiform/MT1; TP behind medial malleolus to navicular/medial cuneiform, variable branches unknown. Require bone hashes, patches, >=3 noncollinear landmarks per bone plus held-out residuals/uncertainty. World +X anterior +Y up +Z right, metres, column-major local→world; inverse reference transform only after registration. Source audit returned 404 per reviewer; no geometry transfer authorized. [Nord inventory](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7678649652): same task, run 01a270d5-283c-71df-80c0-38d9a15a47bb, GPT-6.3 Astra requested, persistent not requested; af08353e9637fe28960a8a49901f4639961afc4b, seven meshes, 14 SHA-256, five motion systems, navicular/cuneiform/MT1 share forefoot matrix. Calcaneus training fit not independent transfer evidence. Registration PARTIAL.

[Owner decision MUSCLE-02-FUNCTIONAL](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7679366599): Claude independent research/development in own branch, no duplicate registration or Codex edits, P0 priority retained. [Claude authored report](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7679530330): 751a2d12717f5976f87a3c89166bef57849a613f, PARTIAL, 23/23 authored tests, cylinder/sphere wrapping, shared branch, signed r=-∂L/∂q (m/rad), four finite-difference steps, Hill interface without invented parameters. Synthetic c06 fixture: knee SOL/TA/TP zero, GM/GL max |r| 0.054/0.060 m; ankle dorsiflexion positive, GM/GL/SOL −0.061 to −0.045 m, TA +0.030 to +0.042, TP −0.027 to −0.017; length step ≤0.42 mm. Shared tibial join explains identical ankle arms; TA intersects tibia in all tested frames. These are fixture findings, not donor physiology or independent QA. No force/activation inferred. No independent muscle QA established in these sources. Next: ANATOMY landmark registration, Codex coordinate handoff, Claude functional review and QA independent software tests.

```json
{
  "id": "KB-DEC-002",
  "path": "decisions/codex-63-01.md",
  "subject": "CODEX-63-01 and first KINEMATICS diagnostic",
  "precise_claim": "Owner approved GPT-6.3 Astra for new Codex engineering work; c07 diagnostic was reported completed with selector-confirmed model, not independently verified runtime model or release acceptance. MUSCLE-01A and subsequent inventory reported PARTIAL; Claude functional prototype authored tests reported 23/23, not donor validation.",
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
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7676687304",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7677922262",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7678450841",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7678649652",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7679366599",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7679530330"
  ],
  "sha": [
    "30aaeb8ba7ce7d840b0dad693869e99fc9aeda10",
    "9ac9c89ccf5bf45157ca49bfce58f40f0cced02f",
    "eedef776b13b8c27151698ec2cf9e58aa9085359",
    "e31083e80772824b1b467d9bb3700a5b60445518",
    "af08353e9637fe28960a8a49901f4639961afc4b",
    "751a2d12717f5976f87a3c89166bef57849a613f",
    "9936071bef94ae6cfff5a3120ed484ea755d8079"
  ],
  "method": "Read owner decision, Nord launch/result and QA report; no independent execution by archivist. Read five additional issue reports; no independent execution or artifact inspection by archivist.",
  "limitations": "Runtime model tag unavailable; muscle execution reported by Nord, synthetic fixtures and authored tests only; donor registration, wrapping on donor geometry, clinical and release acceptance unresolved. KINEMATICS sampled geometry and authored rendering do not establish continuous acceptance.",
  "author": "Owner / Elias; Nord; QA; ANATOMY 2.0; Claude",
  "reviewer": null,
  "date": "2026-12-13",
  "related_ids": [
    "KB-DEC-001",
    "KB-VAL-010"
  ],
  "supersedes": []
}
```
