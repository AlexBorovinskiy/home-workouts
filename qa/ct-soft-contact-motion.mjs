const sides = ['r', 'l'];
const toleranceM = 1e-9;
const supportLimitMm = 5;
const activeSupportToleranceM = .00025;
const profiles = [
  {id: 'constant', heel: 0, mt1: 0, mt5: 0},
  {id: 'anterior-transfer', heel: -.08, mt1: .1, mt5: .06},
  {id: 'posterior-transfer', heel: .08, mt1: -.1, mt5: -.06},
];

export function softCompressionAtProgress(regions, initial, profile, fraction) {
  const t = Math.max(0, Math.min(1, fraction));
  const ease = t * t * (3 - 2 * t);
  return Object.fromEntries(regions.map(({id, zone, maxCompression}) => {
    const start = initial[id];
    if (!Number.isFinite(start) || start < 0 || start > maxCompression) {
      throw new Error(`Missing or invalid standing compression for ${id}`);
    }
    const goal = Math.max(0, Math.min(maxCompression, start + profile[zone]));
    if (!Number.isFinite(goal)) throw new Error(`Unknown plantar region ${zone}`);
    return [id, start + ease * (goal - start)];
  }));
}

function meanXZ(vertices) {
  return [0, 2].map(axis => vertices.reduce((sum, p) => sum + p[axis], 0) / vertices.length);
}

function supportPoint({soft, softStats}) {
  const [x, z] = meanXZ(soft);
  return [x, soft[0][1] - softStats.gaps[0] + softStats.min, z];
}

function fixedMarginMm(polygon, [x, , z]) {
  return Math.min(...polygon.map(([ax, az], i) => {
    const [bx, bz] = polygon[(i + 1) % polygon.length];
    return 1000 * ((bx - ax) * (z - az) - (bz - az) * (x - ax)) / Math.hypot(bx - ax, bz - az);
  }));
}

function hullXZ(points) {
  const sorted = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const turn = ([ax, az], [bx, bz], [cx, cz]) => (bx - ax) * (cz - az) - (bz - az) * (cx - ax);
  function half(vertices) {
    const chain = [];
    for (const vertex of vertices) {
      while (chain.length >= 2 && turn(chain.at(-2), chain.at(-1), vertex) <= 0) chain.pop();
      chain.push(vertex);
    }
    return chain.slice(0, -1);
  }
  return [...half(sorted), ...half(sorted.reverse())];
}

function regionMotion(rows, standingRows) {
  return rows.map(({id, soft, softStats, boneStats, compression}, i) => {
    const fixed = standingRows[i];
    if (fixed.id !== id || fixed.soft.length !== soft.length) {
      throw new Error(`Plantar samples changed during motion for ${id}`);
    }
    const driftMm = Math.max(...soft.map(([x, , z], j) =>
      1000 * Math.hypot(x - fixed.soft[j][0], z - fixed.soft[j][2])));
    return {id, compression, driftMm, gapMm: softStats.min * 1000,
      penetrationMm: softStats.penetrationDepth * 1000, boneGapMm: boneStats.min * 1000};
  });
}

/** Probe a shallow, continuous round trip from an already qualified standing contact fit.
 * Compression schedules are whole-cycle sensitivities. The existing rig solver fits
 * loaded patch positions and retains the original joint/mesh and balance checks.
 */
