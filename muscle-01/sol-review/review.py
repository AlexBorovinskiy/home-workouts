"""Review SOL candidates on loopback. Only --kit writes local draft files."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import sys

import numpy as np

from geometry import BONES, ROOT, VIEWS, load, require, sha
from seeds import document, groups

SEED_HASH = "7c185b7588a40f5908aac5b50787c2e97a181d749ff64f0fa014361525f310d3"
LIMIT = 4 * 1024 * 1024


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate JSON key")
    return obj


def decode_json(raw):
    require(len(raw) <= LIMIT, "file too large")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def pack(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False,
                       ensure_ascii=False) + "\n").encode()


def fields(obj, expected, where):
    require(type(obj) is dict and set(obj) == set(expected), where + " keys")


def fixed(obj, ref, path="meta"):
    """Allow JS integer/float round trip, but never bool-to-number coercion."""
    if type(ref) is dict:
        fields(obj, ref, path)
        for k in ref:
            fixed(obj[k], ref[k], path + "." + k)
    elif type(ref) is list:
        require(type(obj) is list and len(obj) == len(ref), path)
        for a, b in zip(obj, ref):
            fixed(a, b, path)
    else:
        require(obj == ref and (type(obj) == type(ref) or
                type(obj) in (int, float) and type(ref) in (int, float)), path)


def check_text(text, size):
    require(type(text) is str and len(text) <= size and
            all(c.isprintable() or c == "\n" for c in text), "text")


def check_mark(mark, tri):
    fields(mark, ["face", "weights", "localM", "label", "view"], "landmark")
    check_text(mark["label"], 80)
    require(mark["label"].strip() and mark["view"] in tuple(VIEWS), "landmark label/view")
    i = mark["face"]
    require(type(i) is int and 0 <= i < len(tri), "landmark index")
    for key in ("weights", "localM"):
        a = mark[key]
        require(type(a) is list and len(a) == 3 and
                all(type(n) in (int, float) and math.isfinite(n) for n in a), key)
    w = mark["weights"]
    require(min(w) >= 0 and max(w) <= 1 and abs(sum(w) - 1) < 1e-10, "barycentric")
    require(max(abs(np.array(w) @ tri[i].astype(float) - mark["localM"])) < 1e-10, "localM")


class Review:
    def __init__(self):
        self.meta, self.tri = load()
        raw = (ROOT / "seeds.json").read_bytes().replace(b"\r\n", b"\n")
        require(sha(raw) == SEED_HASH, "seed hash")
        seed = decode_json(raw)
        self.meta = document(self.meta, seed["patches"])["meta"]
        self.default = self.validate(seed)
        require(self.default == raw, "seed serialization")

    def validate(self, doc):
        fields(doc, ["meta", "patches", "landmarks", "notes"], "document")
        fixed(doc["meta"], self.meta)
        fields(doc["patches"], BONES, "patches")
        fields(doc["landmarks"], BONES, "landmarks")
        fields(doc["notes"], [p for k in BONES for p in groups(k)], "notes")
        for name, tri in self.tri.items():
            sets = doc["patches"][name]
            fields(sets, groups(name), name)
            seen = set()
            for key, ids in sets.items():
                require(type(ids) is list and all(type(i) is int and 0 <= i < len(tri)
                                                   for i in ids), key + " index")
                require(len(ids) == len(set(ids)) and seen.isdisjoint(ids), key + " duplicate/overlap")
                seen.update(ids)
                ids.sort()
                check_text(doc["notes"][key], 500)
            marks = doc["landmarks"][name]
            require(type(marks) is list and len(marks) <= 100, "landmarks")
            for mark in marks:
                check_mark(mark, tri)
            require(len({m["label"] for m in marks}) == len(marks), "duplicate landmark")
            marks.sort(key=lambda m: m["label"])
        doc["meta"] = self.meta
        return pack(doc)


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, kind, data):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        host = "127.0.0.1:" + str(self.server.server_port)
        return (self.headers.get("Host") == host and
                self.headers.get("Origin", "http://" + host) == "http://" + host and
                self.headers.get("X-SOL") == "1")

    def do_GET(self):
        static = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/index.html": ("index.html", "text/html; charset=utf-8"),
                  "/style.css": ("style.css", "text/css"),
                  "/app.js": ("app.js", "text/javascript"),
                  "/labels.js": ("labels.js", "text/javascript"),
                  "/surface.js": ("surface.js", "text/javascript")}
        if self.path == '/favicon.ico':
            return self.reply(204, 'image/x-icon', b'')
        if self.path in static:
            path, mime = static[self.path]
            return self.reply(200, mime, (ROOT / path).read_bytes())
        if not self.allowed():
            return self.reply(403, "text/plain", b"local review only")
        review = self.server.review
        if self.path == "/session":
            return self.reply(200, "application/json", review.default)
        for name in BONES:
            if self.path == "/positions/" + name:
                return self.reply(200, "application/octet-stream", review.tri[name].tobytes())
        self.reply(404, "text/plain", b"unknown path")

    def do_POST(self):
        if not self.allowed() or self.path != "/validate":
            return self.reply(403, "text/plain", b"local review only")
        try:
            size = int(self.headers.get("Content-Length", 0))
            require(0 < size <= LIMIT, "file size")
            result = self.server.review.validate(decode_json(self.rfile.read(size)))
        except (ValueError, OverflowError, RecursionError) as exc:
            return self.reply(400, "text/plain; charset=utf-8", str(exc).encode())
        self.reply(200, "application/json", result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8071, help="0 to choose a free port")
    opts = parser.add_mutually_exclusive_group()
    opts.add_argument("--check", type=Path, help="validate a local review JSON and exit")
    opts.add_argument("--verify", action="store_true", help="verify pinned inputs and exit")
    opts.add_argument("--kit", type=Path, help="write two empty independent drafts outside Git")
    parser.add_argument("--soleus-html", type=Path, help="pinned local Soleus-3D.html, read as data only")
    parser.add_argument("--reviewer", choices=("A", "B"), help="one fixed independent draft owner")
    parser.add_argument("--require-filled", action="store_true", help="exit 3 if local fields are missing")
    args = parser.parse_args(argv)
    if args.require_filled and not (args.soleus_html and args.check):
        parser.error("--require-filled needs --soleus-html and --check")
    if args.soleus_html:
        from independent import Independent, write_kit
        from masks import read_source
        if not args.verify and bool(args.kit) == bool(args.reviewer):
            parser.error("choose --kit DIR or --reviewer A|B")
        source = read_source(args.soleus_html)
        if args.kit:
            write_kit(args.kit, source)
            print("Two private, empty drafts A/B. Anatomy and route UNKNOWN.")
            return
        if args.verify:
            print("Verified HTML and three buffers. 6 masks,", len(source[2]), "components. Anatomy UNKNOWN.")
            return
        review = Independent(source, args.reviewer)
    else:
        if args.kit or args.reviewer:
            parser.error("--kit / --reviewer require --soleus-html")
        review = Review()
    if args.check:
        with args.check.open("rb") as f:
            result = review.validate(decode_json(f.read(LIMIT+1)))
        if args.soleus_html:
            missing = review.unknown(result)
            print("FORMAT_ONLY", args.reviewer, "anatomy / registration / route UNKNOWN")
            print("Unfilled fields ·", ", ".join(missing) or "none (no acceptance)")
            if args.require_filled and missing:
                raise SystemExit(3)
        else:
            print("Valid candidate file. Canonical SHA-256", sha(result))
    elif args.verify:
        for name, b in review.meta["bones"].items():
            print(name, b["faceCount"], b["mesh_sha256"])
        print("Seed review SHA-256", sha(review.default))
    else:
        with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
            server.review = review
            print("http://127.0.0.1:%d/" % server.server_port, flush=True)
            server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, OverflowError, RecursionError) as err:
        sys.exit("SOL review: " + str(err))
    except KeyboardInterrupt:
        pass
