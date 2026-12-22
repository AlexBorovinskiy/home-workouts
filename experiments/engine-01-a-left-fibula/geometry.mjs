// Post-prediction witness only. Read live buffers without editing geometry or applying a pose to a scene.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {QA160} from '../engine-01-a-offline-player/importer.mjs';
import {checkWinding} from '../engine-01-a-left-knee/geometry.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {sha} from '../engine-01-a-left-hip/input.mjs';
import {atlas,verify} from './source.mjs';

const pairs=[
  ['tibia',0,21,459408,atlas.tibia,'f9f9b8213a5195a748bad9d21c5779297ded1d3ff774cd0a83aa502157054821'],
  ['fibula',1,22,172032,atlas.fibula,'0ff0d68346b7898da1ab418e1176440e8dc2110a79512adada11aa04abc2b631']
];

export function checkRoles(meshes) {
  need(meshes.length===160,'table-count');
  for (const [name,r,l] of pairs) for (const slot of [r,l]) {
    const m=meshes[slot];
    need(m?.id===name+(slot===l?'-l':'-r') && m.geometry===name && m.group==='lower' &&
      m.mirrorZ===(slot===l),'slot-'+slot);
  }
}

function positions(input,data,slot,count,hash) {
  const item=input.meshes[slot], mesh=data.objects[slot], g=mesh.geometry;
  const attr=g.getAttribute('position'), a=attr.array;
  need(mesh instanceof T.Mesh && mesh.name===item.id && data.scene.children[slot]===mesh &&
    g.userData.localReflectionZ===item.mirrorZ && g.getIndex()===null &&
    attr.count===count && attr.itemSize===3 && a instanceof Float32Array &&
    sha(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===hash,'geometry-'+slot);
  return a;
}

// Compare material points in world space with the reflected right producer.
// A,C,B on the left maps to A,B,C on the right. No fitted reference key.
function points(left,right,keys,producer) {
  const l=new T.Vector3(), r=new T.Vector3(), L=new T.Matrix4(), R=new T.Matrix4();
  let maxSq=0;
  for (const [i,key] of keys.entries()) {
    L.fromArray(key);
    R.fromArray(producer[i]);
    for (let j=0;j<left.length;j+=3) {
      l.fromArray(left,j).applyMatrix4(L);
      r.fromArray(right,j+(j%9===0?0:j%9===3?3:-3)).applyMatrix4(R);
      r.z=-r.z;
      maxSq=Math.max(maxSq,l.distanceToSquared(r));
    }
  }
  need(Number.isFinite(maxSq),'world-points');
  return {pointPairs:keys.length*left.length/3,maxMm:1000*Math.sqrt(maxSq)};
}

export function geometry(input,data,source,rightFibula) {
  verify(source);
  checkRoles(input.meshes);
  need(data.initial.sha256===QA160 && data.objects.length===160 && data.kind===input.kind,'scene');
  const buffers=new Set();
  let witness;
  for (const [name,r,l,count,rightHash,leftHash] of pairs) {
    const right=positions(input,data,r,count,rightHash), left=positions(input,data,l,count,leftHash);
    buffers.add(right.buffer);
    buffers.add(left.buffer);
    checkWinding(right,left);
    if (name==='fibula') {
      witness={sceneSha256:data.initial.sha256,id:input.meshes[l].id,slot:l,
        vertices:count,triangles:count/3,positionSha256:leftHash,
        points:points(left,right,source.keys,rightFibula)};
    }
  }
  need(buffers.size===4 && data.objects[21].geometry!==data.objects[22].geometry,'shared-geometry');
  return witness;
}
