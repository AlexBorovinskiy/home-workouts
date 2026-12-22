// Local geometry witness only. Nothing here supplies a pose to the lower forecast.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {QA160} from '../engine-01-a-offline-player/importer.mjs';
import {need,sha} from './left.mjs';

// c05 bdb796e4, original order retained by par_base and the seek2 lower partition.
// SHA-256 over actual Float32LE positions after the importer's Z reflection and winding swap.
const pairs = [
  {key:'femur',group:'femur',vertices:652212,right:19,left:40,
    r:'8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593',
    l:'352a01ffe97b437100e22a3fdacc6c93e501325a40396102a7f866e9da4d6803'},
  {key:'tibia',group:'lower',vertices:459408,right:0,left:21,
    r:'cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d',
    l:'f9f9b8213a5195a748bad9d21c5779297ded1d3ff774cd0a83aa502157054821'}
];

export function checkSlots(meshes) {
  need(meshes.length===160,'table-count');
  for (const p of pairs) for (const side of ['r','l']) {
    const m = meshes[side==='r' ? p.right : p.left];
    need(m?.id===p.key+'-'+side && m.geometry===p.key && m.group===p.group &&
      m.mirrorZ===(side==='l'),'slot-side');
  }
}

const corner = i => i + (i%9===0 ? 0 : i%9===3 ? 3 : -3);

export function checkWinding(right,left) {
  need(right.length===left.length && right.length>0 && right.length%9===0,'triangle-size');
  // Non-indexed triangles. Match each A,C,B corner to S applied to the corresponding A,B,C.
  for (let i=0;i<left.length;i+=3) {
    const j = corner(i);
    need(Object.is(left[i],right[j]) && Object.is(left[i+1],right[j+1]) &&
      Object.is(left[i+2],-right[j+2]),'mirror-winding');
  }
}

// Independent geometric check: W_L p_L versus S (W_R p_R) on corresponding triangle
// corners. Stream the original arrays without editing meshes or retaining transformed points.
function worldPoints(positions,frames,keys,bone) {
  const r = new T.Vector3(), l = new T.Vector3();
  const wr = new T.Matrix4(), wl = new T.Matrix4();
  let maxSq = 0;
  for (const [i,key] of keys.entries()) {
    wr.fromArray(frames[i].bones_right[bone]);
    wl.fromArray(bone==='femur' ? key.anchor : key.child);
    for (let k=0;k<positions.l.length;k+=3) {
      r.fromArray(positions.r,corner(k)).applyMatrix4(wr);
      r.z = -r.z;
      l.fromArray(positions.l,k).applyMatrix4(wl);
      maxSq = Math.max(maxSq,l.distanceToSquared(r));
    }
  }
  need(Number.isFinite(maxSq),'geometry-world');
  return {pointPairs:keys.length*positions.l.length/3,maxMm:1000*Math.sqrt(maxSq)};
}

export async function checkGeometry(input,data,locked,lower) {
  checkSlots(input.meshes);
  need(data.initial.sha256===QA160 && data.objects.length===160 && data.kind===input.kind,'scene');
  need(sha(lower)===locked.report.lowerSha256,'geometry-lower');
  const {frames} = JSON.parse(lower);
  const points = {};
  let vertices = 0;
  for (const p of pairs) {
    const positions = {};
    for (const side of ['r','l']) {
      const slot = side==='r' ? p.right : p.left;
      const o = data.objects[slot], g = o.geometry, a = g.getAttribute('position');
      need(o instanceof T.Mesh && o.name===input.meshes[slot].id && data.scene.children[slot]===o &&
        g.userData.localReflectionZ===(side==='l') && g.getIndex()===null &&
        a.count===p.vertices && a.itemSize===3 && a.array instanceof Float32Array,'mesh-side');
      const xyz = a.array;
      need(await digest(new Uint8Array(xyz.buffer,xyz.byteOffset,xyz.byteLength))===p[side],'positions');
      positions[side] = xyz;
    }
    checkWinding(positions.r,positions.l);
    points[p.key] = worldPoints(positions,frames,locked.forecast.keys,p.key);
    vertices += p.vertices;
  }
  return {kind:input.kind,objectsChecked:4,sceneSha256:data.initial.sha256,
    reflectedVertices:vertices,triangles:vertices/3,points};
}
