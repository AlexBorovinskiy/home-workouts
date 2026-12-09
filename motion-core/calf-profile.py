"""Execute the prepared Claude v2 implementation and export its own neutral heel landmark."""
import json
import runpy
import sys
from pathlib import Path

source, output = map(Path, sys.argv[1:])
scope = runpy.run_path(str(source / "analysis/calf_raise.py"))
(output / "heel.json").write_text(json.dumps(scope["heel_w0"].tolist()))
