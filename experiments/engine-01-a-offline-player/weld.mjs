// One diagnostic body, two independently identified render instances. No hip or root registration.
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {digest, verifySource} from './archive.mjs';
import {checkReference, worldSampler} from './importer.mjs';
import {rigFiles} from './rigfiles.mjs';

const pins = {
  weld: 'f0eea0cd41b0a661d833a865c3be07c4543e357c275d7c62d4a88e8403a0a72a',
  topology: 'fd72d8de483a798181c00e4da681d823a98e3cdd14efb6ac3eb3113435590ee8',
  // Independent Float64LE packing of the source fit in THREE column order, metres.
  mount: 'e08e6422ef5ef7046db6441e2544905891da822c9a5f115d959f860216ffc56a',
  // Frame-major, slots 107/127/128, 16 Float64LE per object. seek2 witness #7923680035.
  c05: '3e335e0dc100ca37c345b04b92371e6e8861de4b09a66cdbac4b8eff3f0fd46c',
  seek2: 'ce2067020b875f848947c874e0b6832d35d4d14e43dfecffed89331479a496db'
};
const identities = [
  [107, 'sacrum', null, 'e9c26a3bfce8634bae8ac458e495240bfede2b0944249d92f926e39f99eec0ca'],
  [127, 'pelvis', 'L', '13299048db03dc06dcca633533830d4f8498bebd68229052a630b165720c51c4'],
  [128, 'pelvis', 'R', '3c4edd7817af3412a799fff47ee1db230f9b1f8e95e504d17612a38b9614e12a']
];

function need(ok, code) {
  if (!ok) throw new Error(code);
}

export async function weldSolver() {
  const files = rigFiles();
  const parse = async key => {
    need(await digest(files[key]) === pins[key], 'weld-source-' + key);
    return JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(files[key]));
  };
  const top = await parse('topology'), block = await parse('weld');
  const joints = top.joints.filter(j => j.child === 'pelvis');
  const edge = joints[0];
  need(joints.length === 1 && edge.source === 'fhs' && edge.parent === 'sacrum' &&
    edge.joint === 'pelvis_sacrum' && edge.coordinates.length === 0 &&
    block.pelvisSubtreeBodies[0] === edge.child && block.pelvisSubtreeJoints[0] === edge.joint &&
    block.scale === 1 && block.anatomicallyValidated === false, 'weld-topology');

  // donor.py::native_frames at 0dc4443. set() accepts rows, toArray() emits columns.
  const {rotation:r, translationM:p} = block.surfaceFit;
  const bind = new T.Matrix4().set(...r[0],p[0], ...r[1],p[1], ...r[2],p[2], 0,0,0,1).toArray();
  need(await digest(new Float64Array(bind)) === pins.mount, 'weld-metres-columns');
  // Identity is the boundary for the two-node solve. The caller supplies one sacrum pose.
  const rig = bindRig([
    {id:edge.parent, restWorld:new T.Matrix4().toArray()},
    {id:edge.child, parentId:edge.parent, restWorld:bind}
  ]);
  const child = rig.byId.get('pelvis');
  need(child.parent === rig.byId.get('sacrum') && child.parent.parent === null &&
    rig.byId.size === 2 && rig.joints.size === 0 && child.bind.elements.every((v,i) => v === bind[i]),
    'weld-parent');
  return external => {
    const solved = composeMatrixPose(rig, new Map([['sacrum', external.toArray()]]));
    const world = solved.world.get('pelvis'), anchor = solved.world.get('sacrum');
    need(solved.status === 'solved' && solved.world.size === 2 && anchor?.equals(external) &&
      world?.isMatrix4 && world.elements.every(Number.isFinite), 'weld-solve');
    Object.freeze(world.elements);
    Object.freeze(world);
    return {anchor, world};
  };
}

// Identity and instance guards are shared. They never sample a motion row.
export async function weldBindings(input, data) {
  verifySource(input);
  need(['c05','seek2'].includes(input.kind) && data.kind === input.kind &&
    data.frames === input.frames && data.clockHash === input.clockHash &&
    data.sourceHash === input.sourceHash, 'weld-origin');
  const fresh = await data.capture();
  checkReference(fresh); // hashes live Float32LE positions at their actual slots, including 107/127/128
  const links = identities.map(([slot, body, side, nameHash]) => {
    const meta = input.meshes[slot], source = data.objects[slot], id = source.name;
    const fields = JSON.parse(id), record = fresh.records[slot];
    need(record.slot === slot && record.nameHash === nameHash && fields.length === 6 &&
      fields[2] === body && fields[3] === side && meta.id === id && meta.geometry === id &&
      meta.group === (side ? 'pelvis' : 'spine') && meta.mirrorZ === false, 'weld-id');
    const {matrix, geometry} = source, position = geometry.getAttribute('position');
    const {array, version} = position;
    return (views, scene) => {
      const view = views[slot];
      need(source === data.objects[slot] && source === data.scene.children[slot] && source.matrix === matrix &&
        source.parent === data.scene && view === scene.children[slot] && view.parent === scene &&
        !source.matrixAutoUpdate && !view.matrixAutoUpdate && source.name === id && view.name === id &&
        source.geometry === geometry && view.geometry === geometry && geometry.getIndex() === null &&
        geometry.userData.localReflectionZ === false && geometry.getAttribute('position') === position &&
        position.array === array && position.version === version, 'weld-binding-' + slot);
    };
  });
  return (views, scene) => {
    for (const link of links) link(views, scene);
  };
}

export async function prepareWeld(input, data) {
  const check = await weldBindings(input, data);
  const tracks = data.frames.map(f => identities.flatMap(([slot]) => f.matrices[slot]));
  need(await digest(new Float64Array(tracks.flat())) === pins[data.kind], 'weld-tracks');
  const anchors = tracks.map(row => row.slice(0,16));
  const rows = data.frames.map(({t, holdUntil}) => ({t, holdUntil}));
  const sampleWorld = worldSampler(T), expected = new T.Matrix4();
  const solve = await weldSolver();
  return {
    rows, check,
    sample(index, u) {
      const source = data.objects[107];
      sampleWorld(expected, anchors[index], anchors[index+1] ?? anchors[index], u);
      need(source.matrixWorld.equals(expected) && source.matrix.equals(expected), 'weld-external-107');
      return solve(source.matrixWorld);
    }
  };
}
