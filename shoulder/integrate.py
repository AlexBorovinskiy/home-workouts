"""SHOULDER-01 · private offline comparison. From the root of this checkout:

  umask 077
  python3 -I -B shoulder/integrate.py neutral "$CONTROL" "$PRIVATE/neutral.json"
  python3 -I -B shoulder/integrate.py build "$CONTROL" "$PRIVATE/neutral.json" \
      --sha256 "$PAYLOAD_SHA256" --mode B --out "$PRIVATE/new-bundle"
  python3 -I -B shoulder/test_integrate.py

Use Python 3.11+, NumPy and Node with the six exact registration blobs described
in PHASE_COMPARE.md. --sources can point to a private directory of these files.
The first command prints the neutral input digest. For a different payload use
an independently confirmed digest from its author. Do not edit a neutral input
into a candidate. The signed-off source and meaning of the input are external
to this engineering check. No shoulder landmarks are inferred here.

Issue 3 #7809709734, interchange #7809833957. A file is a single UTF-8 JSON
object with exactly the fields in neutral(). kind is neutral, sensitivity or
coupled. Supply full sourceCommit, inputs (name to blob or SHA-256), nonempty
assumptions and a balance statement. Each frame carries t in seconds, phase,
pelvisDropMm, trunkDeg and lumbarFlexDeg. Only key 240 has holdUntil, at 2.5 s.
Each delta contains T, L1 to L5 and both L and R with C, S, H, radius, ulna, K.
Every value is a rigid 16-number column-major world delta at this key, acting
on a column vector in metres. +X forward, +Y up, +Z right. D = Wnew @ inv(Wold).
Apply D @ Mbase once to each named local-to-world mesh transform. The parent is
already included. K transports the whole hand. No additional parity transform.
The original 481 keys and A/B pause modes are shared. Choose a single mode
per diagnostic report. Keep ALL generated files outside Git and private.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
COMPARATOR = "1a1f7c53ca3029fbc80fbd8934b39fa19e8d3c1d"
HELPERS = {
    "phase_inputs.py": "d530032726951d29bc669e0f68328a1faab5acea",
    "phase_trs.cjs": "05a66d1e9c13ed7366d3820ec52dfa4db107c797",
    "compare.py": "78677fa987e3ebc9e1a82a9571c72aec207caf5e",
}


def check_helpers():
    for name, oid in HELPERS.items():
        data = (HERE/name).read_bytes()
        if hashlib.sha1((f"blob {len(data)}\0").encode()+data).hexdigest() != oid:
            raise SystemExit("Restore the comparator at " + COMPARATOR)


check_helpers()
sys.path.insert(0, str(HERE))
import compare as phase
import phase_inputs as src
from phase_inputs import need, sha

SCHEMA = "shoulder01.coupled/1"
KINDS = ("neutral", "sensitivity", "coupled")
COUNT = 481
CLOCK = "64e883f9b709a7bc312d506d0d467c5ff775e945896968d25011266d96c8dbb0"
INPUTS = dict(lower="a32b4f95139f226bc43dcde38c171bcc09d69156",
              ramp="8bdba06ec201bf730e5530a4a7f48571bb10c9a9",
              lp2="bf1dc4766cb3c434503455a8b8e091ce81eee452")
ROOT = {"T": (*range(108, 127), *range(133, 160)),
        **{f"L{i}": (101+i,) for i in range(1, 6)}}
SIDES = {
    "L": dict(C=(129,), S=(130,), H=(42,), radius=(43,), ulna=(44,), K=tuple(range(45, 72))),
    "R": dict(C=(131,), S=(132,), H=(72,), radius=(73,), ulna=(74,), K=tuple(range(75, 102))),
}
FROZEN = (*src.LOWER, *src.PELVIS)
GROUPS = [((key,), slots) for key, slots in ROOT.items()] + [
    ((side, key), slots) for side, group in SIDES.items() for key, slots in group.items()]
need(sorted([*FROZEN, *(i for _, slots in GROUPS for i in slots)]) == list(range(160)), "partition")
AXES = ("trunkDeg", "lumbarFlexDeg")
CLOCK_KEYS = ("t", "phase", "pelvisDropMm", "holdUntil")
IDENTITY = np.eye(4).ravel().tolist()
PREFIX = b"window.CT_REPLAY = "
INDEX = "75ef3967958504e4f8a411583840b359224365a1aa639e0ee80e22ce0401d5ff"


def encode(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False).encode()


def timing(f):
    return {k: f[k] for k in CLOCK_KEYS if k in f}


def neutral(frames):
    def row(f):
        d = {k: IDENTITY.copy() for k in ROOT}
        for side, parts in SIDES.items():
            d[side] = {k: IDENTITY.copy() for k in parts}
        return {**timing(f), **{k: f[k] for k in AXES}, "delta": d}
    return dict(schema=SCHEMA, kind="neutral", baseReplaySha256=src.REPLAY,
                sourceCommit=src.ADAPTER, inputs=INPUTS.copy(),
                assumptions=["Identity only. No new shoulder motion or landmark."],
                balance="Unchanged control. No recomputation.", frames=[row(f) for f in frames])


def shape(doc, frames):
    need(isinstance(doc, dict) and set(doc) == {"schema", "kind", "baseReplaySha256",
         "sourceCommit", "inputs", "assumptions", "balance", "frames"}, "payload-fields")
    need(doc["schema"] == SCHEMA and doc["baseReplaySha256"] == src.REPLAY
         and doc["kind"] in KINDS, "interchange-or-replay")
    need(isinstance(doc["sourceCommit"], str) and re.fullmatch("[0-9a-f]{40}", doc["sourceCommit"])
         and isinstance(doc["inputs"], dict) and doc["inputs"]
         and all(k.strip() and isinstance(v, str) and re.fullmatch("[0-9a-f]{40}([0-9a-f]{24})?", v)
                 for k, v in doc["inputs"].items()), "source-and-input-pins")
    need(isinstance(doc["assumptions"], list) and doc["assumptions"]
         and all(isinstance(s, str) and s.strip() for s in [*doc["assumptions"], doc["balance"]]),
         "missing-assumptions-or-balance-status")
    fs = doc["frames"]
    need(isinstance(fs, list) and len(fs) == len(frames) == COUNT, "481-keys-required")
    schedule = phase.schedule(frames)
    need(schedule["bottom"] == 240 and schedule["hold2to2p5"], "reference-hold")
    for a, b in zip(frames, fs, strict=True):
        need(isinstance(b, dict) and set(b) == {*timing(a), *AXES, "delta"}
             and timing(b) == timing(a) and all(phase.number(b[k]) for k in (*AXES, "t", "pelvisDropMm"))
             and ("holdUntil" not in b or phase.number(b["holdUntil"])), "key-phase-depth-or-hold")
        d = b["delta"]
        need(isinstance(d, dict) and set(d) == {*ROOT, *SIDES}
             and all(isinstance(d[s], dict) and d[s].keys() == parts.keys()
                     for s, parts in SIDES.items()), "missing-or-extra-group")


def transforms(doc, frames):
    """Use the original comparator's proper-rotation and layout checks on all deltas."""
    shape(doc, frames)
    packed = []
    for f in doc["frames"]:
        d = f["delta"]
        row = [d[path[0]] if len(path) == 1 else d[path[0]][path[1]] for path, _ in GROUPS]
        need(all(isinstance(m, list) and len(m) == 16 and all(phase.number(x) for x in m)
                 for m in row), "invalid-rigid-delta")
        packed.append(row)
    values = np.asarray(packed, dtype=float)
    # Validate the same 160-slot shape and the same format epsilon as phase_inputs.
    expanded = np.broadcast_to(np.eye(4).reshape(16), (COUNT, 160, 16)).copy()
    for j, (_, slots) in enumerate(GROUPS):
        expanded[:, slots, :] = values[:, j, None, :]
    return src.matrices(expanded)


