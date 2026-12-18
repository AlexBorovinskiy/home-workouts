// Private pipe for export_c.py. Evaluate only the exact pinned C page.
'use strict';
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const vm = require('node:vm');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const HTML = '8ebff63c58bf47d4d2b769144fa2f6b63413bd37fb42ed938c4cae8a02ac9b05';
const NAMES = ['soleus', 'gastroc_med', 'gastroc_lat', 'achilles'];

function segment(source, from, to) {
  const a = source.indexOf(from), b = source.indexOf(to, a + from.length);
  assert(a >= 0 && b > a && a === source.lastIndexOf(from) && b === source.lastIndexOf(to));
  return source.slice(a,b);
}

function bytes(a) {
  return Buffer.from(a.buffer, a.byteOffset, a.byteLength);
}

// Bind the display slots before the first update. The original, static
// fibre attribute witnesses construction order. It is not a tissue label.
function identity(part) {
  const g = part.geometry, p = g.attributes.position.array;
  const f = g.attributes.fibre.array, ix = g.index.array;
  const n = part.count, size = 2 + 32*(n-1);
  assert.equal(Object.prototype.toString.call(p), '[object Float32Array]');
  assert.equal(p.length, 3*size);
  assert.equal(f.length, 4*size);
  assert(ix.every(i => Number.isInteger(i) && i >= 0 && i < size));
  const ids = new Int32Array(3*size);
  for (let slot = 0; slot < size; ++slot) {
    const pole = slot === 0 || slot === size-1;
    const ring = pole ? (slot ? n : 0) : 1 + Math.floor((slot-1)/32);
    const j = pole ? -1 : (slot-1)%32;
    assert.equal(f[4*slot+2], Math.fround(ring/n));
    if (!pole) {
      const angle = 2*Math.PI*j/32;
      assert.equal(f[4*slot], Math.fround(Math.cos(angle)));
      assert.equal(f[4*slot+1], Math.fround(Math.sin(angle)));
    }
    ids.set([slot, ring, j], 3*slot);
  }
  const fibreHash = sha(bytes(f)), indexHash = sha(bytes(ix));
  return {
    topology: {count:n, capRing:part.capIndex, ids:bytes(ids).toString('base64'),
      faces:bytes(new Int32Array(ix)).toString('base64'), fibreSha256:fibreHash},
    read() {
      assert(g === part.geometry && g.index.array === ix && g.attributes.position.array === p);
      assert(g.attributes.fibre.array === f && sha(bytes(f)) === fibreHash && sha(bytes(ix)) === indexHash);
      assert(p.every(Number.isFinite));
      const centers = new Float64Array(part.centers.flatMap(c => c.toArray()));
      assert(centers.every(Number.isFinite));
      return {V:bytes(p).toString('base64'), C:bytes(centers).toString('base64')};
    }
  };
}

async function capture() {
  const html = fs.readFileSync(0);
  assert.equal(sha(html), HTML);
  assert.equal(require('node:os').endianness(), 'LE');
  const scripts = [...html.toString('utf8').matchAll(/<script[^>]*>(.*?)<\/script>/gs)].map(m=>m[1]);
  assert.equal(scripts.length, 6);
  const [three, model, geometry, keys, display, app] = scripts;
  const document = {getElementById(id) {
    if (id === 'triceps-keys') return {textContent:keys, dataset:{sha256:sha(keys)}};
    return {dataset:{}, setAttribute() {}};
  }};
  const scope = {document, TextEncoder, structuredClone, data:JSON.parse(model)};
  scope.window = scope.self = scope;
  vm.createContext(scope);
  for (const script of [three, geometry, display]) vm.runInContext(script, scope);
  const {THREE:T, data, makeSkin, tricepsDisplay, capPoints} = scope;
  const {layer, frames} = data;
  assert.deepEqual(layer.shared.achilles.path, ['join','heel']);
  const mode = await tricepsDisplay(T, data, sha, assert.ok);
  const parts = {}, bindings = {}, topology = {};
  for (const name of NAMES) {
    const part = parts[name] = makeSkin(T,layer,name);
    const binding = bindings[name] = identity(part);
    topology[name] = {...binding.topology, capPoints:capPoints(name)};
  }

  // Copy verbatim the key decomposition, clock and pose prefix through
  // display.update. No scene meshes, controls or drawing are needed here.
  Object.assign(scope, {T, display:mode, ids:NAMES, skin:parts, bones:[]});
  const sample = vm.runInContext([
    'const {layer,frames,bodies,meshes}=data;',
    segment(app, '  const clamp = ', '  const fmt = '),
    segment(app, '    const v3=', '    const hemi ='),
    segment(app, '    const matrices=', '    let selected='),
    segment(app, '    function pose(t) {', '      divider.matrix.copy('),
    'return {time,index,alpha,matrices}; } pose'
  ].join('\n'), scope);

  const times = [frames[0].t, frames[120].t, (frames[120].t+frames[121].t)/2,
                 frames[154].t, (frames[154].t+frames[154].holdUntil)/2];
  const poses = [];
  for (const t of times) {
    const {time,index,alpha,matrices} = sample(t);
    const {mode:version,source,profile} = mode.state();
    assert.equal(version, 'C');
    assert.equal(time, t);
    assert.equal(source, alpha === 0 ? 'python-key' : 'interpolated-pose');
    const surfaces = {};
    for (const name of NAMES) {
      const points = name === 'achilles' ? [profile.join,profile.heel] : profile.bellies[name].points;
      const controls = parts[name].controls;
      assert.equal(controls.length, points.length);
      controls.forEach((v,i) => {
        assert(v.toArray().every((x,j)=>Object.is(x,points[i][j])));
      });
      assert.deepEqual(points[name === 'achilles' ? 0 : points.length-1], profile.join);
      surfaces[name] = bindings[name].read();
    }
    const bodyToWorld = Object.fromEntries(['tibia','fibula','femur','calcaneus'].map(
      b=>[b,matrices[b].toArray()]));
    poses.push({time,index,alpha,source,profile,bodyToWorld,surfaces});
  }
  process.stdout.write(JSON.stringify({topology, poses, rimRadiiM:layer.rimRadiiM}));
}

capture().catch(() => {
  // Avoid printing VM source or data on a failed assertion.
  console.error('C capture refused');
  process.exitCode = 2;
});
