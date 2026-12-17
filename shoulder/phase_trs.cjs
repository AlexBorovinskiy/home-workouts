// Only the pinned A/B control supplies code. Candidate keys are plain numeric data.
'use strict';
const {readFileSync} = require('node:fs');
const {createHash} = require('node:crypto');
const vm = require('node:vm');
const {three, viewer, jobs, mode, clock} = JSON.parse(readFileSync(0, 'utf8'));
const sha = s => createHash('sha256').update(s).digest('hex');
if (sha(three) !== '1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b' ||
    sha(viewer) !== 'c9aaaccd60165ca0505f3034a27efa1a44dfe29f25fa7c58046bf3322abd0dec' ||
    !['A', 'B'].includes(mode)) throw Error('unverified TRS');
const part = (a,b) => viewer.split('\n').slice(a-1,b).join('\n');
const program = three + '\n' + `
const bottomIndex = 240;
${part(258,263)}
function atTime(playbackTime) {
  const frames = clock, eased = mode === 'B', index = -1, renderedAlpha = -1;
  let seen;
  function show(key, alpha) {seen = {key,alpha};}
  function updatePanel() {}
  ${part(340,349)}
  applySample(0);
  return seen;
}
for (const t of [2, 2.25, 2.5, clock[241].t]) {
  const {key, alpha} = atTime(t);
  if (key !== (t <= 2.5 ? 240 : 241) || alpha !== 0) throw Error('hold key mismatch');
}
jobs.map(({key, frames, alpha}) => {
  // Invert the common phase only to annotate model time, never to match by time.
  const map = u => holdPhase(key, u, mode === 'B');
  let u = alpha;
  if (alpha && mode === 'B' && (key === 239 || key === 240)) {
    let lo=0, hi=1;
    for(let step=0;step<54;step++){
      const mid=(lo+hi)/2;
      if (map(mid)<alpha) lo=mid; else hi=mid;
    }
    u=(lo+hi)/2;
  }
  const i=0, frame=frames[0], next=frames[1];
  const start=frame.holdUntil ?? frame.t;
  const time=alpha ? start+u*(next.t-start) : frame.t;
  const seen=atTime(time);
  if (seen.key!==key || Math.abs(seen.alpha-alpha)>1e-12) throw Error('clock mismatch');
  const objects=frame.matrices.map(()=>({matrix:new THREE.Matrix4()}));
  ${part(204,209)}
  ${part(222,230)}
  return {time,u,phaseRoundTrip:map(u),matrices:objects.map(o=>o.matrix.toArray())};
});
`;
const output = vm.runInNewContext(program, {jobs, mode, clock}, {timeout:15000});
process.stdout.write(JSON.stringify(output));
