# Two planted feet with a shared pelvis frame

Open `ct-bilateral-gallery.html` in a browser. It contains all 45 rendered
views of the nine calibrated CT poses. Use the slider to inspect each pose
and the replay button to play the sampled outward and return sequence.
Each view keeps its camera fixed across the sequence.

The renders show both hip bones and the registered lower limbs.
All nine samples passed the archived-joint and CT surface audit. The
calculation covers joint motion with both feet fixed on the archived
plantar support plane. Whole-body balance requires a separate check.

- [Source report, original captures and exact 44-mesh track](https://github.com/AlexBorovinskiy/home-workouts/tree/43de134bd29e5d02819a404cb70bdde22d0a6c9e)
- [CT workflow](https://github.com/AlexBorovinskiy/home-workouts/actions/runs/47311719183)
- [Gallery builder](https://github.com/AlexBorovinskiy/home-workouts/blob/bcf25ec/qa/build-ct-bilateral-gallery.mjs)
- [BoneHub Visible Human Male CT](https://huggingface.co/datasets/BoneHub/visible-human-3d-models), CC BY 4.0. Renders use registered poses and comparison annotations.
