// Isolated procedural robot. No producer metadata, exported file or archive input.
// Body commands are functions of the clock only. No original par or B values enter.
import * as T from 'three';
import {digest} from 'archive.mjs';
import {bilateralRobot} from 'leg-robot.mjs';
import * as legs from 'legs.mjs';
import {SLOTS,need} from 'thorax.mjs';
import {forecastWorld} from 'coupled-world.mjs';
import {demoOnly,slots} from 'feed.mjs';

const translate=(x,y,z)=>new T.Matrix4().makeTranslation(x,y,z);
const rx=a=>new T.Matrix4().makeRotationX(a);
const ry=a=>new T.Matrix4().makeRotationY(a);
const rz=a=>new T.Matrix4().makeRotationZ(a);
const groups=['T','L1','L2','L3','L4','L5'];
const side=()=>Object.fromEntries(['C','S','H','radius','ulna','K'].map(k=>[k,new T.Matrix4().toArray()]));

function part(s) {
  if (s<=106) return {id:'robot-lumbar-'+(s-101),size:[.134,.023,.132],
    at:[-.027,.17-(s-102)*.027,0]};
  if (s<=119) return {id:'robot-back-'+s,size:[.073,.021,.066],
    at:[-.098,.192+.026*(s-108),0]};
  if (s===159) return {id:'robot-front',size:[.034,.26,.056],at:[.124,.349,0]};
  const row=(s-135)>>1, sign=s%2===0?1:-1;
  const width=.155+.052*Math.sin(Math.PI*(row+1)/13);
  return {id:'robot-band-'+s,size:[.221,.016,width],at:[.011,.192+.026*row,sign*(width*.5+.004)]};
}

function pose(s,d) {
  const v=part(s), lumbar=s<=106;
  const level=lumbar?s-101:0;
  const origin=rz(-.065-.62*d).setPosition(-.02-.292*d,1.001-.422*d,0);
  return origin.multiply(translate(...v.at))
    .multiply(ry(.002*level*level*d)).multiply(rx(.012*level*d))
    .multiply(translate(level*.0007*d,0,-level*level*.00023*d));
}

function commands(c) {
  const d=c.pelvisDropMm/422;
  const delta={};
  for (const [level,key] of groups.entries()) {
    const scale=level===0?1:level/6;
    delta[key]=rz(.013*scale*d).multiply(ry(-.038*scale*d)).multiply(rx(.014*d*scale*scale))
      .setPosition(.018*d*scale,.005*d*scale*scale,-.019*d*scale).toArray();
  }
  // Unused envelope fields required by the existing validator. Neither side drives a mesh.
  return {...c,trunkDeg:8*d,lumbarFlexDeg:3*d,delta:{...delta,L:side(),R:side()}};
}

export function program(rows) {
  const clock=rows.map(({t,phase,pelvisDropMm,holdUntil})=>({
    t,phase,pelvisDropMm,...(holdUntil===undefined?{}:{holdUntil})}));
  const index=new Map(clock.map((c,i)=>[c.t,i]));
  const base={clock,sample(time) {
    const i=index.get(time);
    need(i!==undefined,'robot-keys-only');
    const d=clock[i].pelvisDropMm/422;
    return {time,index:i,u:0,mode:'key',held:i===285,
      world:Object.fromEntries(SLOTS.map(s=>[s,pose(s,d)]))};
  }};
  return {base,frames:clock.map(commands)};
}

// Separate column-major oracle for the synthetic recording. Never copy a forecast row.
export function product(a,b) {
  return Array.from({length:16},(_,k)=>{
    const col=k-k%4, row=k%4;
    let sum=0;
    for (let j=0;j<4;j++) sum+=a[4*j+row]*b[col+j];
    return sum;
  });
}

async function marker(s) {
  const {id,size}=part(s);
  const g=new T.BoxGeometry(...size), shape=g.toNonIndexed();
  const p=shape.getAttribute('position').array;
  const bytes=new Uint8Array(p.buffer,p.byteOffset,p.byteLength);
  const geometry={id,positionCount:p.length/3,positionsF32LE:btoa(String.fromCharCode(...bytes)),
    positionsSha256:await digest(bytes)};
  g.dispose();
  shape.dispose();
  return geometry;
}

// Fit synthetic marker IDs at the same slot numbers as the inlet. Only the robot
// fixture changes. Keep both legs, head, arms and neck as separate parts.
async function recording(input,base,frames,variant) {
  const keep=input.meshes.map((m,i)=>({m,i})).filter(({m,i})=>!legs.slots.includes(i) &&
    !/^(fin\d|frame|carapace|panel|accent-[rl]|inlay-[rl])$/.test(m.id) &&
    !/-bolt-?1-|-spindle-|^shoulder-plug-/.test(m.id));
  // The new fixture keeps a symmetric set of leg/arm accessories and the torso trim.
  const context=Array.from({length:160},(_,i)=>i).filter(n=>!slots.includes(n));
  need(keep.length===73 && new Set(keep.map(k=>k.i)).size===73,'robot-context');
  const meshes=input.meshes.slice();
  for (const [j,n] of context.entries()) meshes[n]=keep[j].m;
  for (const s of SLOTS) {
    const geometry=await marker(s);
    input.geometry.push(geometry);
    meshes[s]={id:geometry.id,geometry:geometry.id,group:s<=106?'brass':s<=119?'graphite':'porcelain',
      mirrorZ:false,support:false};
  }
  for (const [i,f] of input.frames.entries()) {
    const row=frames[i], raw=base.sample(f.t).world;
    const out=f.matrices.slice();
    for (const [j,n] of context.entries()) out[n]=f.matrices[keep[j].i];
    for (const n of SLOTS) {
      let key=n>=108?'T':'L'+(n-101);
      if (variant==='swap') key=key==='L5'?'L1':key==='L1'?'L5':key;
      const a=raw[n].toArray(), b=row.delta[key];
      out[n]=variant==='reverse'?product(a,b):product(b,a);
    }
    Object.assign(f,{matrices:out,trunkDeg:row.trunkDeg,lumbarFlexDeg:row.lumbarFlexDeg});
  }
  if (variant==='wrong-id') [meshes[102],meshes[106]]=[meshes[106],meshes[102]];
  if (variant==='target-clock') input.frames[285].holdUntil=2.49;
  input.meshes=meshes;
}

export async function fixture(variant='normal') {
  need(['normal','reverse','swap','wrong-id','target-clock'].includes(variant),'fixture-variant');
  const {input,drive:previous}=await bilateralRobot('normal');
  const {base,frames}=program(previous.frames);
  const ids=Object.fromEntries(SLOTS.map(s=>[s,part(s).id]));
  const forecast=await forecastWorld(base,frames);
  const drive=await demoOnly(previous,forecast,ids);
  await recording(input,base,frames,variant);
  return {input,drive,previous};
}
