import {visualSquatMeshKey} from './ct-visual-squat-orbit.mjs';

const upperGroups = new Set(['AAH', 'CTNeck', 'CTPelvis', 'CTShoulder', 'CTSkull', 'CTThorax']);
const chunkBytes = 512 * 1024;

export function upperBodyMeshKeys(standing) {
  if (standing?.version !== 1 || typeof standing.rigReference !== 'string' ||
      !Array.isArray(standing.meshKeys) || standing.meshKeys.length !== 160 ||
      new Set(standing.meshKeys).size !== standing.meshKeys.length) {
    throw Error('Expected the archived 160-mesh CT standing track');
  }
  const keys = standing.meshKeys.filter(key => {
    const [group, , , , , representation] = JSON.parse(key);
    if (!upperGroups.has(group)) return false;
    if (representation !== 'mesh') throw Error('Unexpected non-mesh upper-body representation ' + key);
    return true;
  });
  if (keys.length !== 118) throw Error('Expected 118 upper-body and pelvis meshes in the archived CT track');
  return keys;
}

function describeBuffer(array) {
  const {buffer, byteOffset, byteLength} = array;
  return new Uint8Array(buffer, byteOffset, byteLength);
}

async function sha256(bytes) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return Array.from(digest, value => value.toString(16).padStart(2, '0')).join('');
}

function encode(bytes) {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 32768) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 32768));
  }
  return btoa(binary);
}

async function writeBuffer(writeChunk, file, bytes) {
  for (let offset = 0; offset < bytes.length; offset += chunkBytes) {
    await writeChunk({file, offset, base64: encode(bytes.subarray(offset, offset + chunkBytes))});
  }
}

export async function exportCtV5dUpperAssets({meshes, standing, published, writeChunk}) {
  if (new Uint8Array(new Uint16Array([1]).buffer)[0] !== 1) throw Error('Expected little-endian CT geometry');
  const meshKeys = upperBodyMeshKeys(standing);
  const wanted = new Set(meshKeys);
  const found = new Map();
  for (const mesh of meshes) {
    if (!mesh.isMesh) continue;
    const key = visualSquatMeshKey(mesh);
    if (!wanted.has(key)) continue;
    if (found.has(key)) throw Error('Duplicate registered CT mesh ' + key);
    found.set(key, mesh);
  }
  if (found.size !== wanted.size) {
    throw Error('Missing registered CT meshes ' + meshKeys.filter(key => !found.has(key)).join(', '));
  }
  const original = Object.values(published?.registrations ?? {});
  if (published?.rigReference !== standing.rigReference || original.length !== 9 ||
      new Set(original.map(row => row.key)).size !== 9 || original.some(row => !wanted.has(row.key))) {
    throw Error('Expected all nine source surface registrations in the published axial audit');
  }
  const registrations = new Map(original.map(row => [row.key, row]));
  const entries = [];
  for (const [number, id] of meshKeys.entries()) {
    const mesh = found.get(id);
    const position = mesh.geometry.getAttribute('position');
    if (!(position?.array instanceof Float32Array) || position.itemSize !== 3 || !position.count ||
        !position.array.every(Number.isFinite)) throw Error('Invalid original CT positions ' + id);
    const positions = describeBuffer(position.array);
    const positionsSha256 = await sha256(positions);
    const check = registrations.get(id);
    if (check && (check.positionsSha256 !== positionsSha256 || check.positionCount !== position.count)) {
      throw Error('Registered CT asset differs from the original audit ' + id);
    }
    const [group, module, body, side, sourceFile] = JSON.parse(id);
    const name = 'meshes/' + String(number).padStart(3, '0');
    const positionsFile = name + '.f32';
    await writeBuffer(writeChunk, positionsFile, positions);
    const index = mesh.geometry.getIndex();
    const entry = {id, group, module, body, side, sourceFile, color: mesh.material.color.getHex(),
      positionCount: position.count, positionsFile, positionsSha256, indexCount: index?.count ?? 0};
    if (index) {
      const indexType = index.array instanceof Uint16Array ? 'u16' : index.array instanceof Uint32Array ? 'u32' : null;
      if (!indexType || !index.count || index.count % 3 || !index.array.every(value => value < position.count)) {
        throw Error('Invalid original CT triangle indices ' + id);
      }
      const indices = describeBuffer(index.array);
      entry.indexType = indexType;
      entry.indicesFile = name + '.' + indexType;
      entry.indicesSha256 = await sha256(indices);
      await writeBuffer(writeChunk, entry.indicesFile, indices);
    } else if (position.count % 3) throw Error('Incomplete non-indexed CT triangles ' + id);
    entries.push(entry);
  }
  return {schema: 'ct-v5d-upper-assets-v1', rigReference: standing.rigReference,
    positionEncoding: 'Float32LE XYZ in the original registered mesh coordinates',
    indexEncoding: 'Unsigned little-endian triangle indices (optional)',
    archivedAxialRegistrationsVerified: original.length, meshKeys, meshes: entries};
}
