import test from 'node:test';
import assert from 'node:assert/strict';
import * as M from './ct-ankle-anatomical.mjs';

// Minimal Matrix4/Vector3 stand-ins so the test runs without three.js.
class V { constructor(x=0,y=0,z=0){this.x=x;this.y=y;this.z=z}
  clone(){return new V(this.x,this.y,this.z)} toArray(){return [this.x,this.y,this.z]}
  multiplyScalar(k){this.x*=k;this.y*=k;this.z*=k;return this}
  normalize(){const l=Math.hypot(this.x,this.y,this.z);this.x/=l;this.y/=l;this.z/=l;return this}
  applyMatrix4(m){const e=m.e,x=this.x,y=this.y,z=this.z;this.x=e[0]*x+e[4]*y+e[8]*z+e[12];this.y=e[1]*x+e[5]*y+e[9]*z+e[13];this.z=e[2]*x+e[6]*y+e[10]*z+e[14];return this} }
class Mx { constructor(){this.e=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]}
  makeTranslation(x,y,z){this.e=[1,0,0,0,0,1,0,0,0,0,1,0,x,y,z,1];return this}
  makeRotationAxis(a,t){const c=Math.cos(t),s=Math.sin(t),u=1-c,{x,y,z}=a;
    this.e=[u*x*x+c,u*x*y+s*z,u*x*z-s*y,0, u*x*y-s*z,u*y*y+c,u*y*z+s*x,0, u*x*z+s*y,u*y*z-s*x,u*z*z+c,0, 0,0,0,1];return this}
  clone(){const m=new Mx();m.e=this.e.slice();return m}
  multiply(m){const a=this.e,b=m.e,r=new Array(16).fill(0);
    for(let i=0;i<4;i++)for(let j=0;j<4;j++)for(let k=0;k<4;k++)r[j*4+i]+=a[k*4+i]*b[j*4+k];this.e=r;return this} }
const THREE={Vector3:V,Matrix4:Mx};

for (const side of ['r','l']) {
  test(`${side}: donor zero is identity`, () => {
    const z = M.anatomicalAnkleProfile(side).donorZeroClinicalDeg;
    const m = M.anatomicalTalocruralMotion(THREE, side, z, {toleranceKey:'0'});
    assert.ok(Math.abs(m.rotationDeg) < 1e-3);
    m.delta.e.forEach((v,i)=>assert.ok(Math.abs(v-[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1][i])<1e-4));
  });
  test(`${side}: axis point is fixed and mapping is monotonic`, () => {
    const p = M.anatomicalAnkleProfile(side);
    const m = M.anatomicalTalocruralMotion(THREE, side, 0, {toleranceKey:'0'});
    const c = new V(...p.centre).applyMatrix4(m.delta);
    c.toArray().forEach((v,i)=>assert.ok(Math.abs(v-p.centre[i])<1e-12));
    const t = p.rotationToClinical; for (let i=1;i<t.length;i++) assert.ok(t[i][1]>t[i-1][1]);
    assert.ok(Math.abs(M.rotationToClinical(side, M.clinicalToRotation(side, 5)) - 5) < 1e-9);
  });
  test(`${side}: envelope and standing`, () => {
    const [lo,hi] = M.anatomicalAnkleRange(side,'0');
    assert.equal(M.anatomicalTalocruralMotion(THREE, side, hi+1), null);
    assert.ok(M.anatomicalTalocruralMotion(THREE, side, hi+1, {clamp:true}).clinicalDeg === hi);
    const st = M.anatomicalStanding(side);
    assert.ok(st.clinicalDeg > lo && st.clinicalDeg < hi);
    assert.ok(Math.abs(st.subtalarDeg) < 5, 'standing subtalar near neutral');
  });
}

