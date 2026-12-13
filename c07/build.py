"""Retarget the exact c05 replay in solver world. Run in the candidate checkout."""
import bisect
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

SOURCE = "30e58d4082af49b1647e159bde86184be10ba068"
BASE = "3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c"
PREFIX = "experiments/ankle-recalibration/results/"


def blob(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"])


LOWER = "9ac9c89ccf5bf45157ca49bfce58f40f0cced02f"
UPPER = "eedef776b13b8c27151698ec2cf9e58aa9085359"

def source(name):
    commit = LOWER if name.startswith("squat_frames_glideB") else UPPER if name.endswith("glideB") else SOURCE
    raw = blob(commit, PREFIX + name + ".json")
    if commit == LOWER: assert hashlib.sha1(b"blob %d\0"%len(raw)+raw).hexdigest()=="8359dfa070fdf9c068b50ee1ee4e4c1908fe7d41"
    return json.loads(raw)


def pose_change(matrix, old_anchor, new_anchor, angle):
    rotation = Rotation.from_euler("z", angle, degrees=True).as_matrix()
    result = matrix.copy()
    result[:3, :3] = rotation @ matrix[:3, :3]
    result[:3, 3] = new_anchor + rotation @ (matrix[:3, 3] - old_anchor)
    return result


def midhip(row):
    pelvis = row["pelvis"]
    return np.mean([pelvis["hip_centre_right"], pelvis["hip_centre_left"]], axis=0)


def build(output):
    legs = source("squat_frames_glideB")
    arms = {r["t"]: r for r in source("trunk_arms_glideB")["rows"] if r["schedule"] == "arms_forward_ramp"}
    lumbar = {r["t"]: r for r in source("lumbopelvic_glideB")["rows"]["control_95_5"]}
    times = [r["t"] for r in legs["frames"]]
    assert len(times) == len(set(times)) == 329 and set(times) == arms.keys() == lumbar.keys()
    old_legs = source("squat_frames_v5d_r5")["frames"]
    old_arms = {r["t"]: r for r in source("trunk_arms_r5")["rows"] if r["schedule"] == "arms_forward_ramp"}
    old_lumbar = {r["t"]: r for r in source("lumbopelvic_r5")["rows"]["control_95_5"]}
    archive = zipfile.ZipFile(io.BytesIO(blob(BASE, "frontal-chain-c05/squat-r5-frontal-c05.zip")))
    script = archive.read("replay-data.js").decode()
    data = json.loads(script[script.index("{"):script.rindex("}")+1])
    old = data["frames"]
    clock = [r["t"] for r in old]
    assert clock == [r["t"] for r in old_legs] and set(clock) == old_arms.keys() == old_lumbar.keys()
    frames = []
    for row in legs["frames"]:
        t = row["t"]
        i = max(0, bisect.bisect_right(clock, t)-1)
        j = min(i+1, len(clock)-1)
        start = old[i].get("holdUntil", clock[i])
        u = max(0, (t-start)/(clock[j]-start)) if j != i else 0
        def mix(x, y):
            return (1-u)*np.array(x) + u*np.array(y)
        def control(field):
            return mix(old_lumbar[clock[i]][field], old_lumbar[clock[j]][field])
        lp = lumbar[t]
        arm = arms[t]
        assert arm["drop_mm"] == lp["drop_mm"] == row["pelvis_drop_mm"]
        assert abs(lp["drop_mm"]-row["pelvis_drop_mm"]) < 1e-7 and arm["hold_until"] == row.get("hold_until")
        matrices = []
        for k, mesh in enumerate(data["meshes"]):
            if k < 42:
                bones = row["bones_left" if mesh["mirrorZ"] else "bones_right"]
                matrices.append(bones.get(mesh["geometry"], bones["forefoot"]))
                continue
            a, b = (np.array(old[n]["matrices"][k]).reshape(4,4).T for n in (i,j))
            m = a.copy()
            if u:
                # Some registrations include scale. Preserve it during rigid interpolation.
                scales = [np.linalg.norm(x[:3,:3], axis=0) for x in (a,b)]
                for x, scale in zip((a,b), scales):
                    if np.linalg.det(x[:3,:3]) < 0: scale[0] *= -1
                rotations = Rotation.from_matrix([x[:3,:3]/s for x,s in zip((a,b),scales)])
                m[:3,:3] = Slerp([0,1], rotations)(u).as_matrix()*mix(*scales)
                m[:3,3] = mix(a[:3,3], b[:3,3])
            hip0 = mix(midhip(old_legs[i]), midhip(old_legs[j]))
            hip1 = midhip(row)
            group = mesh["group"]
            body = json.loads(mesh["id"])[2]
            if group == "pelvis" or body == "sacrum":
                m = pose_change(m, hip0, hip1, control("pelvis_pitch_deg")-lp["pelvis_pitch_deg"])
            else:
                fraction = 1.
                if body.startswith("lumbar"):
                    level = int(body[-1])
                    fraction = sum(list(lp["lumbar_levels_deg"].values())[:6-level])/lp["lumbar_flex_deg"] if lp["lumbar_flex_deg"] else (6-level)/5
                def anchor(record, frac):
                    return np.r_[record["S1"],0.]*(1-frac) + np.r_[record["L1"],0.]*frac
                old_anchor = mix(anchor(old_lumbar[clock[i]],fraction),anchor(old_lumbar[clock[j]],fraction))
                angle = control("pelvis_pitch_deg")-lp["pelvis_pitch_deg"] + fraction*(control("lumbar_flex_deg")-lp["lumbar_flex_deg"])
                new_anchor = anchor(lp,fraction)
                if group in ("arm","hand"):
                    old_anchor = np.r_[control("shoulder"),0.]
                    new_anchor = np.r_[lp["shoulder"],0.]
                    angle = arm["shoulder_flexion_deg"]-mix(*[old_arms[clock[n]]["shoulder_flexion_deg"] for n in (i,j)])
                m = pose_change(m,old_anchor,new_anchor,angle)
            matrices.append(m.T.ravel().tolist())
        f = dict(t=t,phase=row["direction"],matrices=matrices,pelvisDropMm=row["pelvis_drop_mm"],kneeFlexDeg=row["joints"]["knee_flex_deg"],patellaFlexDeg=row["joints"]["patellar_flexion_deg"],trunkDeg=lp["trunk_up_deg"],lumbarFlexDeg=lp["lumbar_flex_deg"],pelvisPitchDeg=lp["pelvis_pitch_deg"])
        if row.get("hold_until"): f["holdUntil"] = row["hold_until"]
        frames.append(f)
    data.update(frames=frames,sourceCommit=LOWER,floorY=legs["floor"]["y_m"])
    report = dict(base=BASE,source=LOWER,upper=UPPER,frames=len(frames),floorY=data["floorY"],meshCount=len(data["meshes"]),depthMm=max(f["pelvisDropMm"] for f in frames),method="c05 timestamp interpolation and sagittal landmark retarget; control_95_5")
    with zipfile.ZipFile(output,"w") as out:
        for info in archive.infolist():
            content = archive.read(info)
            if info.filename == "replay-data.js": content = ("window.CT_REPLAY = "+json.dumps(data,separators=(",",":"),allow_nan=False)+";\n").encode()
            if info.filename == "index.html": content = content.replace(b"v5d r5","c07 · B · 423.759 мм · diagnostic".encode())
            if info.filename == "mvp-report.json": content = json.dumps(report,indent=2).encode()
            out.writestr(info,content)
    print(hashlib.sha256(Path(output).read_bytes()).hexdigest())


if __name__ == "__main__":
    build(sys.argv[1])
