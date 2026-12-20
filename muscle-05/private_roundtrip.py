"""Integration test on the sole authorized input. Leaves the checked ZIP at --out.

Runs build.py twice as an unmodified CLI, without importing or patching its writer.
Only counts and hashes are returned. This test is intentionally separate from
component CI, which has no private source. Never pass a fixture or alternate ZIP.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

from legend import REGISTRY_SHA
from seek2 import B_REPLAY, SEEK2, SOURCE_BYTES, InputError, require


HERE=Path(__file__).resolve().parent
ALIASES={"index.html":"seek2.html","START-RU.txt":"seek2-START-RU.txt"}
DISPLAY={"index.html","START-RU.txt","m05-layer.js","m05-recipe.js","m05-viewer.js"}
CODE={"build.py","fit.py","legend.py","seek2.py","panel.css",
      "section.js","path.js","panel.js","mount.js"}


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names=[]

    def handle_starttag(self,tag,attrs):
        if tag=="script":
            self.names.append(dict(attrs).get("src"))


def digest(stream):
    h=hashlib.sha256()
    for chunk in iter(lambda:stream.read(1<<20),b""):
        h.update(chunk)
    return h.hexdigest()


def file_hash(path):
    with path.open("rb") as f:
        return digest(f)


def member_hash(z,name):
    with z.open(name) as f:
        return digest(f)


def run(path,registry,out):
    require(path.is_file() and path.stat().st_size==SOURCE_BYTES and file_hash(path)==SEEK2,
            "exact seek2 required")
    require(file_hash(registry)==REGISTRY_SHA,"registry v1.2 required")
    require(out.is_absolute() and out.suffix==".zip" and not os.path.lexists(out),"new ZIP required")
    command=[sys.executable,"-B",str(HERE/"build.py"),str(path),str(registry)]
    def invoke(flag):
        result=subprocess.run([*command,flag,str(out)],capture_output=True,timeout=300)
        require(result.returncode==0,"build.py "+flag+" failed, exit "+str(result.returncode))
        return json.loads(result.stdout)
    receipt=invoke("--out")
    require(out.is_file() and not out.is_symlink() and stat.S_IMODE(out.stat().st_mode)==0o600,
            "private regular file required")
    require(receipt==invoke("--verify"),"writer and verifier disagree")
    require(receipt["bytes"]==out.stat().st_size and receipt["sha256"]==file_hash(out),
            "output identity mismatch")
    with ZipFile(path) as src, ZipFile(out) as dst:
        names={ALIASES.get(name,name) for name in src.namelist()}|DISPLAY|{"m05-manifest.json"}
        require(len(src.namelist())==25 and len(dst.namelist())==len(names)==31 and
                set(dst.namelist())==names and dst.testzip() is None,"member list or CRC")
        for name in src.namelist():
            require(member_hash(src,name)==member_hash(dst,ALIASES.get(name,name)),"source member changed")
        manifest=json.loads(dst.read("m05-manifest.json"))
        require(manifest["sourceSha256"]==SEEK2 and manifest["sourceReplayB"]==B_REPLAY and
                manifest["registrySha256"]==REGISTRY_SHA and manifest["keys"]==571 and
                manifest["side"]=="right" and manifest["visible"]==["VL","VM","VI"],
                "manifest identity")
        require(manifest["newMembers"]=={k:member_hash(dst,k) for k in DISPLAY},"display manifest")
        require(manifest["builderFilesSha256"]=={k:file_hash(HERE/k) for k in CODE},"builder manifest")
        scripts=Scripts()
        scripts.feed(dst.read("index.html").decode())
        scripts.close()
        require(len(scripts.names)==len(set(scripts.names))==20 and
                set(scripts.names)<=names and
                scripts.names[-3:]==["m05-recipe.js","m05-layer.js","m05-viewer.js"],
                "offline script references")
    require(file_hash(path)==SEEK2,"source changed")
    return dict(receipt,verified=True,mode="0600",members=31,localScripts=20,
                displayFiles=len(DISPLAY),builderFiles=len(CODE))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("seek2",type=Path)
    cli.add_argument("registry",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    try:
        print(json.dumps(run(args.seek2,args.registry,args.out),sort_keys=True))
    except InputError as exc:
        cli.error(str(exc))
    except (OSError,ValueError,TypeError,KeyError,IndexError,BadZipFile,subprocess.TimeoutExpired) as exc:
        cli.error("private roundtrip failed ("+type(exc).__name__+")")
