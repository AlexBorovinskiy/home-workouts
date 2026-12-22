import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {Color, Matrix4, Mesh, MeshStandardMaterial, Scene} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {preparePair} from './knee.mjs';
import {prepareWeld} from './weld.mjs';

export function checkSampleClock(rows, frames, pose, requestedTime) {
  const {time, index, u, held} = pose;
  requireSync(time === requestedTime && locate(rows, time) === index, 'time-desync');
  const key = rows[index], from = key.holdUntil ?? key.t;
  const expected = time > from ? (time - from) / (rows[index + 1].t - from) : 0;
  requireSync(key.t === frames[index].t && key.holdUntil === frames[index].holdUntil &&
    rows[index+1]?.t === frames[index+1]?.t &&
    u === expected && held === (key.holdUntil !== undefined && expected === 0), 'time-desync');
  return key;
}

function requireSync(ok, code) {
  if (!ok) throw new Error(code);
}

function locate(rows, t) {
  requireSync(Number.isFinite(t) && t >= rows[0].t && t <= rows.at(-1).t, 'time-range');
  let lo = 0, hi = rows.length;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >>> 1;
    if (rows[mid].t <= t) lo = mid;
    else hi = mid;
  }
  return lo;
}

function kneeSolver(spec, data) {
  const {parent, parentId, childId, bind, deltas} = spec;
  const external = data.objects[parent];
  const rig = bindRig([
    {id:parentId, restWorld:new Matrix4().toArray()},
    {id:childId, parentId, restWorld:bind}
  ]);
  const root = rig.byId.get(parentId), node = rig.byId.get(childId);
  requireSync(root && node && rig.byId.size === 2 && rig.joints.size === 0 && root.parent === null &&
    node.parent === root && node.bind.elements.every((n, i) => n === bind[i]), 'pair-parent');
  const anchors = data.frames.map(f => f.matrices[parent].slice());
  return index => {
    requireSync(external.name === parentId && !external.matrixAutoUpdate &&
      anchors[index].every((v, k) => v === external.matrixWorld.elements[k]), 'external-parent');
    const sources = new Map([[parentId, external.matrixWorld.toArray()], [childId, deltas[index]]]);
    requireSync(sources.size === 2 && sources.has(parentId) && sources.has(childId), 'pose-sources');
    const solved = composeMatrixPose(rig, sources);
    const world = solved.world.get(childId), anchor = solved.world.get(parentId);
    requireSync(solved.status === 'solved' && solved.world.size === 2 && world?.isMatrix4 &&
      world.elements.every(Number.isFinite) && anchor?.equals(external.matrixWorld), 'engine-solve');
    Object.freeze(world.elements);
    Object.freeze(world);
    return {world, anchor};
  };
}

