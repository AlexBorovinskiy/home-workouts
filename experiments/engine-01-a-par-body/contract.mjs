// Runtime shared by Node and the private browser preview. Only source metadata
// and digests are public. Each column in a released bank is named and ordered.
import {clockDigest,digest} from '../engine-01-a-offline-player/archive.mjs';

export function need(ok,code) { if (!ok) throw Error(code); }
export const freeze=Object.freeze;
export const all=freeze(Array.from({length:160},(_,i)=>i));
export const lower=k=>k<=41 || k===107 || k===127 || k===128;
export const owner=k=>lower(k)?'conditioned':
  k>=120 && k<=126 || k===133 || k===134?'neck':
  k===42 || k===72 || k>=129 && k<=132?'shoulder':
  k<=101?'hand':'thorax';
export function side(k) {
  if (k<42) return k<21?'right':'left';
  if (k<102) return k<72?'left':'right';
  if (k===127 || k===129 || k===130) return 'left';
  if (k===128 || k===131 || k===132) return 'right';
  return null;
}

export const pins=freeze({
  format:'engine-01/par-a-control/1', axes:'+X forward,+Y up,+Z right',units:'m/deg/s',layout:'column-major',
  upper:'31e2c79ed9763406d6424a4df2734bb0ae72889d',
  legs:'d9d4400e5010f451b711d164cacebba3d39c68ce',
  builder:'368d3b457df0e29b4f6a1fcdadd59a3671d813f2',
  table:'41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8',
  clock:'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3',
  roles:'78fcdd7af7a755217b8338e9164698ec67eba184f5f6ba151247e3a89e546240',
  upperKeys:'41c98aa3798d4d8ae3685a46bf0e40baead088da2e9cbe1f14c5289cbfb85ed0',
  upperAll:'1c6f23cca3130c60bc621c34d40418ec52d53c4cd78618eec3002d2ec39b3ff9',
  legKeys:'91f6eb0f57c51ff8a5dd2eefb39196885ae7f3a0a486de55a51a84a791834e5e',
  legSamples:'0dcb541eaa2d11d25fe47411750683bc276b2df8c866e62c361e3ed23c6d14a4',
  par:'d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662'
});
export const sourcePins=freeze({
  projections:freeze([
    '513f0977c8f4a2e9a964a66838d2e46fb52bbc3e690935e6dc26490cdaff7eb6',
    '06e10081dc83f8872110dc84c7006d61727544174d5438342e1dfdf442d5f303',
    '98895f06e505d70dd7129b9e60ca5b18cf4d7fd941a8b34d954ad7109492d1f0',
    '9ea74fd52af4bf3cd64bc9138e6616add28402a17ed86491552f2f231bacce56'
  ]),
  drive:'b42471e606dcbcd92d4ad8ba3df2599700cdd6b7d96a7eb0760ed7c9fecda4de',
  producer:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',
  lowerBlob:'643b9b0ca99fe01cfcf00577054637bb0aa9ea2f',
  lowerSha256:'faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443',
  profileSource:'0d1c08dcf3c8336d208c1f86a9765bcae836d5d010bd748915b2c0ac83069388',
  conditioned:true,independentRightOrientation:false,producerFactors:false,
  recordedRight:0,registeredFK:0,intermediateFK:0,seek2BKeys:0
});

export async function clockCheck(clock) {
  need(clock.length===571 && clock[0].t===0 && clock[285].t===2 &&
    clock[285].holdUntil===2.5 && clock[570].t===4.5 &&
    await clockDigest(clock)===pins.clock,'clock');
}

// Each role carries hashes of its exact full ID and geometry ID. The mirror
// flag is independent from side, e.g. both pelvis halves are native buffers.
export async function rolesCheck(rows) {
  need(rows.length===160,'coverage');
  const seen=new Set(), ids=new Set(), geometry=new Set();
  for (const [j,r] of rows.entries()) {
    const [k,tag,s,group,mirror,id,geo]=r;
    need(!seen.has(k) && !ids.has(id),'duplicate');
    need(r.length===7 && k===j && tag===owner(k) && s===side(k) &&
      mirror===(s==='left' && k!==127) && typeof group==='string','ownership');
    seen.add(k); ids.add(id); geometry.add(geo);
  }
  need(geometry.size===107 && rows.filter(r=>r[4]).length===53 &&
    rows.filter(r=>r[1]==='conditioned').length===45 &&
    await digest(JSON.stringify(rows))===pins.roles,'role-digest');
}

// Both the reference and optional mesh container must present this table.
// No frame or reference matrix enters any of the ownership checks.
export async function descriptors(table) {
  const rows=table.map(({geometry,group,id,mirrorZ})=>({geometry,group,id,mirrorZ}));
  need(rows.length===160 && await digest(JSON.stringify(rows))===pins.table,'mesh-table');
  const layout=await Promise.all(rows.map(async({id,geometry,group,mirrorZ},k)=>{
    if (k===127 || k===128) need(JSON.parse(id)[3]===(k===127?'L':'R'),'pelvis-side');
    return [k,owner(k),side(k),group,mirrorZ,await digest(id),await digest(geometry)];
  }));
  await rolesCheck(layout);
  return freeze(rows.map(freeze));
}

export function matrixCheck(a) {
  // Products and full inverses carry floating-point residuals. Keep every
  // coefficient, including the last row, under both published key hashes.
  need(a.length===16 && a.every(Number.isFinite) &&
    Math.max(Math.abs(a[3]),Math.abs(a[7]),Math.abs(a[11]),Math.abs(a[15]-1))<1e-11,
    'world-matrix');
}
export const instant=({t,phase,pelvisDropMm,holdUntil})=>
  holdUntil===undefined?{t,phase,pelvisDropMm}:{t,phase,pelvisDropMm,holdUntil};
