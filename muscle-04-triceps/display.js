'use strict';
// The four display meshes use the original makeSkin and its common rim.
// The three other groups, skeleton matrices, controller and clock stay in A/B.
async function tricepsDisplay(T, model, digest, check) {
  const el = id => document.getElementById(id);
  const node = el('triceps-keys');
  check(await digest(new TextEncoder().encode(node.textContent)) === node.dataset.sha256,
    'Неверный хеш данных режима C.');
  const {schema, rows} = JSON.parse(node.textContent);
  const {layer, frames, bodies} = model;
  const profiles = layer.profiles;
  const bellies = layer.shared.achilles.members;
  const affected = new Set([...bellies, 'achilles']);
  const standing = Object.fromEntries(bodies.map((body,i) =>
    [body, new T.Matrix4().fromArray(frames[0].matrices[i])]));
  const world = (g, m) => new T.Vector3().fromArray(g.local).applyMatrix4(m[g.body]);
  const [upper, lower] = profiles.achilles;
  const length = world(upper, standing).distanceTo(world(lower, standing));
  check(schema === 'muscle-04/triceps-display-deform-v1' && rows.length === frames.length &&
    rows.every((r,i) => r.t === frames[i].t && bellies.every(k =>
      r.bellies[k].points.length === profiles[k].length &&
      r.bellies[k].radii.length === profiles[k].length)), 'Нарушена привязка режима C к ключам.');

  // For off-key poses use the same rule as triceps_deform.py (47a76034)
  // on the actual interpolated matrices. Blending two world-space tendon
  // vectors directly could shorten the tendon and move its heel off the bone.
  function arc(points) {
    const distances = [0];
    for (let i=1; i<points.length; ++i) {
      distances.push(distances.at(-1) + points[i].distanceTo(points[i-1]));
    }
    return distances;
  }
  function frusta(points, guides) {
    let volume = 0;
    const area = i => guides[i].radii[0] * guides[i].radii[1];
    for (let i=1; i<points.length; ++i) {
      const a = area(i-1), b = area(i);
      volume += Math.PI * points[i].distanceTo(points[i-1]) / 3 * (a + Math.sqrt(a*b) + b);
    }
    return volume;
  }
  const references = {};
  for (const id of bellies) {
    const p = profiles[id].map(g => world(g, standing));
    const s = arc(p);
    references[id] = {fractions:s.map(x => x/s.at(-1)), volume:frusta(p, profiles[id])};
  }
  function between(m) {
    const heel = world(lower, m);
    const direction = new T.Vector3();
    for (const id of bellies) direction.add(world(profiles[id].at(-2), m));
    direction.divideScalar(bellies.length).sub(heel);
    check(direction.lengthSq()>0, 'Не задано направление графического узла.');
    const join = heel.clone().addScaledVector(direction.normalize(), length);
    const result = {heel:heel.toArray(), join:join.toArray(), bellies:{}};
    for (const id of bellies) {
      const {fractions, volume} = references[id];
      const guides = profiles[id];
      const line = guides.slice(0,-1).map(g => world(g,m)).concat(join);
      const s = arc(line);
      let i = 0;
      const points = fractions.map(u => {
        const x = u*s.at(-1);
        if (u === 1) return join;
        while (i+2<s.length && s[i+1]<=x) i++;
        const w = s[i+1]>s[i] ? (x-s[i])/(s[i+1]-s[i]) : 0;
        return new T.Vector3().lerpVectors(line[i],line[i+1],w);
      });
      const scale = Math.sqrt(volume/frusta(points, guides));
      check(Number.isFinite(scale) && scale>0, 'Неприменимое сечение режима C.');
      result.bellies[id] = {points: points.map(p=>p.toArray()), scale,
        radii: guides.map(g=>g.radii.map(r=>r*scale))};
    }
    return result;
  }

  // The A/B loft samples radii once, inside its constructor. Rebuild its CPU
  // samples for each changed profile, including on scrub. Keep the existing
  // GPU buffers, materials, indices, fibre attributes and scene membership.
  const identity = new T.Matrix4();
  function refreshMesh(dst, id, row, m) {
    const data = row.bellies[id];
    const points = data ? data.points : [row.join,row.heel];
    const sections = profiles[id].map((g,i) => ({
      ...g, body:'displayWorld', local:points[i], radii:data ? data.radii[i] : g.radii
    }));
    const fresh = makeSkin(T, {...layer,profiles:{[id]:sections}}, id);
    fresh.update({...m, displayWorld:identity});
    for (const key of ['position','normal']) {
      const target = dst.geometry.attributes[key];
      const incoming = fresh.geometry.attributes[key];
      // Three creates the normal attribute only on the first update.
      if (!target) dst.geometry.setAttribute(key,incoming.clone());
      else {
        target.array.set(incoming.array);
        target.needsUpdate = true;
      }
    }
    dst.geometry.boundingSphere = fresh.geometry.boundingSphere;
    dst.controls.forEach((p,i)=>p.copy(fresh.controls[i]));
    dst.centers.forEach((p,i)=>p.copy(fresh.centers[i]));
    fresh.geometry.dispose();
  }

  const format = (x,n) => x.toFixed(n).replace('.',',');
  let mode = 'C', activeRow = null, source = null;
  function choose(next) {
    mode = next;
    for (const [button, id] of [['before','A'],['after','B'],['deform','C']])
      el(button).setAttribute('aria-pressed', String(mode===id));
    el('reading').dataset.mode = mode;
    el('read-title').textContent = {A:'A · Исходный узел', B:'B · Общий торец', C:'C · Деформация'}[mode];
    el('read-method').textContent = mode==='C' ? 'Длина задана по стойке' : 'Длина следует за костями';
  }
  function update(ids, skin, m, index, alpha) {
    activeRow = mode !== 'C' ? null : alpha === 0 ? rows[index] : between(m);
    source = !activeRow ? null : alpha === 0 ? 'python-key' : 'interpolated-pose';
    for (const id of ids) {
      if (activeRow && affected.has(id)) refreshMesh(skin[id], id, activeRow, m);
      else skin[id].update(m);
    }
    const [join,heel] = skin.achilles.controls;
    el('ach-length').value = format(join.distanceTo(heel)*1000, 2);
    const other = activeRow ? world(upper,m).distanceTo(world(lower,m)) : length;
    el('ach-other').textContent = (activeRow ? 'B' : 'C')+' · '+format(other*1000,2)+' мм';
    for (const id of bellies) {
      const factor = activeRow ? activeRow.bellies[id].scale : 1;
      el('factor-'+id).value = format(factor, 4)+'×';
    }
  }
  choose(mode);
  return {choose, update,
    mode:()=>mode,
    // Keep the comparison camera on the same A/B guide in all three modes.
    cameraAnchor:m=>world(upper,m),
    state:()=>({mode, source, unit:'m', force:null, activation:null, materialSlip:null,
      profile:activeRow && structuredClone({join:activeRow.join, heel:activeRow.heel,
        bellies:activeRow.bellies})})};
}
