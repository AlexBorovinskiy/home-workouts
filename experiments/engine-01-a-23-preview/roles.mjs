// Slot order and the two real position slices, not motion-derived identities.
// c05 bdb796e4981658004197f34541ecdd5084b69aea, unchanged c07s table.
// Columns: left slot, geometry, ray or null, vertices, source F32LE, reflected F32LE.
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';

const table=[
  [25,'navicular',null,29988,
    '673ea8c50026113bd64ccc6431d4d6c0d0d2a8e073d90fd18624294082d47539',
    '79bf867457a9823e3ae1d01f1c72bd44795a79a3bc15a6dc2735015e21ff42a8'],
  [26,'cuboid',null,32544,
    '535778e2d3b7bb574a2294279a9579eace8cabcc193f87913054676718c2b76e',
    'b8484df8232f32568dc7d91b533898b54c368e2cecc9b50b7e123c944976aff4'],
  [27,'medial_cuneiform',null,27852,
    '9e391cb53a2d6568114757acd1315fa63e12f411ed9d665b74524434ad98a2c7',
    'd4169af98ed1537d22285e2e582e3f4f3bf764ab4786f0489be7502f3c5751c2'],
  [28,'intermediate_cuneiform',null,13920,
    'c0b0d80866fbd0ededb04fb0e8e9193c61728448b66d51e315a6d7fdc9fc7515',
    'ee068ad26c6fc8c84f1be18a272bf8b0c790987a5122cda69756b9e0e0247021'],
  [29,'lateral_cuneiform',null,19476,
    'ba8b312666d5af3f97ab3ce8d627e346e61f3bece4350c3739b14a49bf3af367',
    '0b74f7aed4129207afce6e50d3d1978088541812b535cd04a3dcda49dd334c68'],
  [30,'metatarsal_1',1,47616,
    'b16b8897778515bbdc6977c7509f03481ea81964316d950ba1ceb18ded0daec1',
    '0ccdad10077809a9ce38eabf70bfe895efed290a35779bc1760eefcefe5532a3'],
  [31,'metatarsal_2',2,31812,
    '7955948e41161f416d3cb4a1b0df5d033d6aadaf564e946f8d9f92b23c7991c0',
    '84efaf0222130add138e733ac024078866297f4ed50dbc508cdf504165abb507'],
  [32,'metatarsal_3',3,30660,
    '1bc7f42e903b858477b1a67e38a552644fb2ad6fa94d39140752d917711f6fa5',
    'f98e71bc5e7aa8fef94ec45e74780a117c00eaf47388105f6339d36000dc21d6'],
  [33,'metatarsal_4',4,29568,
    'b353d2e8fe23bc4a21951a0c372c89e4258d755cb8ba4d83a2566258f559d318',
    'cede90d352e7b4283a61e9df1415828f998fbd1d2c3f15721bf884f3563dfa26'],
  [34,'metatarsal_5',5,32496,
    'e3a24934234aa0a79d74a7305d894e6835f0c220d0f245688e6603ceb783c984',
    '6c672788e54e5914e89f3d137de2f949ad95595d6f1eaef64535d1d3ba9e0e33'],
  [35,'phalange_foot_1',1,24264,
    'ab0af1d7af0787d96af07ce5f9b0bc44310ce77c93c17742d3bf22391dd23ff8',
    'e4ead98b11d2cb028691eb57f09d12954ab9c95951a1d54f8feedc0ba06359a5'],
  [36,'phalange_foot_2',2,15612,
    'e7d0152ae721f922d3d57635c5f57098b6cb1cc581e2c39e65097af9b4f12d98',
    '05e91919ddfdcb01d2ed0bb5f6910fc7cfe9c7329527dd94a1abcb3477e2586b'],
  [37,'phalange_foot_3',3,13344,
    '0cd75cae3efdc95ba55a5bc3cdafbec33ada91c12fa5eefd5074352f3be643b9',
    '2c1b78b91847dc9c87d585267590a9baceddf227596e1e7de846292dc8f973ec'],
  [38,'phalange_foot_4',4,12144,
    'c2c968847d2b2c2742116857f25975d87e575876a5d6a235fe966bbfc11417f3',
    'f4ba95008baf60d928a635775270a1ee1d54a362b5a73c851ca5b8d5e5ead0a4'],
  [39,'phalange_foot_5',5,10860,
    '1f0d5599bc5d8ad3f6d96551ff8e67ec00aa64fd88f667283e549a268984fcfb',
    'f1788e084f697f2fcc481899204d574e65e6ef864940570265839ea46b46ded0'],
];
export const tableHash='42826b0931a8107caaef2a198bcf0706f061fc2b785ed8910512d80f9f58eb1d';