export async function runSoftContactMotion({selected, regions, getContact, contexts, point, solveMotion,
  poseVector, inspect, kneeCaps, boneFloor, capture, targetKneeDeg = 15}) {
  if (!selected) return {status: 'no-qualified-standing-fit', frames: [], attempts: []};
  if (!Number.isFinite(targetKneeDeg) || targetKneeDeg <= 0 || targetKneeDeg > 45) {
    throw new Error('Invalid shallow knee excursion');
  }
  const {pose, floorY, compression: standingCompression} = selected;
  const initial = [...pose.q, pose.lean];
  const standingRows = getContact(pose.r, standingCompression, floorY);
  const contactIndices = Object.fromEntries(sides.map(side => {
    const indices = ['heel', 'mt1', 'mt5'].map(zone => regions.findIndex(r => r.side === side && r.zone === zone));
    if (indices.includes(-1)) throw new Error(`Incomplete plantar registration for ${side}`);
    return [side, indices];
  }));
  let compression = standingCompression;
  let cacheRig, cacheCompression, cacheRows;
  const rowsFor = rig => {
    if (cacheRig !== rig || cacheCompression !== compression) {
      cacheRig = rig;
      cacheCompression = compression;
      cacheRows = getContact(rig, compression, floorY);
    }
    return cacheRows;
  };
  const original = Object.fromEntries(sides.map(side => [side, {
    contact: contexts[side].contact, targets: contexts[side].targets, subRange: contexts[side].subRange,
  }]));

  const activeSamples = row => row.soft.flatMap(([x, , z], i) => {
    const gap = row.softStats.gaps[i];
    return gap >= -toleranceM && gap <= activeSupportToleranceM ? [[x, z]] : [];
  });
  const supportHull = rows => hullXZ(rows.flatMap(activeSamples));
  const proximityResidual = rig => {
    const gapsMm = rowsFor(rig).map(({softStats}) => softStats.min * 1000);
    // Keep the intended support points just above the plane so the solver
    // can approach contact without a numerical sign error on the floor.
    const nearPlaneMm = .06;
    return [...sides.flatMap(side => {
      const [heel, mt1, mt5] = contactIndices[side].map(i => gapsMm[i]);
      return [heel, Math.min(mt1, mt5)].map(gap => 24 * (gap - nearPlaneMm));
    }), ...gapsMm.map(gap => 40 * Math.min(0, gap))];
  };
  const boneClearance = (p, checks) => boneFloor ? boneFloor(p.r) : Math.min(...sides.map(side =>
    checks.legs[side].sampledBoneMinRelativeToLandmarkPlaneMm));

  function evaluate(p, previous, direction, fixedPolygon, checks = inspect(p.r, p.legs),
                    boneFloorMm = boneClearance(p, checks)) {
    const rows = rowsFor(p.r);
    const regionChecks = regionMotion(rows, standingRows);
    const balance = checks.balance;
    const activeSupportIds = rows.filter(row => activeSamples(row).length).map(row => row.id);
    const activeSupportPolygonXZ = supportHull(rows);
    const proxyMargin = polygon => polygon.length >= 3 ?
      Math.min(...balance.proxies.map(({point: p}) => fixedMarginMm(polygon, p))) : null;
    const fixedWorstMarginMm = proxyMargin(fixedPolygon);
    const activeWorstMarginMm = proxyMargin(activeSupportPolygonXZ);
    const patellaHits = kneeCaps(p.r);
    const maxContactErrorMm = Math.max(...sides.map(side => checks.legs[side].maxLandmarkErrorMm));
    const depthMm = (pose.root[1] - p.root[1]) * 1000;
    const gates = {
      softFloor: regionChecks.every(row => row.penetrationMm <= toleranceM * 1000),
      boneFloor: boneFloorMm >= -toleranceM * 1000,
      support: maxContactErrorMm <= supportLimitMm && regionChecks.every(row =>
        row.gapMm <= supportLimitMm && row.driftMm <= supportLimitMm),
      activeSupport: activeSupportPolygonXZ.length >= 3 && sides.every(side => {
        const [heel, mt1, mt5] = contactIndices[side].map(i => rows[i].id);
        return activeSupportIds.includes(heel) && (activeSupportIds.includes(mt1) || activeSupportIds.includes(mt5));
      }),
      joints: patellaHits.length === 0 && checks.crossHits.length === 0 && sides.every(side =>
        checks.legs[side].hipAllowed && checks.legs[side].hits.length === 0),
      balance: balance.worstMarginMm >= 0 && fixedWorstMarginMm !== null && fixedWorstMarginMm >= 0 &&
        activeWorstMarginMm !== null && activeWorstMarginMm >= 0,
      progression: !previous || direction * (depthMm - previous.depthMm) >= -1,
    };
    return {accepted: Object.values(gates).every(Boolean), gates, depthMm, checks, patellaHits,
      fixedWorstMarginMm, regionChecks, boneFloorMm, maxContactErrorMm,
      activeSupportIds, activeSupportPolygonXZ, activeWorstMarginMm};
  }

  function candidate({v, bounds}, knee, previous, direction, fixedPolygon) {
    let fitted = v;
    let p = poseVector(fitted.slice(0, 13), knee, fitted[13]);
    // A millimetre-scale shared root lift can remove solver roundoff or a
    // signed floor error. It still has to fit the step and support bounds.
    const softMin = Math.min(...rowsFor(p.r).map(({softStats}) => softStats.min));
    let checks = inspect(p.r, p.legs);
    let lowestBoneMm = boneClearance(p, checks);
    const liftMm = Math.max(-1000 * softMin, -lowestBoneMm, 0);
    if (liftMm > 0 && fitted[1] + liftMm + .00001 <= bounds[1][1]) {
      fitted = fitted.slice();
      fitted[1] += liftMm + .00001;
      p = poseVector(fitted.slice(0, 13), knee, fitted[13]);
      checks = inspect(p.r, p.legs);
      lowestBoneMm = boneClearance(p, checks);
    }
    return {rig: p.r, variables: fitted, ...evaluate(p, previous, direction, fixedPolygon, checks, lowestBoneMm)};
  }

  try {
    for (const side of sides) {
      contexts[side].contact = rig => contactIndices[side].map(i => point(supportPoint(rowsFor(rig)[i])));
      contexts[side].targets = contactIndices[side].map(i => point(supportPoint(standingRows[i])).setY(floorY));
      if (selected.subtalarRanges?.[side]) contexts[side].subRange = selected.subtalarRanges[side];
    }
    const fixedPolygon = supportHull(standingRows);
    const base = evaluate(pose, null, 0, fixedPolygon);
    if (!base.accepted) return {status: 'standing-motion-gates-failed', standing: base, frames: [], attempts: []};
    const trials = [];
    for (const profile of profiles) {
      const attempts = [];
      const states = [{rig: pose.r, ...base, variables: initial, phase: 'standing', kneeExcursionDeg: 0}];
      let progress = 0;
      let peakKneeDeg = 0;
      let returnedToStanding = false;
      let descentEnd = 1;
      const kneeAt = excursion => Object.fromEntries(sides.map(side => [side, pose.knee[side] + excursion]));
      for (const phase of ['descent', 'ascent']) {
        const direction = phase === 'descent' ? 1 : -1;
        const goal = direction === 1 ? targetKneeDeg : 0;
        while (direction * (goal - progress) > 1e-8) {
          const previous = states.at(-1);
          const fullStep = Math.min(2.5, Math.abs(goal - progress));
          let next;
          for (const step of [...new Set([fullStep, Math.min(fullStep, 1.25)])]) {
            const target = progress + direction * step;
            compression = softCompressionAtProgress(regions, standingCompression, profile, target / targetKneeDeg);
            const knee = kneeAt(target);
            const seed = previous.variables.slice();
            seed[0] -= direction * 2 * step;
            seed[1] -= direction * step;
            seed[13] += direction * .45 * step;
            const alternatives = [];
            for (const start of [seed, previous.variables]) {
              const fit = solveMotion(knee, start, previous.variables, previous.checks.balance,
                initial, target, step, direction, 32, null, proximityResidual);
              if (!fit) continue;
              if (phase === 'ascent' && target <= 1e-8 &&
                fit.bounds.every(([min, max], i) => min - 1e-8 <= initial[i] && initial[i] <= max + 1e-8) &&
                evaluate(pose, previous, direction, fixedPolygon).accepted) {
                next = {...states[0], phase, kneeExcursionDeg: 0};
                returnedToStanding = true;
                break;
              }
              const fitted = candidate(fit, knee, previous, direction, fixedPolygon);
              const {accepted, gates, depthMm, regionChecks, maxContactErrorMm, fixedWorstMarginMm,
                activeSupportIds, activeWorstMarginMm} = fitted;
              alternatives.push({accepted, gates, depthMm, regionChecks, maxContactErrorMm, fixedWorstMarginMm,
                activeSupportIds, activeWorstMarginMm});
              if (fitted.accepted) {
                next = {...fitted, phase, kneeExcursionDeg: target};
                break;
              }
            }
            attempts.push({phase, targetKneeDeg: target, alternatives, returnedToStanding});
            if (next) break;
          }
          if (!next) break;
          states.push(next);
          progress = next.kneeExcursionDeg;
          if (phase === 'descent') peakKneeDeg = progress;
          await new Promise(resolve => setTimeout(resolve, 0));
        }
        if (phase === 'descent') descentEnd = states.length;
      }
      let returnMethod = returnedToStanding ? 'independent-ascent' : null;
      if (!returnedToStanding && descentEnd > 1) {
        const retraced = states.slice(0, descentEnd);
        // Check the forward poses afresh in ascent order, including the
        // standing endpoint. Identical increments preserve the descent step bounds.
        for (const {variables, kneeExcursionDeg} of retraced.slice(0,-1).reverse()) {
          compression = softCompressionAtProgress(regions, standingCompression, profile, kneeExcursionDeg / targetKneeDeg);
          const p = kneeExcursionDeg === 0 ? pose : poseVector(variables.slice(0,13), kneeAt(kneeExcursionDeg), variables[13]);
          const checked = evaluate(p, retraced.at(-1), -1, fixedPolygon);
          attempts.push({phase:'retrace', targetKneeDeg:kneeExcursionDeg, gates:checked.gates, accepted:checked.accepted});
          if (!checked.accepted) break;
          retraced.push({rig:p.r, ...checked, variables, phase:'ascent', kneeExcursionDeg});
        }
        if (retraced.at(-1).kneeExcursionDeg === 0) {
          states.splice(0, states.length, ...retraced);
          returnedToStanding = true;
          returnMethod = 'checked-kinematic-retrace';
        }
      }
      const depthMm = Math.max(...states.map(frame => frame.depthMm));
      trials.push({profile, peakKneeDeg, depthMm, returnedToStanding, returnMethod, attempts, states});
      if (returnedToStanding && peakKneeDeg >= targetKneeDeg - 1e-8) break;
    }
    const sorted = trials.slice().sort((a, b) => Number(b.returnedToStanding) - Number(a.returnedToStanding) ||
      b.peakKneeDeg - a.peakKneeDeg || b.depthMm - a.depthMm);
    const best = sorted[0];
    const frames = best.states.map(({rig, ...frame}, index) => ({...frame,
      ...(capture ? {track: capture(rig, index)} : {})}));
    return {status: best.peakKneeDeg === 0 ? 'standing-only' :
      best.returnedToStanding ? 'shallow-round-trip' : 'partial-continuation',
      targetKneeDeg, profile: best.profile, peakKneeDeg: best.peakKneeDeg, depthMm: best.depthMm,
      activeSupportToleranceMm: activeSupportToleranceM * 1000,
      returnedToStanding: best.returnedToStanding, returnMethod:best.returnMethod,
      frames, trials: trials.map(({states, ...trial}) => trial)};
  } finally {
    for (const side of sides) Object.assign(contexts[side], original[side]);
  }
}