// This scene borrows geometries, never writes to the source, and does not own a clock or camera.
// Selected children have no source-matrix binding, even temporarily.
export async function createComparison(input, data, files) {
  const knee = input.kind === 'demo' || files ? await preparePair(input, data, files) : null;
  const weld = input.kind === 'demo' ? null : await prepareWeld(input, data);
  const solveKnee = knee && kneeSolver(knee, data);
  const {parent, child, parentId, childId} = knee ?? {};
  const external = data.objects[parent], reference = data.objects[child];
  const rows = knee?.rows ?? weld.rows;
  const halves = weld ? [127,128] : [];
  const computed = new Set(halves);
  if (knee) computed.add(child);
  const scene = new Scene(), materials = new Map();
  const externalMat = new MeshStandardMaterial({color:0xff913e, roughness:.52});
  const engineMat = new MeshStandardMaterial({color:0x2ceed2, emissive:0x07584c, roughness:.46});
  const muted = new Color(0x658389);
  const views = data.objects.map((source, i) => {
    const selected = computed.has(i);
    if (!materials.has(source.material)) {
      const m = source.material.clone();
      m.color.lerp(muted, .36);
      materials.set(source.material, m);
    }
    const anchor = i === parent || (weld && i === 107);
    const mat = selected ? engineMat : anchor ? externalMat : materials.get(source.material);
    const mesh = new Mesh(source.geometry, mat);
    mesh.name = source.name;
    mesh.matrixAutoUpdate = false;
    mesh.userData.poseSource = selected ? 'unavailable' : 'recorded-world';
    if (selected) mesh.visible = false;
    else mesh.matrix = source.matrix;
    scene.add(mesh);
    return mesh;
  });
  const output = views[child], pelvisOutputs = halves.map(slot => views[slot]);
  let stamp = null, result = null, pelvisResult = null;
  function clear() {
    for (const slot of computed) {
      views[slot].visible = false;
      views[slot].userData.poseSource = 'unavailable';
    }
    stamp = result = pelvisResult = null;
  }

  function show(slot, world) {
    const mesh = views[slot];
    mesh.matrix = world;
    mesh.userData.poseSource = 'composeMatrixPose';
    mesh.visible = true;
    const diff = world.elements.map((x, k) => x - data.objects[slot].matrixWorld.elements[k]);
    const maxAbs = Math.max(...diff.map(Math.abs));
    const rotationMaxAbs = Math.max(...diff.slice(0,11).map(Math.abs));
    const translationMm = 1000 * Math.hypot(...diff.slice(12,15));
    requireSync(Number.isFinite(maxAbs) && Number.isFinite(translationMm), 'comparison-nonfinite');
    return Object.freeze({slot, maxAbs, rotationMaxAbs, translationMm});
  }

  function verifySolved(slot, anchorSlot, solved) {
    const mesh = views[slot], anchor = data.objects[anchorSlot];
    // Reject even a numerically identical copy of the recorded target.
    requireSync(mesh.visible && mesh.userData.poseSource === 'composeMatrixPose' &&
      mesh.matrix === solved.world && mesh.matrix !== data.objects[slot].matrix &&
      mesh.matrixWorld.equals(solved.world) && anchor.matrixWorld.equals(solved.anchor) &&
      anchor.matrix.equals(solved.anchor), 'engine-substitution');
  }

  function verify(pose) {
    requireSync(stamp && stamp.time === pose.time && stamp.index === pose.index &&
      stamp.u === pose.u && stamp.held === pose.held, 'time-desync');
    if (knee) {
      requireSync(external.name === parentId && data.objects[parent] === external &&
        data.scene.children[parent] === external && external.parent === data.scene &&
        views[parent].matrix === external.matrix && views[parent].name === parentId, 'wrong-parent');
      requireSync(reference.name === childId && data.scene.children[child] === reference &&
        output.name === childId && output.parent === scene && scene.children[child] === output &&
        output.geometry === reference.geometry && !output.matrixAutoUpdate, 'wrong-child');
      if (result) verifySolved(child, parent, result);
      else requireSync(!output.visible && output.userData.poseSource === 'unavailable', 'engine-gap');
    }
    if (weld) {
      weld.check(views, scene);
      for (const slot of halves) verifySolved(slot, 107, pelvisResult);
    }
    requireSync(views.every((mesh, i) => computed.has(i) || (mesh.matrix === data.objects[i].matrix &&
      mesh.userData.poseSource === 'recorded-world' && mesh === scene.children[i] &&
      data.objects[i] === data.scene.children[i])), 'source-binding');
    return stamp;
  }

  function sample(pose, requestedTime) {
    clear();
    try {
      const {time, index, u, held} = pose;
      const key = checkSampleClock(rows, data.frames, pose, requestedTime);
      let kneeError = null, pelvis = null;
      const exact = time === key.t;
      data.scene.updateMatrixWorld(true);
      if (weld) {
        weld.check(views, scene);
        pelvisResult = weld.sample(index, u);
        const errors = halves.map(slot => show(slot, pelvisResult.world));
        pelvis = Object.freeze({body:'pelvis', external:107, method:'composeMatrixPose',
          sampling:exact ? 'key' : held ? 'hold' : 'interpolated', errors:Object.freeze(errors)});
      }
      if (knee && exact) {
        result = solveKnee(index);
        kneeError = show(child, result.world);
      }
      scene.updateMatrixWorld(true);
      const kneeStatus = knee && Object.freeze({parent, child, method:result ? 'composeMatrixPose' : null,
        maxAbs:kneeError?.maxAbs ?? null, translationMm:kneeError?.translationMm ?? null});
      // Retain the prior knee fields for existing probes. Overall counts refer to meshes.
      stamp = Object.freeze({time, index, u, held, ...kneeStatus, knee:kneeStatus, pelvis,
        sourceCount:views.length - computed.size, engineCount:halves.length + Number(!!result),
        bodyCount:Number(!!pelvisResult) + Number(!!result)});
      return verify(pose);
    } catch (err) {
      clear();
      throw err;
    }
  }

  return {scene, output, pelvisOutputs, sample, verify, clear,
    // Paired Play presents one shared key. Free seek can solve only the weld between keys.
    keyTime(t) { return rows[locate(rows, t)].t; },
    dispose() {
      clear();
      scene.clear();
      for (const m of materials.values()) m.dispose();
      externalMat.dispose();
      engineMat.dispose();
    }};
}