def apply(reference, doc):
    """Return a second independent, serialized set of poses. Never modify reference."""
    d = transforms(doc, reference.frames)
    fs = doc["frames"]
    poses = d @ reference.poses
    need(np.array_equal(poses[:, FROZEN], reference.poses[:, FROZEN]), "changed-protected-pose")
    need(np.array_equal(poses[0], poses[-1]) and all(fs[0][k] == fs[-1][k] for k in AXES), "open-cycle")
    changed = np.any(poses != reference.poses, axis=(2, 3))
    rows = []
    for i, (f, g) in enumerate(zip(reference.frames, fs, strict=True)):
        # Keep original number spellings (including integer 0 and signed zero) for unchanged rows.
        mats = [poses[i, j].T.ravel().tolist() if changed[i, j] else old.copy()
                for j, old in enumerate(f["matrices"])]
        rows.append({**f, **{k: g[k] for k in AXES}, "matrices": mats})
    if doc["kind"] == "neutral":
        need(not changed.any() and doc == neutral(reference.frames), "nonidentity-neutral")
    else:
        # Enforce only representation of bilateral shoulder motion relative to T.
        # Neither a nonzero correction nor a changed channel certifies a coupled solve.
        for parts in SIDES.values():
            for key in ("C", "S", "H"):
                need(not np.array_equal(d[:, parts[key][0]], d[:, src.T]), "missing-relative-"+key)
    return rows, {side: {k: int(changed[:, slots].any(axis=1).sum()) for k, slots in parts.items()}
                  for side, parts in SIDES.items()}

