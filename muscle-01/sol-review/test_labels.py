"""Offline reviewer-path checks. All manual edits below use synthetic triangles only."""
import argparse
from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

import numpy as np
from playwright.sync_api import expect, sync_playwright

import independent
import masks
import review
from geometry import BONES, ROOT, VIEWS, load, sha
from review import decode_json, pack
from test import upload, visible_pixel


def synthetic():
    """Disconnected strips of squares in metres. No donor inputs."""
    rows, proof, tri = [], [], {b: [] for b in BONES}
    for i, sizes in enumerate(((6, 4, 2), (4, 2), (4,), (4,), (6,), (6,))):
        bone = BONES[i//2]
        points, ids = tri[bone], []
        for j, size in enumerate(sizes):
            for k in range(size//2):
                y, z = .03*(i*3+j), .01*k
                a, b = [0., y, z], [0., y, z+.01]
                c, d = [0., y+.01, z+.01], [0., y+.01, z]
                ids.extend([len(points), len(points)+1])
                points.extend([[a, b, c], [a, c, d]])
        rows.append([i//2, ids[::-1]])
        proof.append((bone, masks.face_hash(ids), sizes))
    tri = {b: np.array(t, dtype="<f4") for b, t in tri.items()}
    bones = {b: dict(body=b, mesh="SYNTHETIC", mesh_sha256=sha(v.tobytes()), rigBody=b,
                     faceCount=len(v), localToStanding=np.eye(4).ravel().tolist()) for b, v in tri.items()}
    meta = dict(side="R", units="m", views=VIEWS, bones=bones, fixture="SYNTHETIC")
    raw = b"<script>throw Error('never run'); const data = " + pack(dict(g=[{}, {}, {}], p=rows)) + b";</script>"
    return raw, proof, meta, tri


@contextmanager
def rejected(message):
    try:
        yield
    except ValueError as e:
        assert message in str(e), (message, str(e))
    else:
        raise AssertionError("accepted " + message)


@contextmanager
def serve(args):
    """Use the same parser, review object, loopback handler and assets as review.py."""
    ready = Queue()

    class Server(review.ThreadingHTTPServer):
        def serve_forever(self):
            ready.put(self)
            super().serve_forever(poll_interval=.05)

    with patch.object(review, "ThreadingHTTPServer", Server), \
            patch.object(review.Handler, "log_message", lambda *args: None), \
            patch.object(review, "print", lambda *args, **kwargs: None, create=True):
        thread = Thread(target=review.main, args=(args+["--port", "0"],), daemon=True)
        thread.start()
        server = ready.get(timeout=20)
        try:
            assert server.server_address[0] == "127.0.0.1"
            yield "http://127.0.0.1:%d/" % server.server_port, server.review
        finally:
            server.shutdown()
            thread.join(timeout=5)
            assert not thread.is_alive()


def download(page, owner):
    with page.expect_download() as event:
        page.click("#save")
    result = event.value
    expected = "SOL-" + owner + ".draft.json" if owner else "SOL-right.review.json"
    assert result.suggested_filename == expected
    data = result.path().read_bytes()
    result.delete()
    return data


@contextmanager
def browser_session(browser, args):
    with serve(args) as (url, current):
        page = browser.new_page(viewport={"width": 1360, "height": 940})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: errors.append("external request") if not r.url.startswith(url) else None)
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
        page.goto(url)
        expect(page.locator("#status")).to_contain_text("3 буфера проверены")
        try:
            yield page, current
            assert not errors, errors
        finally:
            page.close()


def inspect_blank(page, current, owner):
    expect(page.locator("#component")).to_have_value("p4.c1")
    expect(page.locator("#reviewBadge")).to_contain_text(owner+" · UNKNOWN")
    raw = download(page, owner)
    doc = decode_json(raw)
    assert raw == current.default and not any(doc["landmarks"].values())
    assert not any(any(g.values()) for g in doc["labels"].values())
    assert len(doc["search"]) == 9 and len(current.unknown(raw)) == 33
    for b, n in (("tibia", 5), ("fibula", 2), ("calcaneus", 2)):
        page.click('[data-bone="'+b+'"]')
        expect(page.locator("#component option")).to_have_count(n)
        for option in page.locator("#component option").all():
            page.select_option("#component", option.get_attribute("value"))
            expect(page.locator("#clear")).to_be_disabled()
    page.select_option("#component", "p4.c1")
    for width in (390, 1024, 1360):
        page.set_viewport_size({"width": width, "height": 940})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
    assert download(page, owner) == raw
    return raw


def wrong_docs(raw):
    for field in ("labels", "search", "notes"):
        doc = decode_json(raw)
        del doc[field]["p0.c3"]
        yield pack(doc)
    for path, wrong in [
        (("meta", "bones", "tibia", "mesh_sha256"), "0"*64),
        (("meta", "htmlSha256"), "0"*64), (("meta", "units"), "mm"),
        (("meta", "status"), "ACCEPTED"), (("meta", "contactPermission"), True),
        (("labels", "p4.c1", "middle"), [-1]),
        (("labels", "p4.c1", "middle"), [False]),
        (("search", "p1.c2", "faces"), []),
    ]:
        doc = decode_json(raw)
        node = doc
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = wrong
        yield pack(doc)


def edits(page, blank):
    """Exercise boundary, face labels and control point with a clearly synthetic source."""
    doc = decode_json(blank)
    assert doc["meta"]["fixture"] == "SYNTHETIC"
    part = "p4.c1"
    f = doc["search"][part]["faces"][0]
    outside = doc["search"]["p5.c1"]["faces"][0]
    page.fill("#face", str(outside))
    page.click("#assign")
    expect(page.locator("#status")).to_contain_text("Вне компонента")
    page.fill("#face", str(f))
    for label in ("superior", "medial", "common_achilles"):
        page.click('[data-label="'+label+'"]')
        page.click("#assign")
    page.click('[data-label="sol_specific"]')
    page.click("#assign")
    expect(page.locator("#status")).to_contain_text("конфликт")
    page.click("#undo")
    page.click("#redo")
    page.fill("#note", "synthetic only")
    page.click('[data-mode="mark"]')
    page.select_option("#role", "heldOut")
    page.fill("#label", "synthetic control")
    page.fill("#uncertainty", "0.0003")
    page.fill("#uncertaintyMethod", "synthetic value")
    pixel = visible_pixel(page)
    page.locator("#surface").click(position={"x":pixel["x"], "y":pixel["y"]})
    expect(page.locator("#marks li")).to_have_count(1)
    data = download(page, "A")
    doc = decode_json(data)
    layer = doc["labels"][part]
    assert layer["medial"] == layer["superior"] == layer["common_achilles"] == [f]
    assert layer["sol_specific"] == [] and doc["notes"][part] == "synthetic only"
    point, = doc["landmarks"]["calcaneus"]
    assert point["role"] == "heldOut" and point["uncertaintyM"] == .0003
    assert point["category"] is None and point["heldOutResidualM"] is None
    assert point["face"] in doc["search"][part]["faces"] and point["component"] == part
    page.select_option("#component", "p5.c1")
    expect(page.locator("#marks li")).to_have_count(0)
    page.click('[data-label="middle"]')
    page.click('[data-mode="add"]')
    pixel = visible_pixel(page)
    page.locator("#surface").click(position={"x": pixel["x"], "y": pixel["y"]})
    expect(page.locator('[data-label="middle"]')).to_contain_text("1")
    page.click("#clear")
    expect(page.locator('[data-label="middle"]')).to_contain_text("0")
    page.click("#undo")
    expect(page.locator('[data-label="middle"]')).to_contain_text("1")
    page.click("#redo")
    assert download(page, "A") == data
    upload(page, data, True)
    assert download(page, "A") == data
    for key, value in [("face", outside), ("bone", "fibula"), ("mesh_sha256", "x"), ("mask", "p5"),
                       ("component", "p5.c1"), ("weights", [-.1, 1.1, 0]), ("localM", [0., 0., 0.]),
                       ("uncertaintyM", -1), ("uncertaintyMethod", None), ("heldOutResidualM", 0)]:
        bad = deepcopy(doc)
        bad["landmarks"]["calcaneus"][0][key] = value
        upload(page, pack(bad), False)
    bad = deepcopy(doc)
    bad["landmarks"]["calcaneus"].append(dict(point, role="fit", label="other"))
    upload(page, pack(bad), False)
    bad = deepcopy(doc)
    bad["labels"][part]["sol_specific"] = [f]
    upload(page, pack(bad), False)
    assert download(page, "A") == data
    # Never trust a position response, even after the server validated the HTML.
    def corrupt(route):
        response = route.fetch()
        v = response.body()
        route.fulfill(response=response, body=bytes([v[0] ^ 1])+v[1:])
    page.route("**/positions/calcaneus", corrupt)
    page.reload()
    expect(page.locator("#status")).to_contain_text("SHA-256 / calcaneus")
    expect(page.locator("#save")).to_be_disabled()
    return data


def text_edits(browser, args):
    """Synthetic browser edits through the normal client, /validate and file download."""
    def watch(page):
        sent = []
        page.on("request", lambda r: sent.append("request") if r.url.endswith("/validate") else None)
        page.on("download", lambda _: sent.append("download"))
        return sent

    with browser_session(browser, args+["--reviewer", "A"]) as (page, current):
        sent = watch(page)
        initial = "Край — ёж\nВторая строка".ljust(500, "я")
        page.fill("#note", initial)
        saved = download(page, "A")
        assert decode_json(saved)["notes"]["p4.c1"] == initial
        page.fill("#note", "Вторая правка")
        page.click('[data-mode="mark"]')
        page.click("#undo")
        expect(page.locator("#note")).to_have_value(initial)
        sent.clear()
        pasted = "Верх\u00a0—\u202fниз\t2\nЁ"
        page.fill("#note", pasted)
        # This click also blurs the note. Neither event may persist the rejected edit.
        page.click("#save")
        expect(page.locator("#status")).to_contain_text("Пометка к компоненту")
        page.click("#noteHelp .manual")
        assert page.locator("#note").evaluate("n=>n.value.slice(n.selectionStart,n.selectionEnd)") == "\u00a0"
        page.click("#save")
        page.click("#redo")
        page.select_option("#component", "p5.c1")
        page.click('[data-bone="fibula"]')
        expect(page.locator("#component")).to_have_value("p4.c1")
        expect(page.locator("#note")).to_have_value(pasted)
        expect(page.locator("#redo")).to_be_enabled()
        assert not sent
        page.fill("#note", initial)
        page.click("#redo")
        expect(page.locator("#note")).to_have_value("Вторая правка")
        page.click("#undo")
        page.fill("#note", pasted)
        page.click("#noteHelp .replace")
        expect(page.locator("#redo")).to_be_disabled()
        corrected = download(page, "A")
        doc = decode_json(corrected)
        assert doc["notes"]["p4.c1"] == "Верх — низ 2\nЁ"
        assert current.validate(doc) == corrected
        page.click("#undo")
        assert download(page, "A") == saved
        page.click("#redo")
        assert download(page, "A") == corrected
        doc["notes"]["p4.c1"] = pasted
        with rejected("text"):
            current.validate(doc)

    with browser_session(browser, args+["--reviewer", "B"]) as (page, current):
        sent = watch(page)
        page.click('[data-mode="mark"]')
        page.select_option("#role", "heldOut")
        page.fill("#uncertainty", "0.0003")
        pixel = visible_pixel(page)

        def pin():
            page.locator("#surface").click(position={"x": pixel["x"], "y": pixel["y"]})

        label = "Край\u00a0— 1".ljust(80, "а")
        method = "Оценка\u202fпо\tповтору".ljust(160, "б")
        for field, name, text, code in [
            ("label", "Название ориентира", "\ufeffМетка", "FEFF"),
            ("label", "Название ориентира", "Край\u200b\u00a0кости", "200B"),
            ("uncertaintyMethod", "Метод оценки неопределённости", "По\u200dвтор", "200D"),
        ]:
            page.fill("#label", "Край")
            page.fill("#uncertaintyMethod", "Оценка")
            page.fill("#"+field, text)
            pin()
            expect(page.locator("#"+field+"Help .replace")).to_be_hidden()
            expect(page.locator("#"+field+"Help")).to_contain_text("U+"+code)
            page.click("#save")
            expect(page.locator("#status")).to_contain_text(name)
            expect(page.locator("#"+field)).to_have_value(text)
            page.click("#"+field+"Help .manual")
            page.keyboard.press("Backspace")
            expect(page.locator("#"+field)).to_have_value(text.replace(chr(int(code, 16)), ""))
        page.fill("#label", label)
        page.fill("#uncertaintyMethod", method)
        page.click("#labelHelp .manual")
        pin()
        expect(page.locator("#label")).to_have_value(label)
        page.click("#labelHelp .replace")
        page.click("#uncertaintyMethodHelp .manual")
        pin()
        page.click("#save")
        expect(page.locator("#uncertaintyMethod")).to_have_value(method)
        expect(page.locator("#marks li")).to_have_count(0)
        expect(page.locator("#undo")).to_be_disabled()
        assert not sent
        page.click("#uncertaintyMethodHelp .replace")
        # Fixed point text is still pending until the reviewer selects a surface point.
        prompts = []
        def decline(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()

        page.once("dialog", decline)
        page.click("#save")
        assert len(prompts) == 1 and "без данных новой точки" in prompts[0] and not sent
        pin()
        raw = download(page, "B")
        doc = decode_json(raw)
        mark, = doc["landmarks"]["calcaneus"]
        assert mark["label"] == "Край — 1".ljust(80, "а")
        assert mark["uncertaintyMethod"] == "Оценка по повтору".ljust(160, "б")
        assert doc["meta"]["status"] == "UNKNOWN" and current.validate(doc) == raw
        page.click("#undo")
        assert download(page, "B") == current.default
        page.click("#redo")
        upload(page, corrected, False)
        assert download(page, "B") == raw
    print("OK synthetic review text, explicit recovery, blocked stale export, history and A/B")


def kit_check(args, directory):
    target = directory / "kit"
    review.main(args + ["--verify"])
    review.main(args + ["--kit", str(target)])
    try:
        review.main(args + ["--kit", str(target)])
    except FileExistsError:
        pass
    else:
        raise AssertionError("kit overwrite")
    result = {}
    for owner in "AB":
        path = target / owner / ("SOL-"+owner+".draft.json")
        assert path.stat().st_mode & 0o777 == 0o600
        assert path.parent.stat().st_mode & 0o777 == 0o700
        result[owner] = path.read_bytes()
        try:
            review.main(args + ["--reviewer", owner, "--check", str(path), "--require-filled"])
        except SystemExit as e:
            assert e.code == 3
        else:
            raise AssertionError("incomplete draft reported as filled")
    assert result["A"] != result["B"]
    return result


def exercise(browser, args, drafts, edit=False):
    other = drafts["A"]
    for owner in "AB":
        with browser_session(browser, args+["--reviewer", owner]) as (page, current):
            raw = inspect_blank(page, current, owner)
            assert raw == drafts[owner]
            upload(page, drafts["B"] if owner == "A" else other, False)
            upload(page, raw, True)
            if owner == "A":
                for bad in wrong_docs(raw):
                    upload(page, bad, False)
                assert download(page, owner) == raw
                if edit:
                    other = edits(page, raw)
            else:
                assert download(page, owner) == raw
    print("OK two separate drafts, 9 components, blank export/import, rejected corrupt drafts")


def filled_synthetic(path):
    # Even a structurally populated synthetic example cannot assert clinical acceptance.
    source = masks.read_source(path)
    current = independent.Independent(source, "A")
    doc = decode_json(current.default)
    assert doc["meta"]["fixture"] == "SYNTHETIC"
    for bone in BONES:
        key = next(k for k, p in doc["search"].items() if p["bone"] == bone)
        part = doc["search"][key]
        # Distribute distinct synthetic face IDs across categories, including both heel masks.
        pool = [(k, f) for k, p in doc["search"].items() if p["bone"] == bone for f in p["faces"]]
        for n, category in enumerate(independent.LABELS[bone]):
            k, f = pool[n]
            doc["labels"][k][category].append(f)
        for k, p in doc["search"].items():
            if p["bone"] == bone and not any(doc["labels"][k].values()):
                doc["labels"][k][independent.LABELS[bone][0]] = [p["faces"][0]]
        for n, face in enumerate(part["faces"][:4]):
            w = [.1, .6, .3]
            point = np.array(w) @ source[1][bone][face]
            doc["landmarks"][bone].append(dict(
                bone=bone, mesh_sha256=part["mesh_sha256"], component=key, mask=part["mask"],
                label="synthetic %d" % n, role="heldOut" if n == 3 else "fit", category=None,
                face=face, weights=w, view="posterior", localM=point.tolist(),
                uncertaintyM=.0002, uncertaintyMethod="synthetic only", heldOutResidualM=None))
    raw = current.validate(doc)
    assert current.unknown(raw) == []
    meta = decode_json(raw)["meta"]
    assert meta["status"] == "UNKNOWN" and meta["contactPermission"] is meta["registration"] is None
    print("OK filled synthetic draft is still UNKNOWN")


def synthetic_checks(browser, temp):
    print("SYNTHETIC ONLY · CLI and browser controls")
    raw, proofs, meta, tri = synthetic()
    path = temp / "synthetic.html"
    path.write_bytes(raw)
    args = ["--soleus-html", str(path)]
    cmd = [sys.executable, "-B", str(ROOT / "review.py"), *args, "--verify"]
    negative = subprocess.run(cmd, capture_output=True)
    assert negative.returncode and b"SHA-256" in negative.stderr and not negative.stdout
    with patch.multiple(masks, HTML_SHA=sha(raw), HTML_SIZE=len(raw), PROOF=proofs,
                        load=lambda: (meta, tri)), patch.object(independent, "HTML_SHA", sha(raw)):
        rows, count = masks.decode_html(path)
        for field, value, error in [(0, rows[2][0], "bone index"), (1, [-1]*6, "face ID")]:
            bad = deepcopy(rows)
            bad[4][field] = value
            with rejected(error):
                masks.bind(bad, count, meta, tri)
        bad = deepcopy(rows)
        bad[4][1][0] = rows[5][1][0]
        with rejected("SHA-256"):
            masks.bind(bad, count, meta, tri)
        broken = deepcopy(tri)
        broken["tibia"][0, 0, 0] += .1
        with rejected("mesh SHA-256"):
            masks.bind(rows, count, meta, broken)
        altered = list(proofs)
        altered[0] = (*proofs[0][:2], (6, 6))
        with patch.object(masks, "PROOF", altered), rejected("component loss"):
            masks.bind(rows, count, meta, tri)
        path.write_bytes(raw[:-1]+b"!")
        with rejected("SHA-256"):
            masks.read_source(path)
        path.write_bytes(raw)
        drafts = kit_check(args, temp)
        filled_synthetic(path)
        exercise(browser, args, drafts, edit=True)
        text_edits(browser, args)
    print("OK synthetic HTML, hash, face, ownership, component loss, pick, conflict and held-out controls")


def pinned_ids_only(browser):
    # Test only the post-import editor on the six already published ID lists.
    # No replacement HTML, donor edits, file export to Git, or assertion of HTML access.
    with browser_session(browser, []) as (page, legacy):
        old = download(page, None)
        assert old == legacy.default and sha(old) == review.SEED_HASH
        expect(page.locator("#searchTools")).to_be_hidden()
    groups = decode_json(old)["patches"]
    names = ("posterior", "posteromedial", "head", "posterior", "lower", "middle")
    rows = [[BONES.index(b), groups[b]["R."+b+"."+name]] for (b, _, _), name in zip(masks.PROOF, names)]
    meta, tri = load()
    parts = masks.bind(rows, 3, meta, tri)
    assert sum(len(p["faces"]) for p in parts.values()) == 18889
    source = (dict(meta, fixture="PINNED_IDS_ONLY"), tri, parts)
    # Exercise the common handler with the isolated read-only test source.
    with patch.object(independent, "HTML_SHA", None):
        for owner in "AB":
            current = independent.Independent(source, owner)
            with patch.object(review, "Review", return_value=current):
                with browser_session(browser, []) as (page, _):
                    raw = inspect_blank(page, current, owner)
                    assert decode_json(raw)["meta"]["htmlSha256"] is None
                    upload(page, raw, True)
                    for bad in wrong_docs(raw):
                        upload(page, bad, False)
                    assert download(page, owner) == raw
    print("OK legacy seed bytes, real pinned-ID editor only, 6/6 face hashes, 9 parts, HTML NOT TESTED")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pinned-ids", action="store_true", help="also check existing seed ID correspondence without HTML")
    p.add_argument("--soleus-html", type=Path, help="also check actual verified private input, no real edits")
    args = p.parse_args()
    with TemporaryDirectory() as td, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                                     args=["--disable-gpu"])
        print("Chromium", browser.version)
        synthetic_checks(browser, Path(td))
        if args.pinned_ids:
            pinned_ids_only(browser)
        if args.soleus_html:
            print("PRIVATE SOURCE · blank only")
            actual = ["--soleus-html", str(args.soleus_html)]
            with TemporaryDirectory() as private:
                exercise(browser, actual, kit_check(actual, Path(private)))
            print("OK exact HTML, verified local buffers and blank drafts only")
        browser.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
