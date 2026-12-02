const stepDeg = 1;

function validateRange(range, name) {
  if (!Array.isArray(range) || range.length !== 2 ||
      !range.every(Number.isFinite) || range[0] > range[1]) {
    throw new Error('Invalid CT coupling range: ' + name);
  }
  return range;
}

function inclusiveSamples([lo, hi]) {
  const values = [lo];
  for (let offset = stepDeg; lo + offset < hi; offset += stepDeg) {
    values.push(lo + offset);
  }
  if (hi !== lo) values.push(hi);
  return values;
}

// Classify only the sampled CT poses. Neighboring clear samples do not imply
// a clear interval, and these profile angles are not measured clinical ROM.
export function scanCtAnkleCoupling({ranges, check}) {
  if (typeof check !== 'function') throw new Error('Missing CT coupling collision query');
  const sides = {};
  for (const side of ['r', 'l']) {
    const {ankle, subtalar, nominalSubtalarMin} = ranges?.[side] ?? {};
    const [ankleLo, ankleHi] = validateRange(ankle, side + ' ankle');
    const [subtalarLo, subtalarHi] = validateRange(subtalar, side + ' subtalar');
    if (!Number.isFinite(nominalSubtalarMin) ||
        nominalSubtalarMin < subtalarLo || nominalSubtalarMin > subtalarHi) {
      throw new Error('Nominal CT subtalar minimum is outside the profile for ' + side);
    }
    const ankleRangeDeg = validateRange([Math.max(8, ankleLo), ankleHi], side + ' ankle samples');
    const subtalarRangeDeg = [subtalarLo, nominalSubtalarMin];
    const rows = [];
    let clearCount = 0;
    for (const ankleDeg of inclusiveSamples(ankleRangeDeg)) {
      for (const subtalarDeg of inclusiveSamples(subtalarRangeDeg)) {
        const hits = check(side, ankleDeg, subtalarDeg);
        if (!Array.isArray(hits) || !hits.every(hit => typeof hit === 'string')) {
          throw new Error('Invalid CT coupling hit list for ' + side);
        }
        rows.push({ankleDeg, subtalarDeg, hits: [...hits]});
        if (!hits.length) clearCount++;
      }
    }
    sides[side] = {
      ankleRangeDeg, subtalarRangeDeg, sampleCount: rows.length, clearCount,
      collisionCount: rows.length - clearCount, rows,
    };
  }
  return {stepDeg, sides};
}