class Memory:
    """A read-only archive for the existing comparator's exact read_bytes interface."""
    def __init__(self, data):
        self.data = data

    def read_bytes(self):
        return self.data


def control(path, mode="A"):
    raw = path.read_bytes()
    ref, scripts = src.read_archive(Memory(raw), src.control_contract(mode), control=True)
    need(ref.sources["indexSha256"] == INDEX and
         sha(encode([[f["t"], f.get("holdUntil")] for f in ref.frames])) == CLOCK, "control-entry-or-clock")
    return raw, ref, scripts


def new_replay(raw, ref, doc, digest):
    frames, changes = apply(ref, doc)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        replay = src.unpack(z.read("replay-data.js"))
    replay["frames"] = frames
    if doc["kind"] != "neutral":
        replay.update(sourceCommit=doc["sourceCommit"])
        replay["inputProvenance"]["shoulder"] = dict(kind=doc["kind"], payloadSha256=digest)
    content = PREFIX + encode(replay) + b";\n"
    need((sha(content) == src.REPLAY) == (doc["kind"] == "neutral"), "unexpected-replay-identity")
    return content, changes


def once(content, old, new):
    need(content.count(old) == 1, "unrecognized-pinned-template")
    return content.replace(old, new)


def patch_viewer(original):
    """Only mutable track references, clock readout and one switch. Keep TRS, A/B and tick intact."""
    need(sha(original) == src.VIEWER, "viewer-pin")
    text = original.decode()
    text = once(text, "const {geometry, meshes, frames,", "let {geometry, meshes, frames,")
    text = once(text, "const sameMatrices =", "let sameMatrices =")
    text = once(text, "function updatePanel(i, u, alpha) {",
                "function updatePanel(i, u, alpha) { window.shoulderClock?.(playbackTime);")
    marker = "    new ResizeObserver(resize).observe(viewport);"
    text = once(text, marker, marker + """
    const baseEqual = sameMatrices;
    window.installShoulder(data, (track, flags) => {
      pause();
      frames = track;
      sameMatrices = flags ?? baseEqual;
      show(index, renderedAlpha);
    }, jump);""")
    return text.encode()


LABELS = {
    "neutral": ("Контроль 1:1", "Оба варианта повторяют исходное движение. Коррекции плеча нет."),
    "sensitivity": ("Чувствительность", "Проба на кандидатных ориентирах. Анатомическая регистрация не подтверждена."),
    "coupled": ("Эксперимент", "Связанное движение плечевого пояса и рук. Требуется независимая проверка."),
}


