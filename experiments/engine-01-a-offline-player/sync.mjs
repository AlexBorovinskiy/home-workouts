import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {Color, Matrix4, Mesh, MeshStandardMaterial, Scene} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {preparePair} from './knee.mjs';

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

// This scene borrows geometries, never writes to the source, and does not own a clock or camera.
// The selected child has no source-matrix binding, even temporarily.
export async function createComparison(input, data, files) {
  const spec = await preparePair(input, data, files);
  const {parent, child, parentId, childId, bind, deltas, rows} = spec;
  const external = data.objects[parent], reference = data.objects[child];
  const rig = bindRig([
    {id:parentId, restWorld:new Matrix4().toArray()},
    {id:childId, parentId, restWorld:bind}
  ]);
  const root = rig.byId.get(parentId), node = rig.byId.get(childId);
  requireSync(root && node && rig.byId.size === 2 && rig.joints.size === 0 && root.parent === null &&
    node.parent === root && node.bind.elements.every((n, i) => n === bind[i]), 'pair-parent');
  const anchors = data.frames.map(f => f.matrices[parent].slice());
  const scene = new Scene(), materials = new Map();
  const externalMat = new MeshStandardMaterial({color:0xff913e, roughness:.52});
  const engineMat = new MeshStandardMaterial({color:0x2ceed2, emissive:0x07584c, roughness:.46});
  const muted = new Color(0x658389);
  const views = data.objects.map((source, i) => {
    const selected = i === child;
    if (!materials.has(source.material)) {
      const m = source.material.clone();
      m.color.lerp(muted, .36);
      materials.set(source.material, m);
    }
    const mat = selected ? engineMat : i === parent ? externalMat : materials.get(source.material);
    const mesh = new Mesh(source.geometry, mat);
    mesh.name = source.name;
    mesh.matrixAutoUpdate = false;
    mesh.userData.poseSource = selected ? 'unavailable' : 'recorded-world';
    if (selected) mesh.visible = false;
    else mesh.matrix = source.matrix;
    scene.add(mesh);
    return mesh;
  });
  const output = views[child];
  let stamp = null, result = null;
  function clear() {
    output.visible = false;
    output.userData.poseSource = 'unavailable';
    stamp = result = null;
  }

  function verify(pose) {
    requireSync(stamp && stamp.time === pose.time && stamp.index === pose.index &&
      stamp.u === pose.u && stamp.held === pose.held, 'time-desync');
    requireSync(external.name === parentId && data.objects[parent] === external &&
      data.scene.children[parent] === external && external.parent === data.scene &&
      views[parent].matrix === external.matrix && views[parent].name === parentId, 'wrong-parent');
    requireSync(reference.name === childId && data.scene.children[child] === reference &&
      output.name === childId && output.parent === scene && scene.children[child] === output &&
      output.geometry === reference.geometry && !output.matrixAutoUpdate, 'wrong-child');
    requireSync(views.every((mesh, i) => i === child || (mesh.matrix === data.objects[i].matrix &&
      mesh.userData.poseSource === 'recorded-world' && mesh === scene.children[i] &&
      data.objects[i] === data.scene.children[i])), 'source-binding');
    if (result) {
      requireSync(output.visible && output.userData.poseSource === 'composeMatrixPose' &&
        output.matrix === result.world && output.matrix !== reference.matrix &&
        output.matrixWorld.equals(result.world) && external.matrixWorld.equals(result.anchor) &&
        external.matrix.equals(result.anchor), 'engine-substitution');
    } else {
      requireSync(!output.visible && output.userData.poseSource === 'unavailable', 'engine-gap');
    }
    return stamp;
  }

  function sample(pose, requestedTime) {
    clear();
    try {
      const {time, index, u, held} = pose;
      requireSync(time === requestedTime && locate(rows, time) === index, 'time-desync');
      const key = rows[index], from = key.holdUntil ?? key.t;
      const expected = time > from ? (time - from) / (rows[index + 1].t - from) : 0;
      requireSync(key.t === data.frames[index].t && key.holdUntil === data.frames[index].holdUntil &&
        u === expected && held === (key.holdUntil !== undefined && expected === 0), 'time-desync');
      let maxAbs = null, translationMm = null;
      const exact = time === key.t;
      if (exact) {
        data.scene.updateMatrixWorld(true);
        requireSync(external.name === parentId && !external.matrixAutoUpdate &&
          anchors[index].every((v, k) => v === external.matrixWorld.elements[k]), 'external-parent');
        const sources = new Map([[parentId, external.matrixWorld.toArray()], [childId, deltas[index]]]);
        requireSync(sources.size === 2 && sources.has(parentId) && sources.has(childId), 'pose-sources');
        const solved = composeMatrixPose(rig, sources);
        const world = solved.world.get(childId), anchor = solved.world.get(parentId);
        requireSync(solved.status === 'solved' && solved.world.size === 2 && world?.isMatrix4 &&
          world.elements.every(Number.isFinite) && anchor?.equals(external.matrixWorld), 'engine-solve');
        // Preserve the exact core object. Replacing it with even a numerically identical
        // copy of the reference must not be reported as a successful solve.
        Object.freeze(world.elements);
        Object.freeze(world);
        output.matrix = world;
        output.userData.poseSource = 'composeMatrixPose';
        output.visible = true;
        result = {world, anchor};
        const diff = world.elements.map((x, k) => x - reference.matrixWorld.elements[k]);
        maxAbs = Math.max(...diff.map(Math.abs));
        translationMm = 1000 * Math.hypot(...diff.slice(12,15));
        requireSync(Number.isFinite(maxAbs) && Number.isFinite(translationMm), 'comparison-nonfinite');
      }
      scene.updateMatrixWorld(true);
      stamp = Object.freeze({time, index, u, held, parent, child, sourceCount: views.length - 1,
        engineCount: exact ? 1 : 0, method: exact ? 'composeMatrixPose' : null, maxAbs, translationMm});
      return verify(pose);
    } catch (err) {
      clear();
      throw err;
    }
  }

  return {scene, output, sample, verify, clear,
    // Playback in key mode presents exactly one shared source timestamp. No
    // interpolated ENGINE sample is manufactured during the hold or on a free seek.
    keyTime(t) { return rows[locate(rows, t)].t; },
    dispose() {
      clear();
      scene.clear();
      for (const m of materials.values()) m.dispose();
      externalMat.dispose();
      engineMat.dispose();
    }};
}
