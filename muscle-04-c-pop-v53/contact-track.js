'use strict';
// Geometry and clock remain owned by B+POP and the exact C display.
// Free slots alone are represented. Each frame starts again from C, also on a repeated seek.
async function bindContactTrack(T, data, digest, check, skin, allIds) {
  const node = document.getElementById('tibia-offsets');
  const sha = bytes => digest(bytes);
  check(await sha(new TextEncoder().encode(node.textContent)) === node.dataset.sha256,
        'Данные поправки повреждены.');
  const table = JSON.parse(node.textContent);
  const last = data.frames.length - 1;
  const ids = ['gastroc_med', 'gastroc_lat'];
  check(table.schema === 'muscle-04/c-pop-v53-1' && table.method === 'ad015a4d24da3e31b63e8769153e287afc8d1e33' &&
        table.basis === 'tibia' && table.units === 'm' && table.dtype === 'float64-le' &&
        new Uint8Array(new Uint16Array([1]).buffer)[0] === 1 &&
        table.times.length === last+1 && table.ref.length === last+1 &&
        table.ref.every(r=>Number.isInteger(r) && r>=0 && r<table.count) &&
        table.ref[0] === table.ref[last] && new Set(table.ref).size === table.count &&
        table.hold.join('/') === '154/2/2.5' && data.frames[154].holdUntil === 2.5 &&
        table.times.every((v,i)=>v===data.frames[i].t), 'Нарушена привязка поправки к движению.');
  const layers = [];
  for (const id of ids) {
    const t = table.tracks[id];
    const part = skin[id];
    const geo = part.geometry;
    const capStart = 1 + (part.capIndex-1) * 32;
    check(t.n === geo.attributes.position.count && t.n === 2562 && capStart===2529 &&
          t.ids.every((j,i)=>Number.isInteger(j) && j>0 && j<capStart &&
            (i===0 || t.ids[i-1]<j)), 'Неверные номера точек коррекции.');
    const binary = atob(t.vectors);
    const bytes = new Uint8Array(binary.length);
    for (let j=0; j<bytes.length; ++j) bytes[j] = binary.charCodeAt(j);
    check(bytes.byteLength === 24*t.ids.length*table.count &&
          await sha(bytes) === t.sha256, 'Неверный размер или хеш таблицы поправок.');
    const values = new Float64Array(bytes.buffer);
    check(values.every(Number.isFinite), 'Неконечная поправка.');
    layers.push({geo, values, slots:new Uint16Array(t.ids), stride:3*t.ids.length,
      capNormal:new Float32Array((t.n-capStart)*3)});
  }
  const original = await tricepsDisplay(T, data, digest, check);
  const buttons = {'B+POP':'deform','C':'before','v5.3':'after'};
  let track;
  function choose(next) {
    check(Object.hasOwn(buttons,next), 'Режим недоступен.');
    track = next;
    // The original C readout has its own A/B/C button bindings. Our three labels
    // are B+POP, exact C and C with the correction. Restore their pressed states synchronously.
    original.choose(next === 'B+POP' ? 'B' : 'C');
    for (const [mode, id] of Object.entries(buttons))
      document.getElementById(id).setAttribute('aria-pressed', String(next===mode));
    document.getElementById('read-title').textContent = {
      'B+POP':'B+POP · исходный общий торец',
      'C':'C · исходная деформация',
      'v5.3':'v5.3 · деформация с коррекцией'
    }[track];
  }
  function update(matrices, index, alpha) {
    original.update(allIds, skin, matrices, index, alpha);
    if (track !== 'v5.3') return;
    const r = matrices.tibia.elements;
    const a = table.ref[index];
    const b = alpha===0 ? a : table.ref[Math.min(index+1,last)];
    for (const {geo, slots, stride, values, capNormal} of layers) {
      const pos = geo.attributes.position;
      const v = pos.array;
      let moved = false;
      for (let n=0, i=a*stride, j=b*stride; n<slots.length; ++n, i+=3, j+=3) {
        const dx = values[i]   + alpha*(values[j]   - values[i]);
        const dy = values[i+1] + alpha*(values[j+1] - values[i+1]);
        const dz = values[i+2] + alpha*(values[j+2] - values[i+2]);
        if (dx===0 && dy===0 && dz===0) continue;
        const t = 3*slots[n];
        // Column-major rotation only. The world-space base vertex is the current C pose.
        v[t]   += r[0]*dx + r[4]*dy + r[8]*dz;
        v[t+1] += r[1]*dx + r[5]*dy + r[9]*dz;
        v[t+2] += r[2]*dx + r[6]*dy + r[10]*dz;
        moved = true;
      }
      if (moved) {
        pos.needsUpdate = true;
        // Preserve the analytical rim normals and the full partition of the C end cap.
        const normals = geo.attributes.normal;
        capNormal.set(normals.array.subarray(-capNormal.length));
        geo.computeVertexNormals();
        normals.array.set(capNormal, normals.array.length-capNormal.length);
        normals.needsUpdate = true;
        geo.computeBoundingSphere();
      }
    }
  }
  choose('v5.3');
  return {choose, update, mode:()=>track, cameraAnchor:original.cameraAnchor};
}
