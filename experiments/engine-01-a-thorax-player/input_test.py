"""Authentic external inputs, deliberate CLI failures. No B or coupled export required."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def compare_clocks(app, shell, drive, projection):
    # Source metadata only. Never ask for a pose from par A or attach a delta.
    stock = shell.split('<script type="importmap">')[1].split('</script>')[0]
    program = """
    import {readFileSync} from 'node:fs';
    import {registerHooks} from 'node:module';
    const {imports}=JSON.parse(readFileSync(0,'utf8'));
    registerHooks({resolve(n,c,next){
      return Object.hasOwn(imports,n)?{url:imports[n],shortCircuit:true}:next(n,c);
    }});
    try {
      const legs=await import('legs.mjs');
      const {createThoraxSource,SLOTS,CLOCK_SHA,need}=await import('thorax.mjs');
      const profile=await legs.projectProfile(readFileSync(process.argv[1]));
      legs.checkProfile(profile);
      const base=await createThoraxSource(readFileSync(process.argv[2]));
      need(base.provenance.clock===profile.clock && profile.clock===CLOCK_SHA &&
        base.clock.every((row,i)=>['t','phase','pelvisDropMm','holdUntil'].every(k=>
          row[k]===profile.frames[i][k])),'clock');
      need(new Set(SLOTS.map(s=>base.ids[s])).size===42,'ids');
      console.log(JSON.stringify({clock:profile.clock,times:base.clock.length,sourceIDs:SLOTS.length}));
    } catch {process.exitCode=1;}
    """
    child = subprocess.run([os.environ.get("NODE", "node"), "--input-type=module", "--eval", program,
                            "--", drive, projection], input=app["mapping"](stock, False).encode(),
                           capture_output=True)
    require(child.returncode == 0, "clock-or-source")
    return json.loads(child.stdout)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for name in ("player", "lower", "projection"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    runner = Path(__file__).with_name("run.py")
    app = runpy.run_path(str(runner))
    files = app["checked"](args.player, app["PLAYER"])
    drive = args.player/"legs45.profile"
    raw = args.projection.read_bytes()
    require(sha256(raw).hexdigest() == "513f0977c8f4a2e9a964a66838d2e46fb52bbc3e690935e6dc26490cdaff7eb6",
            "projection-required")
    old = subprocess.check_output([os.environ.get("NODE", "node"), args.player/"qa.mjs",
                                  "--drive", drive, "--lower", args.lower])
    require(sha256(old).hexdigest() == "958afd495a5516f8c2c2f67df7c55bd0865f29f6df841c2a92499f328d36ac9e",
            "lower-proof")
    checked = compare_clocks(app, files["preview.html"], drive, args.projection)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        small = root/"short.invalid"
        small.write_bytes(b"?")
        wrong = root/"zeros.invalid"
        wrong.write_bytes(bytes(2191786))
        other = root/"wrong.invalid"
        other.write_bytes(bytes(234176))
        absent, target = root/"absent", root/"never-open"
        prefix = [sys.executable, "-IB", runner, "--player", args.player, "--extended"]
        inputs = ["--drive", drive, "--lower", args.lower, "--projection", args.projection]
        cases = [
            ([], "arguments"),
            (inputs, "arguments"),
            (inputs+["--coupled", small], "coupled-size"),
            (inputs+["--coupled", absent], "coupled-missing"),
            (inputs+["--coupled", wrong], "coupled-identity"),
            (inputs[:-1]+[other, "--coupled", wrong], "source-identity"),
            (inputs+["--coupled", args.projection], "file-alias"),
            (inputs+["--coupled", wrong, "--coupled", small], "arguments"),
        ]
        for flags, code in cases:
            result = subprocess.run([*prefix, *flags, "--seek2", target], capture_output=True)
            require(result.returncode == 1 and not result.stdout and
                    json.loads(result.stderr) == dict(blocked=True, reason=code, verdict=None), code)
    print(json.dumps(dict(scope="negative-input-tests", priorReceipt=sha256(old).hexdigest(),
                          projection=sha256(raw).hexdigest(), **checked,
                          refused=len(cases), realCoupledKeys=0, seek2BKeys=0)))


if __name__ == "__main__":
    main()
