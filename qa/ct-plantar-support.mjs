const rad = Math.PI / 180;

// Measure a common support plane of the three named plantar bone regions.
// It describes the CT surfaces at this pose; a shoe or sole tissue is absent.
export function fitPlantarTangentPlane({regions, landmarks}) {
  const [heel, medial, lateral] = landmarks;
  const anterior = medial.clone().lerp(lateral, .5).sub(heel).normalize();
  const original = anterior.clone().cross(medial.clone().sub(lateral)).normalize();
  if (original.y < 0) original.negate();
  const transverse = anterior.clone().cross(original).normalize();
  function measure(normal) {
    const points = regions.map(region => {
      let closest = region[0], height = closest.dot(normal);
      for (const point of region) {
        const next = point.dot(normal);
        if (next < height) {closest = point; height = next;}
      }
      return closest;
    });
    const heights = points.map(point => point.dot(normal));
    return {normal, points, spreadMm: (Math.max(...heights) - Math.min(...heights))*1000,
      deviationDeg: Math.atan2(normal.clone().cross(original).length(), normal.dot(original))/rad};
  }
  function at(pitch, roll) {
    const normal = original.clone().addScaledVector(anterior, Math.tan(pitch*rad))
      .addScaledVector(transverse, Math.tan(roll*rad)).normalize();
    return {...measure(normal),pitch,roll};
  }
  let best = at(0,0);
  const preferred = (a,b) => a.spreadMm < b.spreadMm - 1e-10 ||
    (Math.abs(a.spreadMm - b.spreadMm) < 1e-10 && a.deviationDeg < b.deviationDeg);
  // Compare nearby directions first. Refine the smallest support-height
  // difference without treating a different point on the surface as tissue.
  for (let pitch=-22; pitch<=22; pitch+=2) for (let roll=-22; roll<=22; roll+=2) {
    const sample = at(pitch,roll);
    if (sample.deviationDeg <= 22 && preferred(sample,best)) best = sample;
  }
  for (const step of [1,.25,.0625,.015625]) {
    const {pitch,roll} = best;
    for (let x=-2; x<=2; x++) for (let y=-2; y<=2; y++) {
      const sample = at(pitch+x*step,roll+y*step);
      if (sample.deviationDeg <= 22 && preferred(sample,best)) best = sample;
    }
  }
  // The actual supporting vertices define the exact plane for this triplet.
  // Re-evaluate the whole regions after snapping, since their minima may move.
  const [h,m,l] = best.points;
  const exactNormal = m.clone().sub(h).cross(l.clone().sub(h)).normalize();
  if (exactNormal.dot(original) < 0) exactNormal.negate();
  if (exactNormal.lengthSq() > .99) {
    const exact = measure(exactNormal);
    if (exact.deviationDeg <= 22 && preferred(exact,best)) return exact;
  }
  return best;
}
