// No script from a user archive is executed. Only these immutable deliveries are inputs.
const packages = {
  c05: {
    size: 50581610, members: 19, keys: 337,
    archive: 'c9816dfa919a3dffd022f50e900dceaae0d17e3b44b516fa79b94fb80781cea6',
    playback: 'replay-data.js', viewer: 'viewer.js',
    viewerHash: '7181bde93b164b4faf481e4805c64f7a5dad8b897b416f696244d8c4ad342da3',
    replay: '30f58b971346b3e755d990900dded15d4df61f61bd72b5264e603cb5664a5e35',
    clock: '46ab3d38030415a06c77055b3ec3ba889055ee267c3a19b2e524a230600cbfae'
  },
  seek2: {
    size: 56131164, members: 25, keys: 571,
    archive: '989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222',
    playback: 'shoulder-replay.js', viewer: 'par-viewer.js',
    viewerHash: '5a86150e68f74caf137b5a5c2fca9bb5d6a75c8df5e91bcb35b7a9e0d8dc23ba',
    replay: '69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae',
    clock: 'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3'
  }
};
const threeArchiveHash = '1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b';
const tableHash = '41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8';
const textDecoder = new TextDecoder('utf-8', {fatal: true});
const opened = new WeakMap();

function requireArchive(ok, code) {
  if (!ok) throw new Error(code);
}

export async function digest(input) {
  const bytes = typeof input === 'string' ? new TextEncoder().encode(input) : input;
  const hash = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), v => v.toString(16).padStart(2, '0')).join('');
}

// Read only requested members in memory. No output paths, ZIP64, or arbitrary input archives.
const crcTable = Uint32Array.from({length: 256}, (_, i) => {
  for (let bit = 0; bit < 8; bit++) i = (i >>> 1) ^ ((i & 1) ? 0xedb88320 : 0);
  return i;
});

function directory(raw, count, inflate) {
  const view = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
  const u16 = i => view.getUint16(i, true), u32 = i => view.getUint32(i, true);
  const end = raw.length - 22;
  requireArchive(u32(end) === 0x06054b50 && !u16(end + 20) &&
    u16(end + 10) === count && u16(end + 8) === count, 'zip-directory');
  const entries = new Map();
  let cursor = u32(end + 16);
  requireArchive(cursor + u32(end + 12) === end, 'zip-length');
  for (let j = 0; j < count; j++) {
    requireArchive(u32(cursor) === 0x02014b50 && !(u16(cursor + 8) & 1), 'zip-entry');
    const n = u16(cursor + 28);
    const name = textDecoder.decode(raw.subarray(cursor + 46, cursor + 46 + n));
    requireArchive(!entries.has(name), 'zip-duplicate');
    entries.set(name, cursor);
    cursor += 46 + n + u16(cursor + 30) + u16(cursor + 32);
  }
  requireArchive(cursor === end, 'zip-end');
  return async name => {
    const k = entries.get(name);
    requireArchive(k !== undefined, 'zip-missing');
    const p = u32(k + 42), method = u16(k + 10), size = u32(k + 24);
    requireArchive(u32(p) === 0x04034b50 && u16(p + 8) === method && [0, 8].includes(method) &&
      textDecoder.decode(raw.subarray(p + 30, p + 30 + u16(p + 26))) === name, 'zip-header');
    const start = p + 30 + u16(p + 26) + u16(p + 28);
    const compressed = raw.subarray(start, start + u32(k + 20));
    const result = method === 0 ? compressed : await inflate(compressed);
    requireArchive(result.byteLength === size, 'zip-size');
    let crc = 0xffffffff;
    for (let i = 0; i < size; i++) crc = crcTable[(crc ^ result[i]) & 255] ^ (crc >>> 8);
    requireArchive((~crc >>> 0) === u32(k + 16), 'zip-crc');
    return result;
  };
}

