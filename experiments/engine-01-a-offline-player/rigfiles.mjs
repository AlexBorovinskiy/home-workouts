// Node entry. preview.py bundles exactly these two public files for offline use.
import {readFileSync} from 'node:fs';

export function rigFiles() {
  return {
    weld: readFileSync(new URL('../../unified-rig/pelvis-block.json', import.meta.url)),
    topology: readFileSync(new URL('../../unified-rig/topology.json', import.meta.url))
  };
}