for (const side of ['r','l']) {
  test(`${side}: v2 chain composes and respects ranges`, () => {
    const p = M.anatomicalAnkleProfile(side);
    const st = p.standingV2;
    const c = M.anatomicalFootChain(THREE, side, {talocruralRotationDeg: st.talocruralRotationDeg, subtalarDeg: st.subtalarDeg, midtarsalDeg: st.midtarsalDeg});
    assert.ok(c && c.forefoot && c.calcaneus);
    // talar head centre is fixed by subtalar and midtarsal rotations relative to the talus
    const h = new V(...p.subtalarV2.centre);
    const viaTalus = h.clone().applyMatrix4(c.talus), viaFore = h.clone().applyMatrix4(c.forefoot);
    viaTalus.toArray().forEach((v,i)=>assert.ok(Math.abs(v-viaFore.toArray()[i])<1e-12));
    assert.equal(M.anatomicalSubtalarMotionV2(THREE, side, p.subtalarV2.pronationRangeDeg + 1), null);
    const lim = p.closedChainLimit.strict;
    assert.ok(lim.shankForwardDeg > p.plantedLimits['0'].shankForwardDeg - 3);
    const s0 = M.mortiseShift(THREE, side, st.talocruralRotationDeg, st.talocruralRotationDeg);
    assert.ok(Math.abs(s0.e[12])+Math.abs(s0.e[13])+Math.abs(s0.e[14]) < 1e-15);
    const s1 = M.mortiseShift(THREE, side, st.talocruralRotationDeg + 100, st.talocruralRotationDeg);
    assert.ok(Math.abs(Math.hypot(s1.e[12],s1.e[13],s1.e[14]) - 0.001) < 1e-9);
  });
}

test('v3: mirrored buffers keep outward normals and mirrored poses stay proper', () => {
  // a right-handed triangle with normal +z, offset from the origin along +z
  const p = new Float32Array([0,0,1, 1,0,1, 0,1,1]);
  const q = M.mirrorPositionsRightToLeft(p);
  const n = (a) => { const u=[a[3]-a[0],a[4]-a[1],a[5]-a[2]], v=[a[6]-a[0],a[7]-a[1],a[8]-a[2]];
    return [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]]; };
  assert.ok(n(p)[2] > 0 && n(q)[2] < 0, 'normal follows the reflected surface outward (z flips)');
  assert.ok(q.every((v,i)=>i%3!==2 || v<=0));
  const c=Math.cos(.3), s=Math.sin(.3);
  const R=[c,s,0,0, -s,c,0,0, 0,0,1,0, .1,.2,.3,1];
  const L=M.mirrorPoseRightToLeft(R);
  const det3=m=>m[0]*(m[5]*m[10]-m[9]*m[6])-m[4]*(m[1]*m[10]-m[9]*m[2])+m[8]*(m[1]*m[6]-m[5]*m[2]);
  assert.ok(Math.abs(det3(L)-1)<1e-12);
  assert.deepEqual(L.slice(12,15).map(x=>+x.toFixed(9)),[.1,.2,-.3]);
  const j=M.mirrorJoint({pivot:[1,2,3],axis:[.6,.5,.8]});
  assert.deepEqual(j,{pivot:[1,2,-3],axis:[-.6,-.5,.8]});
  const sym=M.symmetricModel(); assert.ok(sym.hipSeating.left.penetratingVerts===0);
  assert.equal(sym.closedChainLimit['r_mortise0.0'].shankForwardDeg, sym.closedChainLimit['l_mortise0.0'].shankForwardDeg);
});

test('axes are mirror-consistent: same angle sign = same motion on both sides (ANATOMY review)', () => {
  const r = M.anatomicalAnkleProfile('r'), l = M.anatomicalAnkleProfile('l');
  const mir = a => [-a[0], -a[1], a[2]];
  const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const norm = a => Math.hypot(...a);
  for (const [name, ar, al] of [['talocrural', r.axis, l.axis], ['subtalarV2', r.subtalarV2.axis, l.subtalarV2.axis], ['midtarsal', r.midtarsal.axis, l.midtarsal.axis]]) {
    assert.ok(dot(mir(ar), al) / (norm(ar) * norm(al)) > 0.95, name);
  }
});

test('subtalar guard admits the measured contact-free supination (historical endpoint -1.504 deg)', () => {
  for (const side of ['r', 'l']) {
    const p = M.anatomicalAnkleProfile(side).subtalarV2;
    assert.ok(p.supinationRangeDeg > 1.504);
    assert.notEqual(M.anatomicalSubtalarMotionV2(THREE, side, -1.504), null);
    assert.equal(M.anatomicalSubtalarMotionV2(THREE, side, -p.supinationRangeDeg - 0.5), null);
  }
});
