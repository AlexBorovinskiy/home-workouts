"""Read pinned JSON and run only the pure c07s.chain arithmetic. No build or playback."""
import hashlib
import json
import math
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = "e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2"
SOURCE = "37f43f8822f8504c379a03f24c4a7acb0d34f2b9"
CANDIDATE = "ed0ab1046bb63dfeac2b2026f105e601ff4d1996"
LP2 = "351056eaf4c4eb79d40ecbb97710575cc221efc3"
PREFIX = "experiments/ankle-recalibration/results/"
POINTS = ("S1", "L1", "shoulder", "hand")
ANGLES = ("pelvis_pitch_deg", "lumbar_flex_deg", "trunk_up_deg", "hip_flex_deg")
LEVELS = ("L5-S1", "L4-L5", "L3-L4", "L2-L3", "L1-L2")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def blob(commit, path, expected):
    raw = subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob",
                                   f"{commit}:{path}"], cwd=ROOT)
    check(hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == expected, path)
    return raw


def inputs():
    for path, oid in [("c07s/build.py", "57a85e6f76ebe2c05604f8e9fc08a3c0182d13a8"),
                      ("c07/build.py", "9a1cdedae75e81605f4aa693a321f2a4ea0748ad")]:
        check((ROOT / path).read_bytes() == blob(BASE, path, oid), path)
    import build  # sibling c07s/build.py, also imports c07/build.py
    check(Path(build.__file__).resolve() == ROOT / "c07s/build.py", "builder path")
    manifest = json.loads(blob(BASE, "c07s/manifest.json", "4e9c2f235b75bb4734801c62dca6fcb19c9bb161"))
    check(build.PIN == manifest["source"] == SOURCE and build.BLOBS == manifest["blobs"], "pin")
    check(tuple(build.LEVELS) == LEVELS and build.base.PREFIX == PREFIX, "convention")
    data = {}
    for name, oid in build.BLOBS.items():
        path = PREFIX + name + "_glideBs3.json"
        raw = blob(SOURCE, path, oid)
        check(raw == blob(CANDIDATE, path, oid), path)
        data[name] = json.loads(raw)
    old = data["lumbopelvic"]
    new = json.loads(blob(CANDIDATE, PREFIX + "lumbopelvic_glideBs3_lp2.json", LP2))
    for k in ("schema", "source", "frame"):
        check(old[k] == new[k], k)
    check(old["schema"] == "claude-lumbopelvic/1", "schema")
    check(old["source"]["frames"] == "results/squat_frames_glideBs3.json" and
          old["source"]["trunk"] == "results/trunk_arms_glideBs3.json", "LP provenance")
    check(old["rows"]["control_95_5"] == new["rows"]["control_95_5"], "control")
    params = old["params"]
    check(new["params"] == dict(params, candidate=dict(params["candidate"], PEL_SHARE=1., R=.5)), "params")
    legs, arms = data["squat_frames"], data["trunk_arms"]
    check(legs["floor"]["y_m"] == manifest["floorY"] and manifest["frames"] == 481, "manifest")
    check(arms["lengths"]["arm_length_m"] == .62 and params["geometry"]["lumbar_len_m"] == .17, "metres")
    check(manifest["arm"] == "arms_forward_ramp" and manifest["lumbar"] == "candidate", "selection")
    ramp = [x for x in arms["rows"] if x["schedule"] == manifest["arm"]]
    return build.chain, legs["frames"], ramp, old, new


def vector(v, n):
    return isinstance(v, list) and len(v) == n and all(type(x) in (int, float) and math.isfinite(x) for x in v)


