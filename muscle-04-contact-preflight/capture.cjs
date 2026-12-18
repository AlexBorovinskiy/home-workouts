// Synthetic CPU probe of the pinned geometry and display only. No OUT input.
'use strict';
const vm = require('node:vm');
const fs = require('node:fs');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const {renderer, geometry, display, model, keys, keysSha} = JSON.parse(fs.readFileSync(0, 'utf8'));
const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
// Refuse substituted scripts even when this helper is invoked on its own.
assert.equal(digest(renderer), '1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b');
assert.equal(digest(geometry), '4f36468a58d3ed16d2e0c7380004e451246f2567dab2626f5dd03c835e999758');
assert.equal(digest(display), 'b451b2fb9c7f630942b08f752484d0c79f47abc5d7884739348af6066114d40f');
assert.equal(model.synthetic, true);
const document = {
  getElementById(id) {
    if (id === 'triceps-keys') return {textContent: keys, dataset: {sha256: keysSha}};
    return {dataset: {}, setAttribute() {}};
  }
};
const ctx = {document, TextEncoder, structuredClone};
ctx.self = ctx.window = ctx;
vm.createContext(ctx);
for (const source of [renderer, geometry, display]) vm.runInContext(source, ctx);
const T = ctx.THREE;

function snapshot(part) {
  const {index, attributes} = part.geometry;
  const p = attributes.position.array;
  assert(p.every(Number.isFinite));
  // Preserve signed zero and all Float32 bits across the process boundary.
  const data = Buffer.alloc(p.length * 4);
  p.forEach((value, i) => data.writeFloatLE(value, i * 4));
  return {xyz: data.toString('base64'), indices: Array.from(index.array)};
}

async function capture() {
  const {layer, frames} = model;
  const names = layer.shared.achilles.members;
  const ids = [...names, 'achilles'];
  const parts = Object.fromEntries(ids.map(id => [id, ctx.makeSkin(T, layer, id)]));
  const mode = await ctx.tricepsDisplay(T, model, digest, assert.ok);
  const result = [];
  const rows = JSON.parse(keys).rows;
  for (const [k, f] of frames.entries()) {
    const m = {tibia: new T.Matrix4().fromArray(f.matrices[0])};
    mode.update(ids, parts, m, k, 0);
    assert.equal(mode.mode(), 'C');
    assert.equal(mode.state().source, 'python-key');
    const row = {};
    for (const id of names) {
      const {points, radii} = rows[k].bellies[id];
      const sections = layer.profiles[id].map((g, i) => ({
        ...g, body: 'world', local: points[i], radii: radii[i]
      }));
      // Isolate withJunction by comparing the same guides with baseline=true.
      const base = ctx.makeSkin(T, {...layer, profiles: {[id]: sections}}, id, true);
      base.update({...m, world: new T.Matrix4()});
      const c = snapshot(parts[id]), old = snapshot(base);
      assert.deepEqual(c.indices, old.indices);
      row[id] = {...c, legacy: old.xyz};
    }
    result.push(row);
  }
  process.stdout.write(JSON.stringify(result));
}

capture().catch(error => { console.error(error); process.exitCode = 1; });
