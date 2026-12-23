// Synthetic exhibit only. Same meshes and reference by ID as 24. Solve
// the two-bar angles from lengths and drop, without reading any replay pose.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {robotKnee} from '../engine-01-a-24-preview/knee-robot.mjs';
import {frame} from './chain-format.mjs';
import {demoDrive} from './proximal.mjs';

const shift=(x,y,z)=>new Matrix4().makeTranslation(x,y,z);
const freeze=Object.freeze;
const reference=freeze({...frame,
  pelvisRest:freeze(shift(.012,.227-.008,-.151).toArray()),femurRest:freeze(new Matrix4().toArray()),
  p:freeze([-.012,.008,.151]),f:freeze([0,.227,0]),c:freeze([0,.227,0])});

function command(drop) {
  const d=drop/422, x=-.02-.292*d, y=1.001-.422*d;
  const L=Math.hypot(x,y-.138), axis=Math.atan2(-x,y-.138);
  const thigh=.454, shin=.433;
  const angle=(a,b)=>Math.acos((L*L+a*a-b*b)/(2*L*a));
  const a=axis+angle(thigh,shin), bend=-angle(thigh,shin)-angle(shin,thigh);
  const u=new Matrix4().makeRotationZ(a).elements;
  const local=shift(0,-thigh/2,0).multiply(new Matrix4().makeRotationZ(bend))
    .multiply(shift(0,-shin/2,0));
  return freeze({rotation:freeze([0,1,2,4,5,6,8,9,10].map(i=>u[i])),
    center:freeze([x,y,.151]),sideChange:freeze([0,0,0]),local:freeze(local.toArray())});
}

export function robotSource(clock,variant) {
  need(['normal','frozen-translation'].includes(variant),'demo-variant');
  const commands=clock.map(k=>command(k.pelvisDropMm));
  if (variant==='frozen-translation') {
    const fixed=commands[0].local.slice(12,15);
    for (const [i,c] of commands.entries()) {
      const local=freeze([...c.local.slice(0,12),...fixed,1]);
      commands[i]=freeze({...c,local});
    }
  }
  return {reference,commands:freeze(commands)};
}

export async function rightRobot(variant) {
  const {input,drive}=await robotKnee('normal');
  // Move only two robot pairs of labels AND their original tracks. The
  // synthetic right boot pieces retain their own IDs, geometry and slots.
  for (const [a,b,id] of [[0,121,'shin-r'],[1,119,'shank-r']]) {
    need(input.meshes[b].id===id,'robot-id');
    const swap=row=>{[row[a],row[b]]=[row[b],row[a]];};
    swap(input.meshes);
    for (const f of input.frames) swap(f.matrices);
  }
  const {reference,commands}=robotSource(drive.frames,variant);
  return {input,drive:await demoDrive(drive,reference,commands)};
}