def patch_index(original, kind):
    need(sha(original) == INDEX, "index-pin")
    label, note = LABELS[kind]
    html = original.decode().replace("Приседание · КТ-скелет B-s3soft + LP2 diagnostic",
                                     "Приседание · плечевой пояс")
    html = once(html, "Расчётное движение всего скелета. Таз и корпус синхронизированы с симметричной моделью ног.",
                f"B-s3soft + LP2 · {label}. {note}")
    start = '<script defer src="replay-data.js"></script>'
    html = once(html, start, '<script defer src="shoulder-replay.js"></script>\n'
                '<script defer src="shoulder-switch.js"></script>\n'+start)
    html = once(html, "</style>", """
#shoulder-pair{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;margin:0 0 .75rem}
#shoulder-pair strong{margin-right:.35rem}
#shoulder-pair [aria-pressed=true]{background:#a2e3d7;color:#092329;border-color:#a2e3d7}
#shoulder-current{position:absolute;right:.75rem;bottom:.65rem;pointer-events:none;
  background:#0b1829;color:#a2e3d7;font-size:.87rem;padding:.25rem .55rem;border-radius:.4rem}
#shoulder-time{accent-color:#a2e3d7;min-width:6rem;flex:1}
#shoulder-clock{font-size:.9rem;font-variant-numeric:tabular-nums}
#shoulder-pair .details{flex-basis:100%;margin:.1rem 0}
</style>""")
    viewport = '<div id="viewport" class="viewport">'
    html = once(html, viewport, f"""<div id="shoulder-pair" role="group" aria-label="Плечевой пояс" data-kind="{kind}">
      <strong>Плечевой пояс</strong>
      <button id="shoulder-base" type="button" aria-pressed="true" disabled>Исходное</button>
      <button id="shoulder-other" type="button" aria-pressed="false" disabled>{label}</button>
      <p class="details">При смене плеч движение остановится. Время, ракурс и масштаб сохранятся.</p>
    </div>
    {viewport}<output id="shoulder-current" aria-live="polite">Исходное</output>""")
    scrub = '<label class="scrub"><span>Кадр</span>'
    html = once(html, scrub, """<label class="scrub"><span>Время</span>
        <input id="shoulder-time" type="range" step="any" value="0" disabled>
        <output id="shoulder-clock" for="shoulder-time">0.000000 с</output>
      </label>
      """ + scrub)
    html = once(html, '<h2>Параметры позы</h2>',
                '<h2>Параметры позы</h2><p class="details">A/B меняет только переходы у паузы. '
                'При сравнении плеч оставьте один режим.</p>')
    return html.encode()


def instructions(kind):
    title, note = LABELS[kind]
    return f"""Плечевой пояс · {title} · локальная диагностическая сборка

{note}
Распакуйте весь ZIP в отдельную личную папку. Для просмотра нужен браузер
с WebGL 2. Интернет не нужен. Не открывайте страницу прямо внутри архива.

Локальный запуск на компьютере с Python 3
Откройте терминал в распакованной папке рядом с index.html и выполните
  macOS или Linux   python3 -m http.server 8765 --bind 127.0.0.1
  Windows           py -3 -m http.server 8765 --bind 127.0.0.1
Откройте http://127.0.0.1:8765/index.html и дождитесь модели. После просмотра
остановите сервер клавишами Ctrl+C. Содержимое папки доступно только локально.
Если браузер разрешает локальные файлы, можно попробовать открыть index.html напрямую.

1. Выберите один режим паузы внизу. A сохраняет исходную шкалу, B смягчает края.
2. Перемещайте ползунок времени или выбирайте кадр. «Воспроизвести» запускает цикл.
3. Для сравнения нажимайте «Исходное» и «{title}». Время и камера сохраняются.
4. Вращайте перетаскиванием, приближайте колесом. Справа доступны три ракурса.

Пауза длится с 2 до 2,5 с. Кадры 1–481 соответствуют ключам 0–480.
Это инженерная проверка. Анатомическая и клиническая приёмка не проводилась.
Известное перекрытие бедра и таза сохраняется. mvp-report.json относится к базе.
Сведения о сравнении находятся в shoulder-report.json.
""".encode()

