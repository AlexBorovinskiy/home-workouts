# Knee relative to foot axis

Claude reports lateral knee displacement ~90.1 mm at bottom, ~40 mm beyond lateral bony foot edge. Saved rows checked: 337 unique frames, monotonic time, lateral difference residual 2.842170943040401e-14 mm. Selected saved rows: [{"frame":0,"t":0,"pelvis_drop_mm":0,"knee_lateral_of_foot_line_mm":4.966055366563196,"ankle_lateral_of_foot_line_mm":11.252775975536439,"knee_minus_ankle_lateral_mm":-6.286720608973244,"shank_horizontal_dir_vs_foot_deg":-169.9092817684507,"knee_forward_of_toe_mm":-159.6942224610023},{"frame":116,"t":1.0010424526662727,"pelvis_drop_mm":223.48106480025123,"knee_lateral_of_foot_line_mm":67.5991969329724,"ankle_lateral_of_foot_line_mm":6.504283211938407,"knee_minus_ankle_lateral_mm":61.09491372103399,"shank_horizontal_dir_vs_foot_deg":22.21229858366171,"knee_forward_of_toe_mm":25.662181900255682},{"frame":136,"t":1.3015254248621138,"pelvis_drop_mm":324.9008721148184,"knee_lateral_of_foot_line_mm":90.05214980932286,"ankle_lateral_of_foot_line_mm":6.290336846364427,"knee_minus_ankle_lateral_mm":83.76181296295843,"shank_horizontal_dir_vs_foot_deg":25.73813148306414,"knee_forward_of_toe_mm":49.832944379875805},{"frame":168,"t":2.000168,"pelvis_drop_mm":446.31262514971297,"knee_lateral_of_foot_line_mm":90.05214980932286,"ankle_lateral_of_foot_line_mm":6.290336846364427,"knee_minus_ankle_lateral_mm":83.76181296295843,"shank_horizontal_dir_vs_foot_deg":25.73813148306414,"knee_forward_of_toe_mm":49.832944379875805}]. No diagnosis or acceptance decision.

No geometry rerun or trajectory SHA256 verification. Near-vertical standing shank angle −169.91° is omitted in Claude report; ask Claude to define projection validity threshold. Trainer/QA/owner decide acceptability; no new gate.

```json
{
  "id": "KB-BIO-002",
  "path": "biomechanics/c05-knee-foot-alignment.md",
  "subject": "Knee relative to foot axis",
  "precise_claim": "Claude reports lateral knee displacement ~90.1 mm at bottom, ~40 mm beyond lateral bony foot edge. Saved rows checked: 337 unique frames, monotonic time, lateral difference residual 2.842170943040401e-14 mm. Selected saved rows: [{\"frame\":0,\"t\":0,\"pelvis_drop_mm\":0,\"knee_lateral_of_foot_line_mm\":4.966055366563196,\"ankle_lateral_of_foot_line_mm\":11.252775975536439,\"knee_minus_ankle_lateral_mm\":-6.286720608973244,\"shank_horizontal_dir_vs_foot_deg\":-169.9092817684507,\"knee_forward_of_toe_mm\":-159.6942224610023},{\"frame\":116,\"t\":1.0010424526662727,\"pelvis_drop_mm\":223.48106480025123,\"knee_lateral_of_foot_line_mm\":67.5991969329724,\"ankle_lateral_of_foot_line_mm\":6.504283211938407,\"knee_minus_ankle_lateral_mm\":61.09491372103399,\"shank_horizontal_dir_vs_foot_deg\":22.21229858366171,\"knee_forward_of_toe_mm\":25.662181900255682},{\"frame\":136,\"t\":1.3015254248621138,\"pelvis_drop_mm\":324.9008721148184,\"knee_lateral_of_foot_line_mm\":90.05214980932286,\"ankle_lateral_of_foot_line_mm\":6.290336846364427,\"knee_minus_ankle_lateral_mm\":83.76181296295843,\"shank_horizontal_dir_vs_foot_deg\":25.73813148306414,\"knee_forward_of_toe_mm\":49.832944379875805},{\"frame\":168,\"t\":2.000168,\"pelvis_drop_mm\":446.31262514971297,\"knee_lateral_of_foot_line_mm\":90.05214980932286,\"ankle_lateral_of_foot_line_mm\":6.290336846364427,\"knee_minus_ankle_lateral_mm\":83.76181296295843,\"shank_horizontal_dir_vs_foot_deg\":25.73813148306414,\"knee_forward_of_toe_mm\":49.832944379875805}]. No diagnosis or acceptance decision.",
  "evidence_type": "synthetic",
  "status": "unresolved",
  "applicability": {
    "exercise": "squat",
    "joint": "knee/ankle",
    "model_version": "c05 r5",
    "side": "right; left mirrored",
    "coordinate_system": "horizontal XZ; lateral positive right",
    "units": "mm, deg, s"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7629177182",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7627786706",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/3f7b1ec9d7ced8734114073f4d31ec273e22a2f8/experiments/ankle-recalibration/results/c05_knee_foot_alignment.json",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/3f7b1ec9d7ced8734114073f4d31ec273e22a2f8/experiments/ankle-recalibration/analysis/knee_foot_alignment.py"
  ],
  "sha": [
    "3f7b1ec9d7ced8734114073f4d31ec273e22a2f8",
    "4c1120a5227d4c63bb45881e8a4e76d916a3ba1b",
    "171235c25f52effea05d7bf5c1ca5c6a08041337",
    "3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c"
  ],
  "method": "Read pinned script and JSON; verify row count, unique frame IDs, monotonic timestamps and knee minus ankle identity; select nearest timestamps 0,1,1.3,2 s. Reproduce geometry using pinned script with its source inputs.",
  "limitations": "No geometry rerun or trajectory SHA256 verification. Near-vertical standing shank angle −169.91° is omitted in Claude report; ask Claude to define projection validity threshold. Trainer/QA/owner decide acceptability; no new gate.",
  "author": "CLAUDE",
  "reviewer": null,
  "date": "2026-12-11",
  "related_ids": [
    "KB-VAL-007",
    "KB-BIO-001"
  ],
  "supersedes": []
}
```
