# c07s · B-s3 diagnostic

Private playback: extract the ZIP and open index.html. Where file navigation
is restricted, run `python -m http.server 8000 --bind 127.0.0.1` in that folder
and open http://127.0.0.1:8000/index.html. Use Play. No external hosts are needed.
Keep archives, computed transforms, CT assets and movies private.

## Reproduction

Run from the repository root with access to the Git objects in manifest.json.
The parent and c07 scripts are unchanged. Dependencies match c07 (Python 3.12,
NumPy, SciPy, Playwright with /usr/bin/chromium, FFmpeg with drawtext and g++).

```bash
set -eo pipefail
git fetch --no-tags origin 37f43f8822f8504c379a03f24c4a7acb0d34f2b9 30e58d4082af49b1647e159bde86184be10ba068 3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c
D=$(mktemp -d)
python c07s/build.py "$D/c07s.zip"
python c07s/browser.py "$D/c07s.zip" "$D"
python c07s/trace.py "$D/c07s.zip" "$D"
python c07s/audit.py "$D"
python c07/geometry.py "$D/c07s.zip" "$D/trace.json" "$D/scene"
bash c07s/movie.sh "$D"
python c07/video_check.py "$D/c07s.mp4" "$D/manifest.json"
```

## Interpretation

The runtime and geometry come from the same private c05 archive as c07.
Only index.html, replay-data.js and mvp-report.json change. Reuse the c07
pose_change convention with a single fixed c05 standing registration per
upper mesh. This removes the old time-varying c05 upper reference from the
retarget. All new angles and anchors come from B-s3 candidate and the ramp.
The LP world shoulder drives both arm chains. The hand is 620 mm along
the ramp in the sagittal model. Each lumbar link rotates before advancing
34 mm, from L5–S1 to L1–L2. The floor stays at −0.9638010885490839 m.

The audit registers virtual sagittal markers in c05 humerus, capitate and lumbar
mesh frames and maps them back through exported or browser world matrices.
These are model landmarks. They do not measure anatomical surface contact.
Intermediate residuals compare those markers with straight chords between
LP key positions. The viewer retains its existing rotation and position rules.
No additional interpolation or smoothing was applied.

The browser exercise loads the unpacked page, plays through on the native
clock and separately drives the Play callback at 26 controlled timestamps.
Only a temporary negative copy removes holdUntil. Other negative controls
recompute the shoulder/hand and chain using deliberately incorrect inputs
or ordering. The movie uses a separate trace extraction that updates world
matrices in place of WebGL drawing, followed by c07 CPU triangle rasterization.
The movie holds the image from 2.0 through 2.5 s after equality checks on
all 11 corresponding poses. The time label continues. The final sample at
4.5 s lasts one frame, giving a 4.55 s file.

Secants are signed changes in pelvis drop. The measured approach, hold and
departure rates are +21.020659, 0 and −21.020659 mm/s. Neither C1 nor C2
continuity is established. No hardware GPU performance measurement.
The known local hip overlap predates rig transforms
([#7724284879](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7724284879)).
Its cause remains unknown. No solver, mesh edit, hip correction, independent
QA, anatomical, clinical or release approval is part of this diagnostic.