def archive(raw, replace, add=None):
    """Reproducible order, permissions and timestamp. Validate all output bytes."""
    add = add or {}
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as z, zipfile.ZipFile(out, "w") as dest:
        need(not set(add).intersection(z.namelist()) and set(replace) <= set(z.namelist()), "zip-parts")
        digests = {}
        for name in [*z.namelist(), *add]:
            content = add[name] if name in add else replace[name] if name in replace else z.read(name)
            digests[name] = sha(content)
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 17, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            dest.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    with zipfile.ZipFile(io.BytesIO(out.getvalue())) as z:
        need(z.namelist() == list(digests) and all(sha(z.read(n)) == h for n, h in digests.items()),
             "packaging-integrity")
    return out.getvalue()


def diagnose(raw, ref, scripts, candidate, mode, folder):
    # Re-read the exact companion replay in the unmodified single-track shell.
    # The identity case uses the original ZIP only after serialized replay equality.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        identical = candidate == z.read("replay-data.js")
    comparison = raw if identical else archive(raw, {"replay-data.js": candidate})
    pins = dict(src.control_contract(mode), zipSha256=sha(comparison), replaySha256=sha(candidate))
    other, _ = src.read_archive(Memory(comparison), pins)
    need(len(other.frames) == COUNT and all(timing(f) == timing(g) for f, g in
         zip(ref.frames, other.frames, strict=True)), "companion-schedule")
    markers, hips = src.registration(folder, ref)
    report = dict(comparator=COMPARATOR, mode=mode, kind="offline comparison of serialized replays",
                  sameReplay=identical, control=ref.sources, companion=other.sources)
    status = phase.compare(ref, other, pins, mode, scripts, markers, hips, report, wrist_diagnostics=True)
    need(status == "COMPARED" and report["lower"]["sameTimeAtCommonKeys"]
         and report["lower"]["candidateLowerReturnExact"], "lower-comparison")
    need(np.array_equal(other.poses[0], other.poses[-1]), "serialized-return")
    report["status"] = "IDENTICAL_REPLAY" if identical else status
    report["matrixPairs"] = COUNT*160
    report["changedMatrices"] = int(np.any(ref.poses != other.poses, axis=(2, 3)).sum())
    report["frozenSlots"] = len(FROZEN)
    report["protectedMatrixPairs"] = COUNT*len(FROZEN)
    report["elbowLandmarks"] = "UNKNOWN. No registered elbow centres supplied."
    report["elbowRelative"] = {}
    report["upperRelative"] = {}
    # Report orientation changes of actual forearm slots in H, no invented elbow centre.
    for side, s in SIDES.items():
        def local(data, part):
            return np.linalg.inv(data.poses[:, s["H"][0]]) @ data.poses[:, s[part][0]]
        report["elbowRelative"][side] = {
            k: dict(maxOrientationChangeDeg=max(phase.angle(x, y) for x, y in
                    zip(local(ref, k), local(other, k), strict=True))) for k in ("radius", "ulna")}

        def relative(track):
            # Historical engineering marker only, never a new registration.
            hs = np.linalg.inv(track.poses[:, s["S"][0]]) @ track.poses[:, s["H"][0]]
            return hs @ markers[side]["ghH"]

        delta = relative(other)[:, :3]-relative(ref)[:, :3]
        report["upperRelative"][side] = dict(keys=COUNT,
            maxHistoricalHMarkerChangeInSMm=float(1000*np.linalg.norm(delta, axis=1).max()))
    return report


