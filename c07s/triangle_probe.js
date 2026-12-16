// In-memory observations only. Identical code in both arms.
(() => {
  const t = window.trial = {visibilityChanges: 0};
  document.addEventListener('visibilitychange', () => ++t.visibilityChanges);
  // Capture the existing viewer instances once. Restore the original descriptors.
  function once(proto, method, save) {
    const desc = Object.getOwnPropertyDescriptor(proto, method), orig = proto[method];
    proto[method] = function(...args) {
      if (desc) Object.defineProperty(proto, method, desc);
      else delete proto[method];
      save(this, ...args);
      return orig.apply(this, args);
    };
  }
  document.addEventListener('load', e => {
    if (e.target.getAttribute?.('src') !== 'three-offline.js') return;
    once(THREE.Scene.prototype, 'onBeforeRender', (scene, renderer, _, camera) =>
      Object.assign(t, {scene, renderer, camera}));
    once(THREE.OrbitControls.prototype, 'update', orbit => t.orbit = orbit);
  }, true);

  const meshes = () => t.scene.children.filter(o => o.isMesh);
  const digest = async bytes => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)));
  const fingerprint = obj => digest(new TextEncoder().encode(JSON.stringify(obj)));
  t.state = async () => {
    const {renderer:r, camera:c, orbit:o} = t, gl = r.getContext(), canvas = r.domElement;
    const box = canvas.getBoundingClientRect(), style = getComputedStyle(canvas);
    const s = getCtReplayState(), pose = s.matrices.flat();
    const key = CT_REPLAY.frames[s.index].matrices.flat();
    if (key.length !== pose.length || o.object !== c) throw Error('Unexpected scene');
    const buffers = [], materials = [], objects = meshes();
    // These digests are compared privately, outside the timed window.
    for (const m of objects) {
      const g = m.geometry;
      for (const a of [g.attributes.position, g.attributes.normal, g.index]) {
        if (a) buffers.push([a.version, a.count, a.array.constructor.name, await digest(a.array)]);
      }
      const {uuid, ...settings} = m.material.toJSON();
      materials.push([m.material.version, settings]);
    }
    return {
      pose, keyError:Math.max(...pose.map((v,i)=>Math.abs(v-key[i]))),
      endpoint:[s.index,s.playbackTime,s.depthMm,s.playing],
      camera:[...c.position.toArray(), ...c.quaternion.toArray(), ...c.up.toArray(),
        ...c.scale.toArray(), c.zoom,c.fov,c.aspect,c.near,c.far,
        ...[c.matrix,c.matrixWorld,c.matrixWorldInverse,c.projectionMatrix,
            c.projectionMatrixInverse].flatMap(m=>m.toArray())],
      orbit:[...o.target.toArray(),o.getAzimuthalAngle(),o.getPolarAngle(),o.getDistance(),
             o.state,+o.enabled,+o.enablePan],
      bufferDigest:await fingerprint(buffers), materialDigest:await fingerprint(materials),
      counts:[buffers.length, objects.length, new Set(objects.map(m=>m.material)).size],
      scene:t.scene.children.map(x=>[x.type, x.visible, x.material?.visible ?? null]),
      visibilityChanges:t.visibilityChanges, lost:gl.isContextLost(), samples:gl.getParameter(gl.SAMPLES),
      viewport:Array.from(gl.getParameter(gl.VIEWPORT)), ratio:r.getPixelRatio(),
      css:[box.x,box.y,box.width,box.height,style.display,style.visibility,style.opacity]
    };
  };

  t.prepare = reduced => {
    const r = t.renderer, gl = r.getContext(), geometries = meshes().map(m=>m.geometry);
    if (new Set(geometries).size !== geometries.length) throw Error('Shared draw range');
    const ranges = geometries.map(g => {
      const n = (g.index || g.attributes.position).count;
      const {start, count} = g.drawRange;
      if (start || count !== Infinity || n%3 || g.groups.length) throw Error('Unexpected primitive range');
      const next = reduced && n/3 >= 10000 ? 3*Math.floor(n/12) : count;
      return {g,start,count,next};
    });
    const changed = ranges.filter(x=>x.count!==x.next);
    for (const x of changed) x.g.setDrawRange(x.start,x.next);

    const calls = [], draws = [], undo = [];
    let start, frame, armed = false;
    function wrap(obj, name, monitor) {
      const desc = Object.getOwnPropertyDescriptor(obj,name), orig = obj[name];
      obj[name] = monitor(orig);
      undo.push(() => desc ? Object.defineProperty(obj,name,desc) : delete obj[name]);
    }
    wrap(r, 'render', orig => function(...args) {
      if (!armed) return orig.apply(this,args);
      const row = [performance.now()-start, null];
      calls.push(row);
      const value = orig.apply(this,args);
      row[1] = performance.now()-start;
      return value;
    });
    for (const name of ['drawArrays','drawElements']) {
      wrap(gl, name, orig => function(...args) {
        if (armed) draws.push([name,...args]);
        return orig.apply(this,args);
      });
    }
    t.begin = time => { start=time; frame=r.info.render.frame; armed=true; };
    t.finish = () => {
      armed=false;
      const intact = ranges.every(x=>x.g.drawRange.start===x.start && x.g.drawRange.count===x.next);
      for (const x of changed) x.g.setDrawRange(x.start,x.count);
      for (const restore of undo) restore();
      const restored = ranges.every(x=>x.g.drawRange.start===x.start && x.g.drawRange.count===x.count);
      const info=r.info.render;
      return {calls, draws, intact, restored, changed:changed.length,
              frames:info.frame-frame, three:[info.calls,info.triangles,info.lines,info.points]};
    };
  };
})();