async function inflateBrowser(bytes) {
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

function inert(bytes, prefix, suffix, list = false) {
  const js = textDecoder.decode(bytes);
  requireArchive(js.startsWith(prefix) && js.endsWith(suffix), 'json-envelope');
  const body = js.slice(prefix.length, -suffix.length);
  return JSON.parse(list ? '[' + body + ']' : body);
}

export async function clockDigest(frames) {
  // Canonical JS numbers, with the producer phase and depth as well as time and hold.
  return digest(JSON.stringify(frames.map(({t, phase, pelvisDropMm, holdUntil}) =>
    ({t, phase, pelvisDropMm, holdUntil}))));
}

export function identify(size) {
  const kind = Object.keys(packages).find(k => packages[k].size === size);
  requireArchive(kind, 'archive-size');
  return kind;
}

export function verifySource(input) {
  const source = opened.get(input);
  if (!source && input.kind === 'demo') return;
  requireArchive(source && source.kind === input.kind && source.meshes === input.meshes &&
    source.frames === input.frames && source.geometry === input.geometry &&
    source.sourceHash === input.sourceHash && source.clockHash === input.clockHash, 'source-origin');
}

// Seal the plain source rows once, before handing out any references. The input
// shell protects floorY and the frames binding. Do not traverse geometry or THREE.
export function freezeMotion(input) {
  for (const frame of input.frames) {
    for (const matrix of frame.matrices) Object.freeze(matrix);
    Object.freeze(frame.matrices);
    Object.freeze(frame);
  }
  Object.freeze(input.frames);
  return Object.freeze(input);
}

export async function openArchive(bytes, expected, inflate = inflateBrowser) {
  const kind = identify(bytes.length), cfg = packages[kind];
  requireArchive(!expected || expected === kind, 'wrong-source');
  requireArchive(await digest(bytes) === cfg.archive, 'archive-identity');
  const read = directory(bytes, cfg.members, inflate);
  requireArchive(await digest(await read('three-offline.js')) === threeArchiveHash &&
    await digest(await read(cfg.viewer)) === cfg.viewerHash, 'viewer-identity');
  const script = await read(cfg.playback);
  requireArchive(await digest(script) === cfg.replay, 'replay-identity');
  const data = inert(script, 'window.CT_REPLAY = ', ';\n');
  requireArchive(data.schema === 'claude-v5d-ct-replay-v1' && data.geometry.length === 0 &&
    data.meshes.length === 160 && data.frames.length === cfg.keys, 'replay-schema');
  const table = data.meshes.map(({geometry, group, id, mirrorZ}) => ({geometry, group, id, mirrorZ}));
  requireArchive(await digest(JSON.stringify(table)) === tableHash, 'mesh-table');
  requireArchive(await clockDigest(data.frames) === cfg.clock, 'source-clock');
  if (kind === 'seek2') {
    const p = data.inputProvenance;
    requireArchive(data.sourceCommit === '52660aa992b9c9d488b968d9b26e6b4e219cdadf' &&
      p.shoulder.generator === data.sourceCommit &&
      p.shoulder.builder === '368d3b457df0e29b4f6a1fcdadd59a3671d813f2' &&
      p.lower.blob === '643b9b0ca99fe01cfcf00577054637bb0aa9ea2f' &&
      p.lp.blob === '25e3f991596a0315fa88af70d2e71460b161cb2f', 'provenance');
  }
  const geometry = async function* () {
    for (let n = 0; n < 13; n++) {
      const part = await read('ct-geometry-' + String(n).padStart(2, '0') + '.js');
      yield* inert(part, 'window.CT_REPLAY.geometry.push(', ');\n', true);
    }
  };
  const input = {kind, meshes: data.meshes, frames: data.frames, floorY: data.floorY,
    geometry: geometry(), sourceHash: cfg.replay, clockHash: cfg.clock};
  opened.set(input, {...input});
  return freezeMotion(input);
}