def player_bytes(raw, candidate, meta):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        html = patch_index(z.read("index.html"), meta["kind"])
        viewer = patch_viewer(z.read("viewer.js"))
    code = (HERE/"shoulder-switch.js").read_bytes()
    manifest = dict(meta, viewerSha256=sha(viewer), switchSha256=sha(code), entrySha256=sha(html),
                    baseViewerSha256=src.VIEWER, baseZipSha256=src.ZIP, baseReplaySha256=src.REPLAY,
                    companionReplaySha256=sha(candidate), clockSha256=CLOCK, frameCount=COUNT,
                    status="Diagnostic only. No anatomy, contact, balance or release approval.")
    return archive(raw, {"index.html": html, "viewer.js": viewer,
                         "START-RU.txt": instructions(meta["kind"])},
                   {"shoulder-replay.js": candidate, "shoulder-switch.js": code,
                    "shoulder-report.json": encode(manifest)})


def private(path):
    need(not any((p/".git").is_file() or (p/".git"/"HEAD").is_file()
                 for p in path.resolve().parents), "private-output-outside-git")
    need(not path.exists() and not path.is_symlink(), "new-output-only")


def save(path, raw):
    with open(path, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as out:
        out.write(raw)
    need(sha(path.read_bytes()) == sha(raw), "readback")


def build(args):
    private(args.out)
    raw, ref, scripts = control(args.control, getattr(args, "mode", "A"))
    if args.command == "neutral":
        data = encode(neutral(ref.frames))
        need(sha(data) == "217c28eeb5aa3a18a826c06967fee8eb78222299944dd1500b4bf99a3cae2645",
             "neutral-serialization")
        save(args.out, data)
        return dict(kind="neutral", sha256=sha(data), keys=COUNT)
    data = args.payload.read_bytes()
    need(sha(data) == args.sha256, "payload-sha256")
    doc = src.parse(data)
    candidate, changes = new_replay(raw, ref, doc, args.sha256)
    report = diagnose(raw, ref, scripts, candidate, args.mode, args.sources)
    report.update(kind=doc["kind"], changesByGroup=changes, payloadSha256=args.sha256,
                  declaredAssumptions=doc["assumptions"], declaredBalance=doc["balance"],
                  sourceCommit=doc["sourceCommit"], inputs=doc["inputs"])
    meta = dict(schema=SCHEMA, kind=doc["kind"], sourceCommit=doc["sourceCommit"],
                payloadSha256=args.sha256, diagnosticMode=args.mode,
                modelBase=src.BASE, holdAdapter=src.ADAPTER, comparator=COMPARATOR)
    packed = player_bytes(raw, candidate, meta)
    report.update(interactiveSha256=sha(packed), bytes=len(packed),
                  limitations="No registration, contact scan or physics solve. Compare within one timing mode.")
    report_data = encode(report)
    args.out.mkdir(mode=0o700)
    save(args.out/"comparison.json", report_data)
    save(args.out/("SHOULDER-01-"+doc["kind"]+".zip"), packed)
    return {k: report[k] for k in ("kind", "mode", "status", "matrixPairs", "changedMatrices",
                                    "protectedMatrixPairs", "interactiveSha256", "bytes")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("neutral", allow_abbrev=False)
    gen.add_argument("control", type=Path)
    gen.add_argument("out", type=Path)
    pack = commands.add_parser("build", allow_abbrev=False)
    pack.add_argument("control", type=Path)
    pack.add_argument("payload", type=Path)
    pack.add_argument("--sha256", required=True)
    pack.add_argument("--out", type=Path, required=True)
    pack.add_argument("--mode", choices=("A", "B"), required=True)
    pack.add_argument("--sources", type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(build(args), allow_nan=False))
    except src.Unknown as exc:
        parser.exit(2, "Refused. " + str(exc) + "\n")
    except (TypeError, AttributeError, KeyError, OSError, ValueError, OverflowError,
            RecursionError, zipfile.BadZipFile) as exc:
        parser.exit(2, "Refused. Check private files and schema (" + type(exc).__name__ + ").\n")


if __name__ == "__main__":
    main()
