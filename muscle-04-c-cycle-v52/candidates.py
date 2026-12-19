"""Turn the actual baseline rankings into a finite, hash-locked list before refinement."""
import json

from base52 import HEADS, HERE, require, sha, location
from read_full import PRIOR
from read_windows import Windows
from screen_cycle import EARLIER, rank_triplets, write
from drift import rank
from timeline import key, mid
from plates_cycle import TITLE
import os


def ranked(screen, k, phase, group, signal, domain, position):
    if group == "triplets":
        rows = rank_triplets(screen["ranks"], signal, domain, phase, k)
        row = rows[position]
        i, side = row["index"], row["half"]
        ids = ["h5" if i == 154 else key(i), mid(i), key(i+1)]
        pair = ids[side:side+2]
    else:
        require(group in ("drift", "full_drift", "transfer"), "rank-family")
        rows = rank(screen[group], signal, domain, phase, k)
        row = rows[position]
        pair = row["pair"]
    return row, pair


def anchor(screen, row, pair, head, faces):
    """Track a retained reverse probe that changes whether it addresses the selected corner."""
    obs = screen["motion"][">".join(pair)]["decisions"][head]
    if obs is None:
        return None
    matches = []
    for it, master, idx, f, g, x, y in obs["reverse"]:
        if (row["id"] in faces[f]) != (row["id"] in faces[g]):
            strength = x if row["id"] in faces[f] else y
            matches.append((strength, -it, master, idx))
    if not matches:
        return None
    depth, it, master, idx = max(matches)
    return [-it, master, idx]


def choose(screen, source_sha, topology, choices, splits):
    tracks = {}
    for phase in ("down", "up"):
        for head, label, group, metric, domain, position in choices:
            row, pair = ranked(screen, head, phase, group, metric, domain, position)
            require(row["index"] not in EARLIER and row["value"] > 0, "positive-new-interval")
            signal = "normal" if metric == "normal" else "local"
            name = "_".join((phase, TITLE[head], label))
            probe = row.get("probe") or anchor(screen, row, pair, head, topology[head])
            alias = next((t for t in tracks.values() if t["head"] == head and t["id"] == row["id"]
                          and t["pair"] == pair and t["signal"] == signal and t["probe"] == probe), None)
            reason = dict(label=label, group=group, metric=metric, domain=domain, rank=position+1,
                          value=row["value"])
            if alias is not None:
                alias["reasons"].append(reason)
                continue
            require(name not in tracks, "nonunique-tag")
            tracks[name] = dict(head=head, index=row["index"], id=row["id"], slot=row["slot"], pair=pair,
                                phase=phase, signal=signal, probe=probe, reasons=[reason])
    return dict(signature=screen["signature"], screen=source_sha, splits=splits, tracks=tracks)


def freeze(choices, splits):
    root = location()
    require((root/"baseline.json").exists() and not (root/"cycle.json").exists(), "selection-phase")
    raw = (root/"screen.json").read_bytes()
    screen = json.loads(raw)
    w = Windows(os.environ["PRIOR52"], PRIOR)
    topology = {k: w.surface("k000", k, "C")["F"] for k in HEADS}
    chosen = choose(screen, sha(raw), topology, choices, splits)
    digest = write(root/"selection.json", chosen)
    lock = HERE/"selection.sha256"
    if not lock.exists():
        lock.write_text(digest+"\n")
    require(lock.read_text() == digest+"\n", "changed-selection")
    print("locked", digest, len(chosen["tracks"]), flush=True)
    for name, entry in chosen["tracks"].items():
        print(name, entry["pair"], entry["id"], entry["probe"], entry["reasons"][0]["value"])
    return chosen
