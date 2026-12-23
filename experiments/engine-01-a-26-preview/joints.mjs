// The two key operations and rig below are literal excerpts from 865db89.
// preview.py checks them against the pinned source. The original wire is
// private to its Node CLI, whose eager batch loop is replaced by live events.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {donorLink} from '../engine-01-a-pelvis-femur/body.mjs';
import {fixed,need} from '../engine-01-a-left-hip/basis.mjs';

const eye=new Matrix4().toArray();

// The full relative transform already includes placement. Identity is the
// algebraic pass-through in this two-node call, never a donor neutral.
const rig=bindRig([{id:'femur-r',restWorld:eye},{id:'tibia-r',parentId:'femur-r',restWorld:eye}]);
need(rig.byId.size===2 && !rig.joints.size &&
  rig.byId.get('tibia-r').parent===rig.byId.get('femur-r'),'knee-parent');

function wire(rows,roles,ref) {
  const solveHip=donorLink(ref);
  let pending;
  function hip(i,t,parent) {
    pending=undefined;
    const k=rows[i];
    need(arguments.length===3 && Number.isInteger(i) && k && k.pose.time===t &&
      k.pose.index===i && k.pose.u===0,'hip-time');
    need(parent===k.right && parent.id===roles.R && parent.id.slot===128 &&
      parent.id.side==='R' && parent!==k.left && Object.isFrozen(parent.world.elements),'pelvis-role');
    const {rotation,sideChange,center}=k.command;
    const out=solveHip({pelvisWorld:parent.world,rotation,sideChange,center});
    pending={i,t,out};
    return out.bakedWorld;
  }
  function knee(i,t,current19) {
    const item=pending;
    pending=undefined;
    need(arguments.length===3 && item && item.i===i && item.t===t &&
      current19===item.out.bakedWorld && Object.isFrozen(current19.elements),'current-19');
    const local=rows[i].command.local;
    const pose=composeMatrixPose(rig,new Map([['femur-r',current19.elements],['tibia-r',local]]));
    need(pose.status==='solved' && pose.world.size===2 &&
      pose.world.get('femur-r').equals(current19),'knee-anchor');
    return fixed(pose.world.get('tibia-r'));
  }
  return {hip,knee};
}

const roles=Object.freeze({R:Object.freeze({slot:128,side:'R'}),L:Object.freeze({slot:127,side:'L'})});

// A key/hold consumes the actual R provider. Encapsulate its current pose
// before calling the original link. Numeric equality never selects a role.
export function connect(reference,commands,clock,left,right) {
  need(arguments.length===5 && left!==right && left.matrix!==right.matrix &&
    commands.length===571 && clock.length===571 && Object.isFrozen(commands),'providers');
  const rows=[], link=wire(rows,roles,reference);
  let active;
  function hip(hit,current128) {
    active=null;
    const {time,index:i,u,held}=hit, k=clock[i];
    need(arguments.length===2 && current128===right && current128!==left,'current-128');
    need(k && u===0 && (k.t===time || i===285 && held && time>=2 && time<=2.5) &&
      held===(i===285),'current-key');
    const parent=Object.freeze({id:roles.R,world:fixed(current128.matrix.clone())});
    rows[i]={pose:hit,right:parent,left,command:commands[i]};
    const femur=link.hip(i,time,parent);
    active=hit;
    return femur;
  }
  function knee(hit,current19) {
    const token=active;
    active=null;
    need(arguments.length===2 && token && token===hit,'current-event');
    return link.knee(hit.index,hit.time,current19);
  }
  return Object.freeze({hip,knee});
}
