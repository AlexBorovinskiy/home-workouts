// Generated exhibit only. No anatomical geometry, external pose file or B.
// Reuse all 146 other robot parts and their old motion by ID. The nine-slot
// demo stored the fourteen port-side tread pieces at scattered indices.
// Move those slots to 26..39 and replace only those demo pieces.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {synthetic} from '../engine-01-a-nine-preview/demo.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {followers} from './roles.mjs';
import {demoDrive} from './distal.mjs';

function geometry(r) {
  // Design offsets are local to the synthetic toe shell. Mirror once via
  // the same mesh importer as every other port-side robot component.
  const pieces=[];
  const part=(x,y,z,w,h,d,a=0,e=.55)=>{
    const g=new T.SphereGeometry(1,20,12);
    const p=g.getAttribute('position').array;
    for (let j=0;j<p.length;j++) p[j]=Math.sign(p[j])*Math.abs(p[j])**e;
    g.scale(w,h,d).rotateZ(a).translate(x-.201,y-.066,z);
    const buffer=g.toNonIndexed();
    pieces.push(buffer.getAttribute('position').array);
    buffer.dispose();
    g.dispose();
  };
  if (r.slot===26) {
    part(.068,.037,0,.19,.022,.099,0,.42);
    for (let j=0;j<13;j++) part(-.094+.027*j,.0105,0,.0085,.0105,.073,0,.25);
  } else if (!r.ray) {
    const j=r.slot-27;
    // Three narrow guards wrap over the boot.
    part(-.074+.062*j,.102,0,.021,.056,.099,-.16+j*.08,.47);
  } else {
    const z=.036*(r.ray-3), k=Math.abs(r.ray-3), taper=k*k;
    if (r.family==='metatarsal')
      part(.147,.147-.003*taper,z,.063,.014,.0155,-.19,.53);
    else
      part(.232-.002*taper,.106-.004*taper,z,.042,.018,.0155,-.62,.55);
  }
  const a=new Float32Array(pieces.reduce((n,p)=>n+p.length,0));
  let cursor=0;
  for (const p of pieces) {a.set(p,cursor);cursor+=p.length;}
  return a;
}

function encoded(raw) {
  let s='';
  for (let i=0;i<raw.length;i+=8192) s+=String.fromCharCode(...raw.subarray(i,i+8192));
  return btoa(s);
}

export const demoId=r=>(r.slot===25?'toe':r.slot===26?'sole':r.slot<30?'guard_'+(r.slot-26):
  (r.family==='metatarsal'?'rail_':'tip_')+r.ray)+'-l';

export async function exhibit(variant) {
  need(['normal','shift'].includes(variant),'demo-variant');
  const {input,prediction}=await synthetic(variant);
  const drive=await demoDrive(prediction);
  for (const r of followers) {
    const i=r.slot, id=demoId(r), name=id.slice(0,-2);
    const old=i===26?'sole-l':'tread'+(i-27)+'-l';
    const k=input.meshes.findIndex(m=>m.id===old);
    need(k>39 && input.meshes[k].support && input.meshes[k].mirrorZ,'robot-route');
    const a=geometry(r), raw=new Uint8Array(a.buffer);
    const key='demo-'+name;
    input.geometry.push({id:key,positionCount:a.length/3,positionsF32LE:encoded(raw),
      positionsSha256:await digest(raw)});
    input.meshes[k]=input.meshes[i];
    input.meshes[i]={id,geometry:key,mirrorZ:true,group:i===26?'rubber':'shell',support:true};
    for (const f of input.frames) {
      f.matrices[k]=f.matrices[i];
      // Reference side from the robot's original independent command law.
      f.matrices[i]=f.matrices[25].slice();
    }
  }
  return {input,drive};
}
