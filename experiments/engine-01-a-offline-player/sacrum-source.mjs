// Opt-in Node driver. Neither a seek2 input nor an interactive player module.
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {digest} from './archive.mjs';
import {parSource} from './sacrum.mjs';

const pins = {
  './sacrum.mjs': 'f5078417ed8c23a812b665907e6befff1da21546cc4bdb7e2e1041ab8d795171',
  './sacrum_input.py': '17b8ee31b68439a25f654280579a99e056d70f711b8f01ceeeaba742adfd2f52',
  '../engine-01-a-c05-witness/donor.py': 'bb6d8d741a0194527d4bf2360a8891fd4deb8e2cedb72b62738b33a7d642fff2',
  '../engine-01-a-c05-witness/witness.py': '5919d3f6c8d4e13b12f08f89bbf780e0b15ef0b285a0043d078aa852cbb0ae1d',
  '../engine-01-a-buffer-binding/binding.py': 'e616fd382aba9006b6c28f8449faa26b0bfa9fd25dc6019f03cdef016adddc85',
  '../../motion-core/kinematics.mjs': 'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs': '100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66',
  './weld.mjs': '392dcfc485b1513c14e153ffe91f25a49a5a1f13f8195aacd7455cd65cc0290d',
  './importer.mjs': '3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  './archive.mjs': '64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  './check.mjs': '585ab408ed0016705243a4e26b6644dec0e66edbff4f5477c7859e46ccd86ded',
  './rigfiles.mjs': '00fc10afcd7f42fc0aa30846cffc8f1816a4ad4596ce4f06e18e303040247737'
};

function need(ok, code) {
  if (!ok) throw new Error(code);
}

// The subprocess sees only the source paths. Its first line must match the
// *original* 08b5395 field digest in both modes. Never forward file/parse errors.
const readFields = `
import runpy, sys
m = runpy.run_path('sacrum_input.py')
try:
    if len(sys.argv) == 1:
        data = m['source_fields']()
    else:
        data = b'\\n'.join(m['subset_fields'](*sys.argv[1:]))
except m['w'].Reject as exc:
    sys.exit(str(exc).lower())
sys.stdout.buffer.write(data)
`;

export async function createSacrumSource(mode, ...paths) {
  need(arguments.length === 0 || (mode === 'verified-subset' && [1,2].includes(paths.length) &&
    paths.every(p => typeof p === 'string' && p.length)), 'sacrum-no-override');
  for (const [file, sha] of Object.entries(pins)) {
    need(await digest(readFileSync(new URL(file, import.meta.url))) === sha, 'sacrum-version');
  }
  let output;
  try {
    output = execFileSync('python3', ['-I','-B','-c', readFields, ...paths.map(p => resolve(p))],
      {cwd:import.meta.dirname, stdio:['ignore','pipe','pipe'], maxBuffer:160000});
  } catch (err) {
    const reason = err.stderr?.toString().trim();
    throw new Error(paths.length && /^[a-z0-9-]{1,48}$/.test(reason) ? reason : 'sacrum-input-unavailable');
  }
  const end = output.indexOf(10);
  need(paths.length ? end > 0 : end === -1, 'sacrum-input-mode');
  const bytes = paths.length ? output.subarray(0, end) : output;
  const provenance = paths.length ? JSON.parse(output.subarray(end+1)) : null;
  return parSource(bytes, provenance);
}
