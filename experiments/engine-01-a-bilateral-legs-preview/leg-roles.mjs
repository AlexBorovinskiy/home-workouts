// Separate unreflected bindings. This table uses the right (raw) source
// slices from the already checked bilateral buffer registry. Slot 4 is a
// computational representative for one producer channel, not a joint.
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {checkTable,roles} from '../engine-01-a-23-preview/roles.mjs';

const freeze=Object.freeze;
const single=(slot,geometry,group,parent,vertices,hash)=>({
  slot,geometry,group,parent,vertices,hash,channel:geometry,family:group,ray:null
});
export const added=freeze([
  single(1,'fibula','lower',0,172032,'83e466dbcfb060e70f2fa7f182e6b109fb5ed6f6113a1cca22327b7109e82946'),
  single(2,'talus','foot',0,73224,'197d1c836840ce05509076de42f5b19ffe0ecfe939fca6e45703ff01251a1a49'),
  single(3,'calcaneus','foot',2,112656,'38ff24f84d6b9ced3497ffadc405e9d506d18b5caf77fddd2c2c295be7bc9cad'),
  ...roles.map(({slot,geometry,vertices,rawHash,ray,family})=>({
    slot:slot-21,geometry,group:'foot',parent:slot===25?3:4,vertices,hash:rawHash,ray,family,
    channel:'forefoot'
  })),
  single(20,'patella','patella',19,44952,'eb9b4244bbf1b7f82ad7a4a9cf44fe1661a030bdaa920ec3bc2ca94b180ca1ee')
].map(r=>freeze({...r,id:r.geometry+'-r',side:'R',mirrorZ:false})));
export const foot=freeze(added.filter(r=>r.channel==='forefoot'));
export const rightDistal=freeze(foot.map(r=>r.slot));
export const channels=freeze(['tibia','fibula','talus','calcaneus','forefoot','femur','patella']);

// Fingerprints, not playback inputs. The right producer and optional
// imported reference must independently match the same named channels.
export const world=Object.freeze({
  tibia:'c4aa34b2480cb550538902c25ab61e72b43558338187ed3a7ecc54c6a5c688d7',
  fibula:'e8a7ebc4d7c73970ac8c0cf390f514ad57d190a39f985d04384d56bfacea0c8c',
  talus:'803c74488037b7fe42a48e39864249358ff3f5f1557f07402db59f99c823a0af',
  calcaneus:'b636de0a93c3e30f425194cdc95a102e5428ac2cd1b6f04265eb3c7ead6b7569',
  forefoot:'8dc43974630c23e9656f3a42ff8f4f7a1a7855386df19dcea08e2311a38e992e',
  femur:'eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513',
  patella:'993047c3f6040edb5c84d54324d524d2eb8136f7aa86cb2e1fbaf186ae9610d5'
});

// c07s/build.py:63-68 resolves by geometry in the right bank and uses
// forefoot only for an absent geometry key. Verify EACH lookup separately.
export function routes(bank) {
  need(Object.keys(bank).length===7 && channels.every(k=>Object.hasOwn(bank,k)),'right-channels');
  for (const r of added) {
    const channel=Object.hasOwn(bank,r.geometry)?r.geometry:'forefoot';
    need(r.side==='R' && !r.mirrorZ && channel===r.channel &&
      (channel!=='forefoot' || r.slot>=4 && r.slot<=18 && r.parent===(r.slot===4?3:4)),
      'route-'+r.slot);
  }
}

export async function checkRoles() {
  await checkTable();
  routes(Object.fromEntries(channels.map(k=>[k,true])));
  need(added.length===19 && foot.length===15 && new Set(added.map(r=>r.hash)).size===19 &&
    added.every((r,j)=>r.slot===(j===18?20:j+1)) && foot.every((r,j)=>
      r.slot===4+j && r.hash===roles[j].rawHash && r.ray===roles[j].ray &&
      r.geometry===roles[j].geometry && r.id===roles[j].geometry+'-r'),'right-roles');
  return digest(JSON.stringify(added));
}

// The caller also runs the unmodified bilateral reflection / winding and
// old 26 role checks. Test the newly active side from actual typed slices.
export async function rightBindings(input,data) {
  need(['seek2','c05'].includes(input.kind) && input.kind===data.kind,'geometry-kind');
  const refs=[], buffers=new Set();
  for (const r of added) {
    const {slot:i,id,geometry,group,vertices,hash}=r;
    const m=input.meshes[i],o=data.objects[i],g=o.geometry,p=g.getAttribute('position'),a=p.array;
    const rec=data.initial.records[i];
    const valid=()=>input.meshes[i]===m && m.id===id && m.geometry===geometry &&
      m.group===group && m.mirrorZ===false && o===data.objects[i] && o.name===id &&
      o.isMesh && !o.matrixAutoUpdate && o===data.scene.children[i] && o.parent===data.scene &&
      o.geometry===g && g.userData.localReflectionZ===false && g.getIndex()===null &&
      g.getAttribute('position')===p && p.array===a && !p.normalized &&
      p.itemSize===3 && p.count===vertices && a instanceof Float32Array && a.length===3*vertices;
    need(valid() && rec.slot===i && rec.nameHash===await digest(id) && rec.positionHash===hash &&
      await digest(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===hash,'right-buffer-'+i);
    buffers.add(a.buffer);
    refs.push(view=>need(valid() && view[i].geometry===g && view[i].name===id,'right-role-'+i));
  }
  need(buffers.size===19,'shared-right-buffer');
  return view=>refs.forEach(check=>check(view));
}
