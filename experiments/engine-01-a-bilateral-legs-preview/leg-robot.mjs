// Synthetic robot only. Never accepts a profile, recording or factor file.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,inverse} from '../engine-01-a-left-hip/basis.mjs';
import {rightRobot} from '../engine-01-a-26-preview/right-robot.mjs';
import {demoDrive} from './legs.mjs';

const freeze=Object.freeze;
export const robotMount=freeze(new Matrix4().toArray());
const shift=(x,y,z)=>new Matrix4().makeTranslation(x,y,z);

// Analytic two-bar design. The reference scene gets its own original robot
// drive. Commands here use only the clock and the nominal dimensions.
export function robotCommands(clock,variant='normal') {
  need(['normal','fixed-radius','fixed-transfer','wrong-side'].includes(variant),'demo-variant');
  return freeze(clock.map(k=>{
    const d=k.pelvisDropMm/422, x=-.02-.292*d, y=1.001-.422*d;
    const L=Math.hypot(x,y-.138), shin=.433, thigh=.454;
    const beta=Math.atan2(-x,y-.138)-Math.acos((L*L+shin*shin-thigh*thigh)/(2*L*shin));
    const shank=new Matrix4().makeRotationZ(beta)
      .setPosition(-Math.sin(beta)*shin/2,.138+Math.cos(beta)*shin/2,.151);
    const boot=new Matrix4().makeRotationZ(-.064*d).multiply(new Matrix4().makeRotationX(.043*d))
      .setPosition(.068+.004*d,.088+.002*d,.151+.001*d);
    const heel=new Matrix4().makeRotationY(-.041*d).multiply(new Matrix4().makeRotationZ(.018*d))
      .setPosition(-.062-.001*d,.071+.003*d,.151);
    const toe=shift(.201,.066,.151);
    const radius=.105+(variant==='fixed-radius'?0:.018*d);
    const plate=shift(0,-.227,0).multiply(new Matrix4().makeRotationZ(-.11-1.23*d))
      .multiply(new Matrix4().makeRotationY(1.34+.17*d)).multiply(shift(0,0,radius));
    const row=[inverse(shank).multiply(boot),inverse(boot).multiply(heel),inverse(heel).multiply(toe),plate];
    if (variant==='fixed-transfer') row[1].setPosition(-.13,-.017,0);
    if (variant==='wrong-side') {
      // Deliberately wrong synthetic control, still a proper rigid transform.
      for (const j of [2,6,8,9,11,14]) row[0].elements[j]*=-1;
    }
    return freeze(row.map(m=>freeze(m.toArray())));
  }));
}

export async function bilateralRobot(variant='normal') {
  const {input,drive}=await rightRobot('normal');
  const forecast=await demoDrive(drive,robotMount,robotCommands(drive.frames,variant));
  // Reorder only in this fixture. Previous 26 and all remaining context
  // meshes retain their exact geometry, IDs, and playback columns by ID.
  for (let i=2;i<=18;i++) {
    const name=['boot','heel','toe','sole'][i-2]??'tread'+(i-6);
    const j=input.meshes.findIndex(m=>m.id===name+'-r');
    need(j>41 && !input.meshes[j].mirrorZ && input.meshes[j].support,'demo-support');
    const swap=a=>{[a[i],a[j]]=[a[j],a[i]];};
    swap(input.meshes);
    for (const k of input.frames) swap(k.matrices);
    if (i>4) {
      // Existing procedural buffers are in the native, unreflected frame.
      const model=input.meshes[i+21];
      input.meshes[i]={...model,mirrorZ:false,id:model.id.replace(/-l$/,'-r')};
    }
  }
  // Independent reference playback in this demo. 1, 4 and 20 already
  // have the matching reference trajectories in the previous fixture.
  for (const k of input.frames) {
    const d=k.pelvisDropMm/422;
    k.matrices[2]=new Matrix4().makeRotationZ(-.064*d).multiply(new Matrix4().makeRotationX(.043*d))
      .setPosition(.068+.004*d,.088+.002*d,.151+.001*d).toArray();
    k.matrices[3]=new Matrix4().makeRotationY(-.041*d).multiply(new Matrix4().makeRotationZ(.018*d))
      .setPosition(-.062-.001*d,.071+.003*d,.151).toArray();
    for (let i=5;i<=18;i++) k.matrices[i]=k.matrices[4].slice();
  }
  return {input,drive:forecast};
}
