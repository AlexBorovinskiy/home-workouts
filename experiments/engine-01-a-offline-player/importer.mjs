import {clockDigest, digest, freezeMotion, verifySource} from './archive.mjs';

// Independent target #7925334209. The runtime witness is built only from live scene children.
export const QA160 = '551460469aca1265cd43e685ffcbd38c97522ae00744d65bd4ff5b318ac75542';
const requiredPositions = {
  19:  '8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593',
  107: '233a5a745995a5a928e2842aa9e3723c08ea12329548e3b48b1743bc0798d921',
  127: '7cae6c9e1503df0efdd6a527f671608ebc3f849f93b38acc44f0f2d059adc786',
  128: 'b632ad973beca89142a3a8e30589db5d8567957cc973ec36d719368911ca3cc4'
};

function check(ok, code) {
  if (!ok) throw new Error(code);
}

function byteView(array) {
  return new Uint8Array(array.buffer, array.byteOffset, array.byteLength);
}

function decode(text, Type, length) {
  check(typeof text === 'string' && Number.isSafeInteger(length) && length > 0, 'encoding');
  const raw = atob(text);
  check(raw.length === length * Type.BYTES_PER_ELEMENT, 'byte-length');
  const bytes = new Uint8Array(raw.length);
  for (let k = 0; k < raw.length; k++) bytes[k] = raw.charCodeAt(k);
  return new Type(bytes.buffer);
}

async function localBuffer(source) {
  const n = source.positionCount;
  check(Number.isSafeInteger(n) && n >= 3, 'vertex-count');
  const positions = decode(source.positionsF32LE, Float32Array, n * 3);
  check(await digest(byteView(positions)) === source.positionsSha256, 'source-positions');
  for (let i = 0; i < positions.length; i++) check(Number.isFinite(positions[i]), 'nonfinite-position');
  let indices = null;
  if ('indicesLE' in source) {
    check([16, 32].includes(source.indexBits) && source.indexCount % 3 === 0, 'index-format');
    indices = decode(source.indicesLE, source.indexBits === 16 ? Uint16Array : Uint32Array, source.indexCount);
    for (let k = 0; k < indices.length; k++) check(indices[k] < n, 'index-range');
  } else {
    check(!('indexBits' in source) && !('indexCount' in source) && n % 3 === 0, 'nonindexed-format');
  }
  return {positions, indices};
}

