// Post-seal only. Validate real, distinct buffers without editing them or the scene.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {QA160} from '../engine-01-a-offline-player/importer.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {sha} from '../engine-01-a-left-hip/input.mjs';
import {checkWinding} from '../engine-01-a-left-knee/geometry.mjs';
import {roles} from './chain.mjs';
import {verify} from './source.mjs';

// Pinned c05 / seek2 table, hashes of actual post-import Float32LE position slices.
const buffers={
  tibia:[459408,'cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d',
    'f9f9b8213a5195a748bad9d21c5779297ded1d3ff774cd0a83aa502157054821'],
  talus:[73224,'197d1c836840ce05509076de42f5b19ffe0ecfe939fca6e45703ff01251a1a49',
    'fd08c4ddd0e5ba22d6e3113dc0903045c7ba54c2a85a72035377f61872932254'],
  calcaneus:[112656,'38ff24f84d6b9ced3497ffadc405e9d506d18b5caf77fddd2c2c295be7bc9cad',
    'a7174208e9c4bc0cfc15e35f7b3ec603beda773008abfab46dc5f62f3ab1023c'],
  navicular:[29988,'673ea8c50026113bd64ccc6431d4d6c0d0d2a8e073d90fd18624294082d47539',
    '79bf867457a9823e3ae1d01f1c72bd44795a79a3bc15a6dc2735015e21ff42a8']
};

export function checkRoles(meshes) {
  need(meshes.length===160,'table-size');
  for (const r of roles) for (const slot of [r.right,r.left]) {
    const m=meshes[slot];
    need(m?.id===r.name+(slot===r.left?'-l':'-r') && m.geometry===r.name &&
      m.group===(r.name==='tibia'?'lower':'foot') && m.mirrorZ===(slot===r.left),'role-'+slot);
  }
}

function positions(input,data,slot,count,hash) {
  const item=input.meshes[slot], mesh=data.objects[slot], g=mesh.geometry;
  const p=g.getAttribute('position'), v=p.array;
  need(mesh instanceof T.Mesh && data.scene.children[slot]===mesh && mesh.name===item.id &&
    g.userData.localReflectionZ===item.mirrorZ && g.getIndex()===null &&
    p.count===count && p.itemSize===3 && v instanceof Float32Array &&
    sha(new Uint8Array(v.buffer,v.byteOffset,v.byteLength))===hash,'buffer-'+slot);
  return v;
}

// All material points, streamed in the original triangle order. Compare the
// lowest Y on each mesh only as a pose witness. No contact solver or floor fit.
function points(left,right,source,reference,j) {
  const a=new T.Vector3(), b=new T.Vector3(), c=new T.Vector3();
  const pred=new T.Matrix4(), ref=new T.Matrix4(), R=new T.Matrix4();
  let maxSq=0,maxMirrorSq=0,maxMinY=0;
  for (const [i,s] of source.samples.entries()) {
    const key=i<571;
    pred.fromArray(s.world[j]);
    ref.fromArray(reference[i].world[j]);
    if (key) R.fromArray(source.right[i][j+1]);
    let y=Infinity,yr=Infinity;
    for (let k=0;k<left.length;k+=3) {
      a.fromArray(left,k).applyMatrix4(pred);
      b.fromArray(left,k).applyMatrix4(ref);
      y=Math.min(y,a.y);
      yr=Math.min(yr,b.y);
      maxSq=Math.max(maxSq,a.distanceToSquared(b));
      if (key) {
        const corner=k+(k%9===0?0:k%9===3?3:-3);
        c.fromArray(right,corner).applyMatrix4(R);
        c.z=-c.z;
        maxMirrorSq=Math.max(maxMirrorSq,a.distanceToSquared(c));
      }
    }
    maxMinY=Math.max(maxMinY,Math.abs(y-yr));
  }
  need(Number.isFinite(maxSq+maxMirrorSq+maxMinY),'world-position');
  return {worldPoints:source.samples.length*left.length/3,maxMm:1000*Math.sqrt(maxSq),
    maxMinYDeltaMm:1000*maxMinY,rightKeyPoints:571*left.length/3,
    maxMirrorMm:1000*Math.sqrt(maxMirrorSq)};
}

export function geometry(input,data,source,reference) {
  verify(source);
  checkRoles(input.meshes);
  need(data.initial.sha256===QA160 && data.objects.length===160 && data.kind===input.kind,'scene');
  const arrays=new Set(),bySlot={};
  for (const [i,r] of roles.entries()) {
    const [count,rHash,lHash]=buffers[r.name];
    const right=positions(input,data,r.right,count,rHash);
    const left=positions(input,data,r.left,count,lHash);
    checkWinding(right,left);
    arrays.add(left.buffer);
    arrays.add(right.buffer);
    if (i) bySlot[r.left]={name:input.meshes[r.left].id,vertices:count,
      positionSha256:lHash,...points(left,right,source,reference,i-1)};
  }
  need(arrays.size===8,'shared-position');
  return {sceneSha256:QA160,objectsChecked:arrays.size,
    poseReference:input.kind==='c05'?'lower-left':'seek2',bySlot};
}