// This is the sole route table. A phalange_foot ID denotes one exported
// group, not a registered chain of individual phalanges.
export const roles=Object.freeze(table.map(([slot,geometry,ray,vertices,rawHash,hash])=>
  Object.freeze({slot,geometry,id:geometry+'-l',side:'L',mirrorZ:true,ray,vertices,rawHash,hash,
    family:slot<30?'tarsal':slot<35?'metatarsal':'phalange',channel:'forefoot'})));
export const followers=Object.freeze(roles.slice(1));
export const distal=Object.freeze(roles.map(r=>r.slot));

export async function checkTable() {
  need(await digest(JSON.stringify(table))===tableHash && roles.length===15 &&
    new Set(roles.flatMap(r=>[r.hash,r.rawHash])).size===30 &&
    roles.every((r,j)=>r.slot===25+j && r.side==='L' && r.mirrorZ && r.channel==='forefoot' &&
      (j<5?r.ray===null:r.ray===(j-5)%5+1 &&
        r.geometry===(j<10?'metatarsal_':'phalange_foot_')+r.ray)),'distal-table');
}

// Secondary ordinal check only: area-weighted lateral coordinates in the
// mirrored producer buffers. No fitting, distance cutoff or joint inference.
function lateral(a) {
  let mass=0, weighted=0;
  for (let i=0;i<a.length;i+=9) {
    const u=a[i+3]-a[i], v=a[i+4]-a[i+1], w=a[i+5]-a[i+2];
    const x=a[i+6]-a[i], y=a[i+7]-a[i+1], z=a[i+8]-a[i+2];
    const weight=Math.hypot(v*z-w*y,w*x-u*z,u*y-v*x);
    mass+=weight;
    weighted-=weight*(a[i+2]+a[i+5]+a[i+8]);
  }
  need(mass>0 && Number.isFinite(weighted),'distal-area');
  return weighted/(3*mass);
}

export function checkRayOrder(objects) {
  for (const first of [30,35]) {
    let last=-Infinity;
    for (let i=first;i<first+5;i++) {
      const z=lateral(objects[i].geometry.getAttribute('position').array);
      need(z>last,'distal-order');
      last=z;
    }
  }
}

// Verify both the source and mirrored slices. Only the left objects feed
// the UI roles. Sides never come from matrix coefficients or proximity.
export async function checkBuffers(input,data) {
  await checkTable();
  need(['c05','seek2'].includes(input.kind) && input.kind===data.kind,'distal-kind');
  const binds=[], distinct=new Set();
  for (const r of roles) for (const left of [true,false]) {
    const slot=left?r.slot:r.slot-21, id=left?r.id:r.geometry+'-r';
    const m=input.meshes[slot], o=data.objects[slot], g=o.geometry;
    const p=g.getAttribute('position'), a=p.array;
    need(m.id===id && m.geometry===r.geometry && m.mirrorZ===left && m.group==='foot' &&
      o.name===id && o===data.scene.children[slot] && o.parent===data.scene &&
      g.userData.localReflectionZ===left && g.getIndex()===null &&
      !p.normalized && p.itemSize===3 && a instanceof Float32Array && p.count===r.vertices &&
      a.length===3*r.vertices && await digest(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===
        (left?r.hash:r.rawHash),'distal-buffer-'+slot);
    distinct.add(a.buffer);
    binds.push({slot,o,g,p,a,left,id});
  }
  need(distinct.size===30,'distal-alias');
  checkRayOrder(data.objects);
  return right=>{
    for (const {slot,o,g,p,a,left,id} of binds) {
      const m=input.meshes[slot];
      need(data.objects[slot]===o && o.name===id && o.geometry===g &&
        right[slot].geometry===g && right[slot].name===id && m.mirrorZ===left &&
        m.id===id && m.geometry===id.slice(0,-2) && m.group==='foot' &&
        g.getIndex()===null && g.userData.localReflectionZ===left &&
        g.getAttribute('position')===p && p.array===a,'distal-binding-'+slot);
    }
  };
}