def validate(legs, ramp, rows):
    check(len(legs) == len(ramp) == len(rows) == 481, "length")
    depth = max(x["pelvis_drop_mm"] for x in legs)
    for i, (leg, arm, lp) in enumerate(zip(legs, ramp, rows, strict=True)):
        check(lp["t"] == leg["t"] == arm["t"] and (i == 0 or lp["t"] > rows[i - 1]["t"]), f"time {i}")
        check(all(x.get("hold_until") == (2.5 if i == 240 else None) for x in (leg, arm, lp)), f"hold {i}")
        check(leg["direction"] == arm["direction"] == lp["direction"] ==
              ("descent" if i <= 240 else "ascent"), f"phase {i}")
        check(leg["pelvis_drop_mm"] == arm["drop_mm"] == lp["drop_mm"] and
              lp["s"] == lp["drop_mm"] / depth, f"depth {i}")
        check(lp["theta_target_deg"] == arm["trunk_pitch_deg"] and
              arm["shoulder_flexion_deg"] == 90 * lp["drop_mm"] / depth, f"ramp {i}")
        check(all(vector(lp[k], 2) for k in POINTS) and
              all(vector(arm[k], 3) and arm[k][2] == 0 for k in ("shoulder", "hand")), f"anchors {i}")
        right, left = (leg["pelvis"]["hip_centre_" + side] for side in ("right", "left"))
        check(vector(right, 3) and vector(left, 3) and right[:2] == left[:2] and
              right[2] == -left[2], f"midhip {i}")
        levels = lp["lumbar_levels_deg"]
        check(set(levels) == set(LEVELS) and vector(list(levels.values()), 5), f"levels {i}")
        check(all(math.isfinite(v) for k, v in lp.items() if k.endswith(("_deg", "_mm"))
                  and k != "lumbar_levels_deg"), f"finite {i}")
        for side in ("bones_left", "bones_right"):
            check(leg[side].keys() == legs[0][side].keys() and len(leg[side]) == 7 and
                  all(vector(v, 16) for v in leg[side].values()), f"matrix shape {i}")
            check(leg[side]["forefoot"] == legs[0][side]["forefoot"], f"forefoot {i}")
    check([rows[i]["t"] for i in (0, 240, 480)] == [0., 2., 4.5] and
          rows[240]["s"] == 1 and rows[241]["t"] > 2.5, "bottom")
    for i in range(240):
        check(rows[i]["t"] + rows[480 - i]["t"] == 4.5, f"time pair {i}")
        for stream in (legs, ramp, rows):
            a, b = stream[i], stream[480 - i]
            check(dict(a, t=b["t"], direction=b["direction"]) == b, f"return {i}")


def controls(legs, ramp, rows):
    rejected = []
    for i, reason in [(239, "time"), (240, "hold"), (241, "levels")]:
        bad = rows.copy()
        bad[i] = dict(rows[i])
        if reason == "time":
            bad[i]["t"] += .001
        elif reason == "hold":
            del bad[i]["hold_until"]
        else:
            bad[i]["lumbar_levels_deg"] = dict(rows[i]["lumbar_levels_deg"])
            del bad[i]["lumbar_levels_deg"]["L3-L4"]
        try:
            validate(legs, ramp, bad)
        except ValueError as exc:
            check(str(exc) == f"{reason} {i}", f"unexpected rejection {exc}")
            rejected.append(str(exc))
        else:
            raise ValueError(f"missed {reason} control")
    return rejected


def measure(chain, legs, ramp, doc):
    rows, params = doc["rows"]["candidate"], doc["params"]
    validate(legs, ramp, rows)
    geom = params["geometry"]
    errors = []
    for leg, arm, r in zip(legs, ramp, rows, strict=True):
        levels = r["lumbar_levels_deg"]
        check(all(levels[k] == params["level_weights"][k] * r["lumbar_flex_deg"]
                  for k in LEVELS), "level split")
        end = chain(r, geom)[-1][1][:2]  # actual rotate-then-advance helper
        pitch = r["pelvis_pitch_deg"]
        upper = r["trunk_up_deg"]
        theta = math.radians(arm["shoulder_flexion_deg"])
        predicted = (r["shoulder"][0] + .62 * math.sin(theta),
                     r["shoulder"][1] - .62 * math.cos(theta))
        # Check signs independently of the chain and of the absolute standing pitch.
        x, y = geom["S1_rel_hip_m"]
        c, s = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
        hx, hy = leg["pelvis"]["hip_centre_right"][:2]
        dx, dy = (v - u for u, v in zip(r["L1"], r["shoulder"]))
        arm_vector = [arm["hand"][j] - arm["shoulder"][j] for j in (0, 1)]
        lp_vector = [r["hand"][j] - r["shoulder"][j] for j in (0, 1)]
        errors.append((math.dist(end, r["L1"]), math.dist(predicted, r["hand"]),
                       math.dist((hx + c*x + s*y, hy - s*x + c*y), r["S1"]),
                       abs(upper - math.degrees(math.atan2(dx, dy))),
                       abs(upper - (pitch + sum(levels.values()) + r["thoracic_flex_deg"])),
                       math.dist(arm_vector, lp_vector)))
    e = list(map(max, zip(*errors)))
    check(e[0] < 1e-12 and e[1] < 1e-8, "build.py L1/hand")
    peak = max(range(241), key=lambda i: rows[i]["pelvis_pitch_deg"])
    k = "lumbar_flex_deg"
    brackets = [i for i in range(240) if rows[i][k] * rows[i + 1][k] < 0]
    ctrl = doc["rows"]["control_95_5"]
    return dict(params=params["candidate"], peak_i_time_depth_fraction_deg=[
                    peak, rows[peak]["t"], rows[peak]["s"], rows[peak]["pelvis_pitch_deg"]],
                lumbar_sign_brackets=[[i, i + 1] for i in brackets],
                pelvis_after_peak_drop_deg=rows[peak]["pelvis_pitch_deg"] -
                    min(x["pelvis_pitch_deg"] for x in rows[peak:241]),
                max_hip_input_deg=max(x["hip_flex_deg"] for x in rows),
                max_error=dict(zip(("L1_m", "hand_m", "S1_m", "upper_axis_deg", "angle_sum_deg",
                                    "arm_vector_m"), e, strict=True)),
                max_step_deg=max(abs(x[k] - y[k]) for x, y in zip(rows, rows[1:]) for k in ANGLES[:3]),
                max_abs_input_com_residual_mm=max(abs(x["com_residual_mm"]) for x in rows),
                max_hand_vs_control_mm=max(1000 * math.dist(x["hand"], y["hand"])
                                           for x, y in zip(ctrl, rows, strict=True)),
                file_tests_only=doc["tests"])


