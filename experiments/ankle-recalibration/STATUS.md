# [CLAUDE] Status of the ankle / lower-limb experimental direction

Living document, updated with every substantive commit on `claude/ankle-recalibration`.
Discussion happens in Issue #3 (team log), PR #7 (my experiment, not for merge) and PR #8 (Codex adapter).
Details and Russian narrative: `README.md`. Everything listed here is reproducible with `reproduce.sh` (CI: `.github/workflows/claude-ankle-recalibration.yml`).

Last update: 2026-12-06 (v5).

## 0. Owner decisions (2026-12-06)

- The **symmetric model is the basis** of the universal trainer. Re-solving motion on the donor's native left leg is not required now.
- PR #9 (Codex replay) stays separate; it is not merged into `claude/ankle-recalibration`.
- Division of work: Claude keeps improving lower-limb joint mechanics. Codex, in parallel, visualises new versions of the mechanism and works on the spine and upper body.
- Priority: **a visually convincing and biomechanically justified whole-body squat**. Do not pursue anatomical perfection of one joint at the expense of the full model.

**SQUAT MVP 1.0 (owner-approved 2026-12-06, see #3 and `coord/squat-mvp-1/CURRENT_STATE.md`):** Claude = biomechanics lead, Codex = technical lead and integration. Pinned lower-limb input: r4 `a8f9c91`. MVP-02 (pelvis/torso contract, arms-forward balance): `results/trunk_arms_r4.json`, RESULT posted.

## 1. Results so far

| step | what | key numbers | files |
|---|---|---|---|
| audit | independent audit of `codex/reference-first` | rig talocrural axis 39° off the CT trochlea; rig standing subtalar −14/−15° | Claude Doc linked in Issue #3 |
| v1 | CT talocrural axis (trochlear cylinder fit + family search) | rig clinical limit −8.4/−7.1° → new rigid-foot planted limit +15.8/+3.6°, but knee drifts 33° laterally | `results/final.json`, `planted.json` |
| v2 | subtalar axis through talar head + midtarsal axis + closed foot chain (forefoot planted, heel down, knee in foot plane) | strict limit +14.3° R / +3.8° L shank; +16.2/+8.5° with ≤1 mm mortise widening; limiter: medial malleolus vs wide anterior talus | `results/chain4_*.json`, `module/` |
| v3 | symmetric lower-limb model from the right side (pure reflection, mirror-consistent joints, symmetric frame) | exact equivariance; limit +14.711° both sides; no new intersections; femoral head–acetabulum 1.05–1.41 mm | `results/symmetric-*.json`, `figures/symmetric-front.png` |
| v4 | bilateral heels-down squat on the symmetric model: hip ball, rig knee hinge + bounded tibial axial rotation, v2 foot chain, COM balance | standing reproduces rig hip centre to 0.000 mm; ankle limit at shank 12.7–14.7° absolute (19.2–21.2° from standing) | `results/squat_sym.json`, `figures/squat-sym.png` |
| v4b | free subtalar/midtarsal split, measured supination range, free trunk | envelope R/sym 14.4°, L 3.0–5.5°; supination R 2.86° / L 1.96°; free-trunk pelvis drop **339–392 mm** (TRAINER s07: 374 mm) | `results/envelope_*.json`, `squat_depth.json` |
| v4d | knee axis check; flexion ↔ tibial rotation coupling; transverse orientation of axes | rig knee axis = condylar GCA within 1.3°; v4's free tibial rotation was non-physiological (external); coupling does not fix knee drift; claude talocrural axis is 38.6° external to the knee axis (rig: ~0°; literature roughly 6–28°) → likely cause of lateral knee drift | `results/knee_axis_check.json`, `squat_coupled.json` |
| v4e | talocrural yaw sensitivity (axis rotated δ toward the knee axis, centre refitted) | trochlea fit is best at δ≈8° (rms 0.73 vs 0.87 mm) → the v1 axis is too external; δ=5° is free: strict limit 15.6° (18.5° with mortise), knee drift 56 mm; δ≥6–8° the static **fibula** blocks (contact at standing by δ=15°), so a physiological knee path needs fibular mobility | `results/yaw_sensitivity_r*.json` |
| v4f | fibular mobility + foot alignment diagnostics | literature-envelope fibular motion (ER 4–7°, lat 1–1.7 mm, post 1.5–3 mm) removes the fibula as limiter, but for δ≥10° the tibia blocks: the whole mortise, not the static fibula, sets the external axis. Donor CT foot is 36° internal to the ankle axis (≈ knee axis), so the relaxed supine CT foot zero is likely adducted/supinated, not a neutral standing foot. In the planted chain heel roll is the midtarsal parameter; subtalar +5° moves the knee +32 mm lateral, heel roll +5° moves it −26 mm | `results/fibula_mobility_r_d*.json`, `foot_alignment.json` |
| v4g | explicit neutral standing foot; subtalar axis in standing | with the knee over the foot line, reducing the foot–ankle-axis transverse mismatch below 27° by subtalar + heel roll collides (calc–cuboid, talus–calc) or saturates. Cause: subtalar axis inclination in the standing world frame is only **16°/20°** (classical ≈42°); the earlier 32°/35° were in the plantarflexed donor foot frame. A flat axis tilts the leg instead of rotating it. Rig standing knee is 52 mm medial of the foot line | `results/neutral_foot_r.json`, `stj_axis_standing.json` |
| v4h | subtalar axis re-selected by standing-frame orientation | 7 congruent-range candidates with standing inclination 37–47°, deviation 11–26° (facet seat 2.3–3.5 mm vs 0.82 mm). Axis B (37°/19°): exact neutral-foot standing at A=−22° with **27° pronation from the CT zero** (supports a supinated donor foot), all gaps ≥0.58 mm; strict limit **17.4° abs / 24.5° from standing** (was 13.9/20.9). Still open: keeping the knee over the foot unwinds pronation during DF (27→11°) | `results/stj_reselect_r.json`, `neutral_foot_r_stj*.json` |
| v4i | strict path decomposed into rearfoot motion; redundancy rule | the "pronation unwinding" is a parameter artefact: holding subtalar + heel roll gives calcaneal **eversion 10°** vs tibia (physiological) and a deeper limit (19.3° abs / 26.4° from standing), but needs 28° heel roll (midtarsal), too much. Minimal normalised excursion gives tibial *external* rotation 17° vs calcaneus (non-physiological) and 13.8°. The two-DOF foot cannot satisfy knee tracking and plausible excursions at once | `results/rearfoot_path_r_stjB_*.json` |
| v4j | clinical coupling rule (tibial IR vs calcaneus = c × calcaneal eversion) | determined foot chain; with c=0.5 the knee stays over the foot line to shank ≈20° before heel roll saturates (+28°); c=1.0 saturates the subtalar joint by shank ≈8°. Exact knee-over-foot tracking with a physiological pattern needs 20–30° heel roll → extra forefoot DOFs and/or a 'knees-out' tolerance | `results/rearfoot_path_r_stjB_couple*.json` |
| v4k | knees-out tolerance with coupling c=0.5 | with ≤60 mm lateral knee drift the chain reaches the tibial contact at shank **25.0° abs / 32.1° from standing** with calcaneal eversion 14°, tibial IR 7°, heel roll +16° (≈ the 15.6° ANATOMY already reviewed); below 40 mm the heel roll saturates. The key trainer parameter is the allowed lateral knee drift | `results/rearfoot_path_r_stjB_couple0.5_drift*.json` |
| v5 (WIP) | port to the symmetric model | the v4h neutral foot (solved without the femur) conflicts with a hinge knee + fixed pelvis width: the full-leg standing is not exactly solvable (A=−22°: knee hyperextension 9°, tibial rotation at the 20° bound, residuals ≈2–3). In standing the hip lies almost on the tibial axis, so knee axial rotation cannot move it; pelvis width fixes the tibial frontal tilt | `results/standing_v5.json` |
| v5b–c | knee varus/valgus compliance; free stance | ±5–8° knee varus/valgus does not resolve v5. **Freeing the stance resolves it exactly:** the rig stance has heel centres 203 mm from the mid-plane (≈40 cm apart, hips ±90 mm), which causes the valgus tilt. With feet under the hips (≈96 mm) and toe-out ≈22°, the neutral foot (A=−24°: subtalar +10°, heel roll 0°) plus knee over the foot line plus a pure hinge knee is consistent; min gap 0.66 mm. Open: knee hyperextended 5.5° with the rig sagittal shank | `results/standing_v5b_w*.json`, `standing_v5c.json` |
| v5 | bilateral squat, new foot mechanism, hip-width stance | whole chain physiological (calcaneal eversion 13–16°, tibial IR vs calcaneus 6–8° and vs femur ≈6°, knee drift ≤60 mm), no femoral bony contacts. A=−22°: mortise limit at shank **26.4° abs / 33.1° from standing**, knee 105°, pelvis drop **388 mm** with trunk ∥ shank (s07: 374 mm); free trunk 449 mm. A=−24°: 19.1°/25.7°, free trunk 351 mm. Open: heel roll +20–24° (midtarsal), standing knee hyperextension 5.5° | `results/squat_v5_A*.json` |
| v5d | standing with 2° knee flexion instead of the rig shank | exact at A=−24° (shank −2.8°); squat: mortise limit 26.6° abs / 29.4° from standing, knee 96°, drop 325 mm (trunk ∥ shank), free trunk 446 mm; no femoral contacts. Hyperextension removed; heel roll still ≈+22° | `results/standing_v5c_knee2.json`, `squat_v5_A-24_knee2.json` |
| v6 (time-boxed) | TMT twist to share heel roll | negative: τ stays ≈0–1° because the 2nd-MT axis does not pass through the heel contact, so τ lifts the heel. Heel roll stays +21.8°. **Mechanism frozen at v5d** for the whole-body squat; heel roll documented as a lumped midtarsal/heel-pad/forefoot compliance | `results/squat_v6_A-24_knee2.json` |
| v4c | bone contacts along the free-trunk squat | femur–tibia ≥ 0.64 mm to knee 102°; no femoral neck/rim contact to hip 122° at neutral rotation; impingement only with ≥15° internal rotation + rigid lumbar spine | `results/squat_contacts.json` |

Bottom line: with heels down, the symmetric model reaches roughly the TRAINER's recorded depth with no bony contacts. The ankle is no longer 20° short: that gap came from comparing absolute angles with different definitions.

## 2. Technical decisions (and why)

1. **Clinical ankle angle** = tibial mechanical axis vs the plantar line (heel patch → MT1/MT5 midpoint) in the foot sagittal plane. It is independent of the rig's donor-zero convention.
2. **Talocrural axis from the CT trochlea**, not from the generic model; per-side yaw/tilt chosen by contact-free range and congruence.
3. **Subtalar axis through the talar-head sphere centre**, so that the talonavicular joint stays congruent during pronation/supination.
4. **Closed chain instead of open-chain limits.** The squat is a closed-chain movement: forefoot planted, heel height fixed, knee kept over the foot.
5. **Free foot DOF is selected explicitly.** The heel lies on the midtarsal axis, so the heel condition is vacuous. The subtalar value is picked by the rule "maximise the minimum monitored gap" (v4b), not by the solver's starting point.
6. **Symmetric model = pure reflection of the right leg about the pelvic symmetry plane** (ICP, 1.06° from z=0), in a symmetric frame. Joints mirror as pivot S·c, axis −S·a, so the same angle means the same anatomical motion. Donor pelvis and sacrum are kept: the mirrored hemipelvis penetrated the sacrum by 4 mm.
7. **Knee = rig hinge + bounded tibial axial rotation.** A pure hinge with 22.7° toe-out and fixed pelvis width over-constrains the chain.
8. **Balance** = whole-body COM (Winter-type masses) kept over the standing point; trunk pitch either prescribed (v4) or solved (v4b).
9. **Donor model is never modified.** All new geometry and parameters live in `experiments/ankle-recalibration/`; nothing goes to `main` or Codex branches.

## 3. Problems found

### In the rig / baseline (`codex/reference-first`)
- Talocrural axis about 39° from the CT-derived axis. The standing talus is 13–15° off the new path, and standing subtalar is −14/−15° (new: +2.6/−0.1°).
- The archived **right** standing navicular is rotated 4.24° / 5.71 mm relative to the calcaneus (left: 0). This is the baseline's own 0.3 × subtalar forefoot coupling baked into the archive, and it makes any other mechanism fail a strict heel-closure test on the right (PR #8, case 1).
- The rig knee is a pure hinge (see decision 7).

### In my own mechanism (found by Codex review, PR #8, or by me)
- Free subtalar/midtarsal split was decided by the solver start. **Fixed** in v4b (envelope plus max-min rule).
- `profile.json` published supination 0° while the solver used negative values. **Fixed** in v4b (2.86° / 1.96°, test added).
- **Open, cause identified (v4d):** with the knee kept over the foot the model *supinates* the subtalar joint; with a neutral foot the knee drifts 46–81 mm laterally. The knee hinge is fine (GCA within 1.3°), and physiological tibial internal rotation does not change knee position. The suspect is my talocrural axis yaw: 38.6° external to the knee axis, 35.3° external to the foot transverse axis. The rig's axis is the opposite extreme (about 0° tibial torsion).
- v4's free tibial axial rotation converged to non-physiological *external* tibial rotation with flexion. Replaced by an explicit coupling option (`couple=c`).
- **Open:** midtarsal excursion from standing is 15.6° at the limit (the 25° quoted earlier was an absolute solver coordinate, as ANATOMY pointed out). Is that physiological?
- **Open:** the hinge-reconstructed femur is 9° externally rotated relative to the rig's standing femur (different tibial axial rotation in my foot chain).
- Minor: the default `CJ_CHOICE` constant in `chain3.py` is stale. Every published script overrides it with the through-heel axis; to be cleaned up.

## 4. Open questions

**ANATOMY**
00. (v4g) Please confirm the target subtalar axis orientation *in standing* (inclination to the floor, deviation from the foot long axis) to use as the selection criterion.
0. (v4d/v4e, priority) The trochlea fit itself prefers the axis about 8° more internal than v1, but the static fibula blocks it beyond about 5°. What fibular motion during dorsiflexion (rotation/translation at the syndesmosis) should the normal model allow? And what transverse-plane talocrural axis orientation should the trainer model use relative to the knee axis (tibial torsion proxy) and to the foot long axis? CT trochlea fit gives 38.6° / 35.3°; the rig has ~0°; literature values I found range ~6–28°.
1. Is a 15.6° midtarsal (longitudinal) excursion from standing plausible at about 20° shank inclination, or should part of the foot twist go to knee axial rotation / the subtalar joint?
2. Which femoral axial rotation should be the standing reference: the rig's, or the hinge reconstruction (9° external)?
3. Is 120–122° hip flexion with 41–45° trunk pitch plausible at 340–390 mm pelvis drop? How much should the lumbar spine contribute?
4. Expected tibial internal rotation vs knee flexion in a closed-chain squat (to replace the free, weakly regularised u)?

**TRAINER**
00. (v5c) Stance for the reference heels-down squat: heel-centre distance (hip-width ≈19 cm vs rig ≈40 cm) and toe-out?
0a. (v4j) Is exact knee-over-foot-line tracking required, or may the knee drift laterally ("knees out"), and by how much (mm or degrees from the foot line) at the bottom of a heels-down squat?
0. (v4i) Do you have rearfoot eversion (calcaneus vs tibia) and tibial axial rotation trajectories vs depth for a heels-down squat (marker data or literature)? They are needed as the coupling rule for the foot.
1. What exactly is the 374 mm "bottom depth" in s07 (which marker, relative to what)? Trunk pitch and knee flexion at the bottom, to compare with v4b (knee 91–100°, trunk 41–45°).
2. Is a standing-relative shank excursion of 19–21° an acceptable target, or should the trainer model aim at the s07 22–23°?

**QA**
- Replay `reproduce.sh` (v4b/v4c). Acceptance values: `results/envelope_{r,l}.json` (limits above); `results/squat_depth.json` (drop 339/392 mm); `results/squat_contacts.json` (femur–tibia min ≥ 0.6 mm, no extra-articular hip contact at neutral rotation).

**Codex** (PR #8; no new `@codex` calls without the owner's approval)
- Optional harness additions: a second right-side row (sub-voxel closure tolerance or calcaneus-rigid forefoot anchor); relabel the symmetric-on-donor row as a negative control; add subtalar values to the limits table.

## 5. Next steps (re-prioritised for the whole-body squat)

1. **Interface for the whole-body squat — done for v5d:** `results/squat_frames_v5d.json` (87 frames, 4.5 s cycle; femur matrices reproduce the reported hip centres to 0.0000 mm; left matrices det +1). Publish `results/squat_frames_v5d.json`, a stable per-frame schema for visualisation and for the spine/upper-body work:
   - pelvis pose, trunk pitch target, lumbar share;
   - hip, knee and ankle angles;
   - all lower-limb bone matrices, both legs;
   - COM, pelvis drop and contact margins.

   Codex consumes it; the v5d result is the first version.
2. ~~**Heel roll, time-boxed**~~ (v6: negative; v5d frozen). Previously: share the heel roll with the TMT twist (`chain_tmt.py`), aiming at midtarsal ≤ 15°. Whatever the result, the mechanism version is frozen afterwards; remaining deviations are documented, not chased.
3. ~~**Ascent and timing**~~ (cosine-eased descent/hold/ascent is in `squat_frames_v5d.json`). Previously: a smooth descent/ascent time profile (0 → bottom → 0) with joint velocities, so the visual squat is continuous rather than a pose list.
4. **Trunk/pelvis coupling — MVP-11 candidate (2026-12-07, Claude implementation lead):** `analysis/lumbopelvic.py` → `results/lumbopelvic_r5.json` (schema `claude-lumbopelvic/1`). The pelvis follows the r5 rule (0.95 × trunk) up to a peak at ≈65% of descent, then retroverts by 1° (pelvis 16.3° peak / 15.3° bottom vs 21.8° in 95/5). The lumbar flexion comes from the balance condition and rises late to 12.3° at the bottom. Thorax pitch at the bottom: 27.7°. Hip flexion max 99.2° vs 105.7°. Extra-articular femur–pelvis clearance 9.5 mm vs 7.4 mm (CT meshes). All 11 built-in tests pass; the 95/5 control is reproduced exactly. **Next:** integration contract with Codex (pelvis pitch about the bilateral hip axis + per-level lumbar angles); then the shoulder-girdle module (WORKSTREAM item 2).
5. ~~**Patella for the visual squat**~~ — done: `analysis/patella.py`, `results/squat_frames_v5d_r3.json` (r4: dense keyframes, 337 frames, midpoint interpolation knee gap 0.0097 mm vs 0.131 mm in r3; r3: bilateral whole-body COM, z=0; patella rotates about the knee axis with radial seating at the reference 1.5 mm patellofemoral clearance and a constant 60.2 mm patellar tendon; patellar flexion ≈ 0.82–0.9 × knee flexion). r2 also fixes the non-monotonic time stamps found by ENGINEER (repeated transition frame removed). **Next:** pelvis/lumbar share from Codex's spine model once available; meanwhile support Codex visualisation requests.
6. **Later:** MTP joints, adapter integration (only with owner approval).
