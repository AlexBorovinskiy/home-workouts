// Descriptor-only handoff at the boundary between solved A keys and world sampling.
// 6cce7c4 shoulder/par_coupled.py:62–91, shoulder/integrate.py:70–79.
// Not a decoder, an identity correction, or a B mode.
import {checkProfile,sha} from './profile.mjs';
import {need} from '../engine-01-a-thorax/thorax.mjs';

function field(k) {
  if (k>=102 && k<=106) return 'L'+(k-101);
  if (k>=108 && k<=126 || k>=133 && k<=159) return 'T';
  if (k>=129 && k<=132) return (k<131?'L.':'R.')+(k%2?'C':'S');
  need(k>=42 && k<=101,'outside-arm');
  const part=(k-42)%30;
  return (k<72?'L.':'R.')+(['H','radius','ulna'][part]??'K');
}

export function coupledMap(profile) {
  need(arguments.length===1,'descriptor-only');
  checkProfile(profile);
  const columns=Object.freeze(profile.entries.map(({slot})=>field(slot)));
  const pairs=columns.map((name,j)=>[profile.entries[j].slot,name]);
  const sha256=sha(JSON.stringify(pairs));
  need(new Set(columns).size===18 && columns.length===115 &&
    sha256==='c77402b49d5615c204a19992b5f3bd78a68e4c7d36ffe3e358394a70a57a4097','coupled-layout');
  return Object.freeze({columns,sha256,active:false,
    requiredBytes:2191786,requiredSha256:'6aa3895605c80203cda9750f851ebafbf99212cf2d153120c78db805dc99975a'});
}
