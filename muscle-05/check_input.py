"""Private seek2 source check. Output contains no positions, full labels or file paths."""
import argparse
import json
from pathlib import Path
import re
from zipfile import BadZipFile

import numpy as np

from ligament import rejected_chord
from seek2 import B_REPLAY, SEEK2, SOURCE, InputError, Seek2, sample_plan


# Search explicit mesh and geometry labels. A name match is not a segmentation.
SUPPORT = {
    "pelvis": r"pelvis|hip bone|os coxae|hemipelvis",
    "ilium": r"ilium", "ischium": r"ischium", "pubis": r"pubis",
    "sacrum": r"sacrum|os sacrum", "coccyx": r"coccyx|coccygeal|os coccygis",
    "femur": r"femur", "patella": r"patella", "tibia": r"tibia", "fibula": r"fibula",
    "iliotibial_tract": r"iliotibial (?:band|tract)|it band|itb",
    "thoracolumbar_fascia": r"thoracolumbar fascia|thoraco lumbar fascia|tlf",
    "sacrotuberous_ligament": r"sacrotuberous ligament|ligamentum sacrotuberale",
    "patellar_ligament": r"patellar (?:ligament|tendon)|ligamentum patellae",
}


def find_labels(meshes):
    """Report only positive name matches. Unlabelled or confluent parts stay unresolved."""
    names = [re.sub("[^a-z0-9]+"," ",(m["id"]+" "+m["geometry"]).lower()) for m in meshes]
    result = {}
    for part, pattern in SUPPORT.items():
        match = re.compile(r"\b(?:"+pattern+r")\b")
        slots = [i for i,name in enumerate(names) if match.search(name)]
        result[part] = dict(slots=slots, status="label match" if slots else "no separate label found")
    return result


def pelvic_motion(poses):
    """Compare sacrum and both pelvic slots. Never transfer an attachment.

    Equal world matrices and identical motion from standing are distinct. A
    fixed local bind offset changes the former but cancels in the latter.
    Compare relative transport at floating-point roundoff, not a tissue tolerance.
    """
    def compare(i,j):
        a,b=poses[:,i],poses[:,j]
        same=np.all(a==b,axis=(-2,-1))
        da=a@np.linalg.inv(a[0])
        db=b@np.linalg.inv(b[0])
        magnitude=max(1.,np.abs(da).max(),np.abs(db).max())
        bound=64*np.finfo(float).eps*magnitude*max(np.linalg.cond(a[0]),np.linalg.cond(b[0]))
        match=np.all(np.abs(da-db)<=bound,axis=(-2,-1))
        def first(flag):
            return None if flag.all() else int(np.flatnonzero(~flag)[0])
        return dict(slots=[i,j],keys=len(a),equalMatrixKeys=int(same.sum()),
                    firstDifferentMatrixKey=first(same),
                    sameMotionFromStandingKeys=int(match.sum()),
                    firstDifferentMotionKey=first(match))
    return {"pairs":[compare(107,127),compare(107,128),compare(127,128)],
            "scope":"stored B keys, roundoff only, attachment and interpolation UNKNOWN"}


def check(path):
    model = Seek2(path)
    return dict(code=SOURCE, sourceSha256=SEEK2, size=len(model.raw), replayBSha256=B_REPLAY,
                keys=len(model.frames), hold=[model.frames[285]["t"],model.frames[285]["holdUntil"]],
                returnS=model.frames[-1]["t"], slots=len(model.meshes),
                formats=model.inventory, sampleCount=len(sample_plan(model.frames)),
                meshLabelSearch=find_labels(model.meshes),sacrumVsPelvis=pelvic_motion(model.poses),
                patellarWrongParentMaxMm=model.negative, rejectedChord=rejected_chord(model),
                donorAttachments="UNKNOWN", scope="source checks only, no visual or release verdict")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("seek2",type=Path)
    try:
        summary = check(cli.parse_args().seek2)
    except InputError as exc:
        cli.error(str(exc))
    except (OSError,ValueError,TypeError,KeyError,IndexError,BadZipFile) as exc:
        cli.error("source check failed ("+type(exc).__name__+")")
    print(json.dumps(summary,ensure_ascii=False,allow_nan=False,indent=2))
