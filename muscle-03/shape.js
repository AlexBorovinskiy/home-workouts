'use strict';
// One watertight mesh per visual layer. Coordinates are in world metres.
// There is no solver, moment arm or muscle/activation state in this module.
function makeSkin(T, layer, id) {
  const sections = layer.profiles[id];
  const tendon = id === 'achilles';
  const subdivision = tendon ? 32 : 9;
  const count = (sections.length - 1) * subdivision;
  const sides = 32;
  const tip = (count - 1) * sides + 1;
  const indices = [], positions = new Float32Array((tip + 1) * 3);
  const fibre = new Float32Array((tip + 1) * 4);
  const geometry = new T.BufferGeometry();
  const at = (i, j) => 1 + (i - 1) * sides + (j % sides);
  const vector = () => new T.Vector3();
  const controls = sections.map(vector);
  const centers = Array.from({length: count + 1}, vector);
  const tangents = centers.map(vector), width = centers.map(vector);
  const radius = [], axis = vector(), direction = vector(), helper = vector(), vertex = vector();
  const mid = Math.floor(count * .45);
  const isHead = id === 'gastroc_med' || id === 'gastroc_lat';
  const converges = layer.shared.achilles.members.includes(id);
  const turn = new T.Quaternion();
  const clamp = k => Math.max(0, Math.min(k, sections.length - 1));

  // Cubic Hermite in section order. Monotone scalar slopes keep radii positive.
  function cubic(a, b, c, d, u, scalar) {
    const slope = (x, y) => scalar ? (x*y <= 0 ? 0 : 2*x*y/(x+y)) : (x+y)/2;
    return b + (c-b)*u*u*(3-2*u) + u*(1-u)*((1-u)*slope(b-a, c-b)-u*slope(c-b, d-c));
  }
  function sample(i, get, scalar=true) {
    const s = i/subdivision, k = Math.floor(s);
    return cubic(get(clamp(k-1)), get(k), get(clamp(k+1)), get(clamp(k+2)), s-k, scalar);
  }
  for (let i=1; i<count; i++) {
    const u = i/count;
    const tint = tendon ? 1 : sample(i, k=>sections[k].tint);
    // Broad superficial fan at join, narrow shaft, wider heel end.
    const r = tendon ? [.68+.33*u**5, .91+.91*(1-u)**4+.69*u**5].map(x=>x*layer.scale)
                     : [0,1].map(j=>sample(i, k=>sections[k].radii[j]));
    // Round the visual ends instead of producing spikes or a hollow tube.
    if (!tendon && (i<subdivision || i>count-subdivision)) {
      const edge = Math.min(i,count-i)/subdivision;
      const merge = i>count-subdivision && converges;
      const next = i<subdivision ? sections[1] : sections.at(-2);
      for (let j=0; j<2; j++) {
        r[j] = next.radii[j] * (merge ? edge : Math.sqrt(1-(1-edge)**2));
      }
    }
    radius[i] = r;
    for (let j=0; j<sides; j++) {
      const a = at(i,j), b = at(i,j+1), angle = Math.PI*2*j/sides;
      fibre.set([Math.cos(angle), Math.sin(angle), u, tint], 4*a);
      if (i===1) indices.push(0,b,a);
      if (i===count-1) indices.push(a,b,tip);
      else {
        const c = at(i+1,j), d = at(i+1,j+1);
        indices.push(a,b,c,c,b,d);
      }
    }
  }
  fibre.set([1,0,0,sections[0].tint],0);
  fibre.set([1,0,1,sections.at(-1).tint],4*tip);
  const pos = new T.BufferAttribute(positions,3).setUsage(T.DynamicDrawUsage);
  geometry.setAttribute('position',pos);
  geometry.setAttribute('fibre',new T.BufferAttribute(fibre,4));
  geometry.setIndex(indices);

  function update(matrices) {
    sections.forEach((section,k) => controls[k].fromArray(section.local).applyMatrix4(matrices[section.body]));
    // Round the proximal head outside the femoral silhouette as the shank extends.
    // This is a display curve. It does not solve surface contact or wrapping.
    direction.fromArray(layer.upLocal).transformDirection(matrices.tibia);
    const rise = helper.subVectors(controls[0],controls[1]).dot(direction);
    direction.fromArray(layer.posteriorLocal).transformDirection(matrices.tibia);
    const bow = isHead ? Math.max(0, rise-2*layer.scale)*.32 : 0;
    for (let i=0; i<=count; i++) {
      if (tendon) centers[i].lerpVectors(controls[0],controls[1],i/count);
      else if (converges && i>count-subdivision) {
        centers[i].lerpVectors(controls.at(-2),controls.at(-1),1-(count-i)/subdivision);
      } else for (let j=0; j<3; j++) {
        centers[i].setComponent(j, sample(i,k=>controls[k].getComponent(j),false));
      }
      if (bow && i<subdivision) {
        const u = i/subdivision;
        centers[i].addScaledVector(direction,bow*6.75*u*(1-u)**2);
      }
    }
    for (let i=0; i<=count; i++) {
      tangents[i].subVectors(centers[Math.min(count,i+1)],centers[Math.max(0,i-1)]).normalize();
    }
    // Parallel transport from the shank avoids a frame flip near a curved distal guide.
    axis.fromArray(layer.lateralLocal).transformDirection(matrices.tibia);
    width[mid].copy(axis).addScaledVector(tangents[mid],-tangents[mid].dot(axis)).normalize();
    for (const step of [-1,1]) {
      for (let i=mid+step; i>0 && i<count; i+=step) {
        turn.setFromUnitVectors(tangents[i-step],tangents[i]);
        width[i].copy(width[i-step]).applyQuaternion(turn);
      }
    }
    centers[0].toArray(positions,0);
    centers[count].toArray(positions,3*tip);
    for (let i=1; i<count; i++) {
      direction.crossVectors(tangents[i],width[i]).multiplyScalar(radius[i][0]);
      helper.copy(width[i]).multiplyScalar(radius[i][1]);
      for (let j=0; j<sides; j++) {
        const a=at(i,j);
        vertex.copy(centers[i]).addScaledVector(helper, fibre[4*a])
              .addScaledVector(direction, fibre[4*a+1]).toArray(positions,3*a);
      }
    }
    pos.needsUpdate=true;
    geometry.computeVertexNormals();
    geometry.computeBoundingSphere();
  }
  return {geometry, update, controls, centers, count};
}