def delta(a, b, k):
    return [1000 * (y - x) for x, y in zip(a[k], b[k], strict=True)]


def link_rotation_delta(a, b):
    # Rz = reference - pitch. The constant reference and dir0 cancel between LPs.
    rz = a["pelvis_pitch_deg"] - b["pelvis_pitch_deg"]
    result = {}
    for level in LEVELS:
        rz += a["lumbar_levels_deg"][level] - b["lumbar_levels_deg"][level]
        result[level] = rz
    return result


def comparison(old, new, ramp):
    pairs = list(zip(old, new, strict=True))
    check(all(a.keys() == b.keys() for a, b in pairs), "LP row schema")
    metrics = {}
    for k in ANGLES + POINTS:
        values = [b[k] - a[k] if k in ANGLES else math.hypot(*delta(a, b, k)) for a, b in pairs]
        i = max(range(len(values)), key=lambda j: abs(values[j]))
        metrics[k] = dict(i=i, signed_deg_or_norm_mm=values[i],
                          rms=math.sqrt(math.fsum(v*v for v in values) / len(values)))
    samples = []
    for i in (0, 18, 19, 60, 105, 106, 120, 161, 181, 239, 240, 241, 480):
        a, b = pairs[i]
        samples.append([i, a["t"], ramp[i]["shoulder_flexion_deg"], a["theta_target_deg"],
                        *[r[k] for k in ANGLES for r in (a, b)], *delta(a, b, "hand")])
    return dict(peaks_and_key_rms=metrics, bottom_xy_mm={k: delta(*pairs[240], k) for k in POINTS},
                bottom_link_delta_rz_deg=link_rotation_delta(*pairs[240]),
                max_hand_minus_shoulder_shift_mm=max(math.dist(delta(a, b, "hand"), delta(a, b, "shoulder"))
                                                     for a, b in pairs),
                opposite_lumbar_sign_keys=sum(a["lumbar_flex_deg"] * b["lumbar_flex_deg"] < 0 for a, b in pairs),
                columns=["i", "t_s", "ramp_deg", "target_deg",
                         *[k + "_" + v for k in ANGLES for v in ("old", "lp2")], "hand_dx_mm", "hand_dy_mm"],
                samples=samples)


if __name__ == "__main__":
    chain, legs, ramp, old, new = inputs()
    a, b = old["rows"]["candidate"], new["rows"]["candidate"]
    result = dict(build=BASE, source=SOURCE, candidate=CANDIDATE, lp2_blob=LP2,
                  baseline=measure(chain, legs, ramp, old), lp2=measure(chain, legs, ramp, new),
                  matched_keys=len(a), return_pairs=len(a) // 2, depth_mm=a[240]["drop_mm"],
                  hold_s=[a[240]["t"], a[240]["hold_until"]], rejected=controls(legs, ramp, b),
                  lp2_minus_baseline=comparison(a, b, ramp))
    print(json.dumps(result, allow_nan=False, separators=(",", ":")))