function makeBuffer(T, raw, mirror) {
  const xyz = mirror ? raw.positions.slice() : raw.positions;
  const indices = mirror && raw.indices ? raw.indices.slice() : raw.indices;
  if (mirror) {
    for (let i = 2; i < xyz.length; i += 3) xyz[i] = -xyz[i];
    // Reflection reverses orientation. Exchange the last two corners of each triangle.
    const array = indices ?? xyz, stride = indices ? 1 : 3;
    for (let i = 0; i < array.length; i += stride * 3) {
      for (let k = i + stride; k < i + stride * 2; k++) {
        const tmp = array[k];
        array[k] = array[k + stride];
        array[k + stride] = tmp;
      }
    }
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute('position', new T.BufferAttribute(xyz, 3));
  if (indices) geometry.setIndex(new T.BufferAttribute(indices, 1));
  geometry.computeVertexNormals();
  geometry.computeBoundingBox();
  geometry.userData.localReflectionZ = mirror;
  return geometry;
}

export async function snapshotScene(scene) {
  const records = [], names = new Set(), buffers = new Set();
  let indexed = 0, reflected = 0, vertexCount = 0, triangleCount = 0, positionBytes = 0;
  for (const mesh of scene.children) {
    if (!mesh.isMesh) continue; // Lights and GridHelper are scene references.
    check(mesh.parent === scene && mesh.matrixAutoUpdate === false, 'scene-parent');
    check(typeof mesh.name === 'string' && mesh.name && !names.has(mesh.name), 'mesh-name');
    names.add(mesh.name);
    const g = mesh.geometry, a = g.getAttribute('position'), ix = g.getIndex();
    check(a?.isBufferAttribute && !a.normalized && a.itemSize === 3 && a.array instanceof Float32Array &&
      a.count * 3 === a.array.length, 'position-attribute');
    check(ix === null || (ix.isBufferAttribute && !ix.normalized && ix.itemSize === 1 &&
      (ix.array instanceof Uint16Array || ix.array instanceof Uint32Array) && ix.count === ix.array.length),
    'index-attribute');
    const vertices = a.count, triangles = (ix ? ix.count : vertices) / 3;
    check(Number.isInteger(triangles) && triangles > 0, 'triangle-count');
    const slot = records.length;
    // Lexicographic field order matches Python's sort_keys=True, compact JSON.
    records.push({
      indexHash: ix === null ? null : await digest(byteView(ix.array)),
      nameHash: await digest(mesh.name),
      positionHash: await digest(byteView(a.array)),
      slot, triangles, vertices
    });
    vertexCount += vertices;
    triangleCount += triangles;
    positionBytes += a.array.byteLength;
    if (ix !== null) indexed++;
    if (g.userData.localReflectionZ) reflected++;
    buffers.add(g);
  }
  check(records.length > 0, 'no-mesh');
  return {records, sha256: await digest(JSON.stringify(records)), count: records.length,
    indexed, reflected, buffers: buffers.size, vertices: vertexCount, triangles: triangleCount, positionBytes};
}

export function checkReference(result) {
  check(result.count === 160 && result.buffers === 160 && result.indexed === 60 && result.reflected === 53,
    'object-counts');
  for (const [slot, hash] of Object.entries(requiredPositions)) {
    const row = result.records[slot];
    check(row.positionHash === hash && row.indexHash === null, 'position-slot-' + slot);
  }
  check(result.sha256 === QA160, 'object-digest');
}

const palette = {
  pelvis: 0xef9060, femur: 0xf3c995, patella: 0xeda268, lower: 0xf2d1a9, foot: 0x8ab8c6,
  spine: 0xf2ddbf, thorax: 0xffe9c9, skull: 0xfff3dc, shoulder: 0xaecbd1, arm: 0x9cbfcd,
  hand: 0x8caeba, porcelain: 0xf2e7cf, shell: 0xc4d5d0, graphite: 0x293941, rubber: 0x182227,
  brass: 0xf3863f, visor: 0x132a32, cyan: 0x56f1cb, porcelainDark: 0x95adaa
};

function checkFrames(frames, count) {
  check(Array.isArray(frames) && frames.length >= 3 && frames[0].t === 0, 'frames');
  for (let i = 0; i < frames.length; i++) {
    const f = frames[i];
    check(Number.isFinite(f.t) && (!i || f.t > frames[i - 1].t) && Number.isFinite(f.pelvisDropMm),
      'clock');
    if ('holdUntil' in f) check(f.t < f.holdUntil && f.holdUntil < frames[i + 1]?.t, 'hold');
    check(Array.isArray(f.matrices) && f.matrices.length === count, 'frame-count');
    for (const row of f.matrices) {
      check(Array.isArray(row) && row.length === 16 && row.every(Number.isFinite) &&
        row[3] === 0 && row[7] === 0 && row[11] === 0 && row[15] === 1, 'frame-matrix');
    }
  }
}

export async function checkCapturedClock(frames, clockHash) {
  check(await clockDigest(frames) === clockHash, 'changed-clock');
}

export async function importReplay(T, input) {
  const {kind, meshes, frames, floorY} = input;
  check(['demo', 'c05', 'seek2'].includes(kind), 'source-kind');
  verifySource(input);
  check(T.REVISION === '186' && new Uint8Array(new Uint16Array([1]).buffer)[0] === 1, 'runtime');
  check(Number.isFinite(floorY) && Array.isArray(meshes) && meshes.length, 'replay');
  checkFrames(frames, meshes.length);
  // Archives arrive protected. The generated demo first crosses this boundary here.
  if (kind === 'demo') freezeMotion(input);
  const clockHash = await clockDigest(frames);
  check(clockHash === input.clockHash, 'import-clock');
  const needed = new Map(), names = new Set();
  for (const {id, geometry, mirrorZ} of meshes) {
    check(typeof id === 'string' && id && !names.has(id), 'duplicate-id');
    check(typeof geometry === 'string' && geometry && typeof mirrorZ === 'boolean', 'mesh-mapping');
    names.add(id);
    if (!needed.has(geometry)) needed.set(geometry, new Set());
    needed.get(geometry).add(mirrorZ);
  }
  const scene = new T.Scene(), cache = new Map(), seen = new Set(), materials = new Map();
  try {
    for await (const row of input.geometry) {
      check(typeof row.id === 'string' && !seen.has(row.id), 'duplicate-geometry');
      seen.add(row.id);
      if (!needed.has(row.id)) continue;
      const raw = await localBuffer(row);
      for (const mirror of needed.get(row.id)) {
        cache.set(JSON.stringify([row.id, mirror]), makeBuffer(T, raw, mirror));
      }
    }
    if (kind !== 'demo') check(seen.size === 139 && needed.size === 107, 'geometry-counts');
    for (const row of meshes) {
      const geometry = cache.get(JSON.stringify([row.geometry, row.mirrorZ]));
      check(geometry, 'missing-geometry');
      if (!materials.has(row.group)) {
        const color = palette[row.group] ?? palette.lower;
        materials.set(row.group, new T.MeshStandardMaterial({
          color, roughness: row.group === 'visor' ? .24 : .68, metalness: .1,
          side: T.DoubleSide, emissive: row.group === 'cyan' ? color : 0
        }));
      }
      const mesh = new T.Mesh(geometry, materials.get(row.group));
      mesh.name = row.id;
      mesh.matrixAutoUpdate = false;
      scene.add(mesh);
    }
    const objects = Object.freeze(scene.children.slice());
    const initial = await snapshotScene(scene);
    if (kind !== 'demo') checkReference(initial);
    const playback = worldPlayback(T, objects, frames);
    playback.seek(0);
    const data = {kind, scene, objects, frames, floorY, playback, initial, clockHash, sourceHash: input.sourceHash,
      async capture() {
        const current = scene.children.filter(row => row.isMesh);
        check(current.length === objects.length && current.every((m, i) => m === objects[i]), 'scene-order');
        const fresh = await snapshotScene(scene);
        if (kind !== 'demo') checkReference(fresh);
        check(fresh.sha256 === initial.sha256, 'changed-objects');
        await checkCapturedClock(frames, clockHash);
        return fresh;
      }, dispose};
    // Only the motion bindings are read-only on the consumer. The scene remains editable.
    const fixed = {writable: false, configurable: false};
    return Object.defineProperties(data, {frames: fixed, floorY: fixed});
  } catch (error) {
    dispose();
    throw error;
  }
  function dispose() {
    for (const item of cache.values()) item.dispose();
    for (const m of materials.values()) m.dispose();
    scene.clear();
  }
}


// Same viewer TRS operation for the live scene and the pinned external-input check.
export function worldSampler(T) {
  const p = new T.Vector3(), q = new T.Quaternion(), s = new T.Vector3();
  const p1 = p.clone(), q1 = q.clone(), s1 = s.clone(), temp = new T.Matrix4();
  return (matrix, left, right, u) => {
    matrix.fromArray(left);
    if (u && !left.every((x, k) => x === right[k])) {
      matrix.decompose(p, q, s);
      temp.fromArray(right).decompose(p1, q1, s1);
      matrix.compose(p.lerp(p1, u), q.slerp(q1, u), s.lerp(s1, u));
    }
    return matrix;
  };
}

// Original world transforms only. No neutral, new hierarchy, FK or scalar solver.
export function worldPlayback(T, objects, frames) {
  const end = frames.at(-1).t;
  const bottom = frames.reduce((best, f, i) => f.pelvisDropMm > frames[best].pelvisDropMm ? i : best, 0);
  const sampleWorld = worldSampler(T);
  function seek(seconds) {
    check(Number.isFinite(seconds), 'seek-time');
    const time = Math.max(0, Math.min(end, seconds));
    let lo = 0, hi = frames.length;
    while (lo + 1 < hi) {
      const mid = (lo + hi) >>> 1;
      if (frames[mid].t <= time) lo = mid;
      else hi = mid;
    }
    const a = frames[lo], b = frames[lo + 1] ?? a, from = a.holdUntil ?? a.t;
    const u = time > from ? (time - from) / (b.t - from) : 0;
    for (let j = 0; j < objects.length; j++) {
      const mesh = objects[j], left = a.matrices[j], right = b.matrices[j];
      sampleWorld(mesh.matrix, left, right, u);
      mesh.matrixWorldNeedsUpdate = true;
    }
    const depth = a.pelvisDropMm + u * (b.pelvisDropMm - a.pelvisDropMm);
    return {time, index: lo, u, depth, held: a.holdUntil !== undefined && u === 0};
  }
  return {end, bottom, seek};
}
