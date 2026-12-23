// Two current providers from the unchanged 26. Identity binds on variable
// edges only pass full columns through the core. No neutral inferred here.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {fixed,need} from '../engine-01-a-left-hip/basis.mjs';
import {added} from './leg-roles.mjs';

const eye=new Matrix4();
const variable=[2,3,4,20];
const nodes=[0,1,2,3,4,19,20];
const roles=new Map(added.map(r=>[r.slot,r]));
const name=i=>i===0?'tibia-r':i===19?'femur-r':roles.get(i).id;

// Shared by the source seal and live events. No matrix or slot argument
// can be supplied in place of the two bound object references.
export function connect(mount,commands,clock,tibia,femur) {
  need(arguments.length===5 && tibia!==femur && tibia.matrix!==femur.matrix &&
    commands.length===571 && clock.length===571 && Object.isFrozen(commands) &&
    Object.isFrozen(mount) && eye.equals(new Matrix4().fromArray(mount)),'leg-input');
  const rig=bindRig(nodes.map(i=>{
    const parent=roles.get(i)?.parent;
    return {id:name(i),parentId:parent===undefined?null:name(parent),restWorld:i===1?mount:eye.toArray()};
  }));
  for (const [j,i] of nodes.entries()) {
    const link=rig.byId.get(name(i)), p=[null,0,0,2,3,null,19][j];
    need(link.bind.equals(eye) && link.parent===(p===null?null:rig.byId.get(name(p))),'right-edge-'+i);
  }
  function solve(hit,current0,current19) {
    need(arguments.length===3 && current0===tibia && current19===femur,'leg-provider');
    const {index:i,time,u,held}=hit, k=clock[i];
    need(k && Number.isInteger(i) && u===0 && held===(i===285) &&
      (time===k.t || held && time>=2 && time<=k.holdUntil && k.holdUntil===2.5),'leg-clock');
    const row=commands[i];
    need(Object.isFrozen(row) && row.length===4 && row.every(Object.isFrozen),'right-commands');
    const input=new Map([[name(0),current0.matrix.elements],[name(19),current19.matrix.elements]]);
    variable.forEach((slot,j)=>input.set(name(slot),row[j]));
    const {status,world}=composeMatrixPose(rig,input);
    need(status==='solved' && world.size===7 && world.get(name(0)).equals(current0.matrix) &&
      world.get(name(19)).equals(current19.matrix) && world.get(name(1)).equals(current0.matrix),'right-anchor');
    const solved={};
    for (const i of [1,...variable]) solved[i]=fixed(world.get(name(i)));
    return Object.freeze(solved);
  }
  return solve;
}

// The fourteen views have no command input. Each consumes this invocation's
// finished placement of 4. This is also true at interpolated world times.
export function distribute(read,write) {
  let representative;
  for (const {slot,parent} of added) {
    const value=parent===4?representative:read(slot);
    need(value?.isMatrix4,'missing-placement-'+slot);
    const placed=write(slot,value);
    if (slot===4) representative=placed;
  }
}
