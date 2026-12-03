import {ctAnkleProfile, ctSubtalarProfile} from './ct-ankle-motion.mjs';
import {solveFixedFootCtLeg} from './ct-planted-ankle.mjs';

export const plantedLegSeed = Object.freeze({
  source: '525d817fe9785ebff98dcfebfcce4da46b2842eb',
  preview: '98ad7a6740a0426716cf8b7e65f95a59229377c3',
  verification: 'd18b215b3d85b57ea17c69296f209acd8e3d2394',
  id: 'vhm-donor-median-nominal-12',
});

const stepDeg = .25;
const plantarExcursionDeg = 6;

export function scanPlantedCtLeg(THREE, {side, plantedCalcaneus, ankleDeg, subtalarDeg, kneeDelta, inspect}) {
  const ankleRangeDeg = ctAnkleProfile(side).range;
  const subtalarRangeDeg = ctSubtalarProfile(side).range;
  function sample(angleDeg) {
    const pose = solveFixedFootCtLeg(THREE, {
      side, plantedCalcaneus, ankleDeg: angleDeg, subtalarDeg, kneeDelta,
    });
    if (!pose) return {angleDeg, accepted:false, firstFailure:'outside original joint range'};
    const evidence = inspect(pose, angleDeg);
    const firstFailure = Object.keys(evidence.gates).find(gate => !evidence.gates[gate]) ?? null;
    return {angleDeg, ankleReserveDeg:ankleRangeDeg[1]-angleDeg, ...evidence, accepted:!firstFailure, firstFailure};
  }
  const standing = sample(ankleDeg);
  const samples = [standing], firstBlocked = {plantar:null, dorsal:null};
  if (standing.accepted) {
    for (const [direction, endAngle, sign] of [
      ['plantar', Math.max(ankleRangeDeg[0], ankleDeg-plantarExcursionDeg), -1],
      ['dorsal', ankleRangeDeg[1]+stepDeg, 1],
    ]) {
      for (let angle = ankleDeg + sign*stepDeg; angle*sign <= endAngle*sign; angle += sign*stepDeg) {
        const probe = sample(angle);
        samples.push(probe);
        if (!probe.accepted) {
          firstBlocked[direction] = probe;
          break;
        }
      }
    }
  }
  const accepted = samples.filter(row => row.accepted);
  return {
    ankleRangeDeg, subtalarRangeDeg, standingAnkleDeg:ankleDeg, standingSubtalarDeg:subtalarDeg,
    stepDeg, requestedPlantarExcursionDeg:plantarExcursionDeg,
    acceptedRangeDeg:accepted.length ? [Math.min(...accepted.map(row=>row.angleDeg)),
      Math.max(...accepted.map(row=>row.angleDeg))] : null,
    firstBlocked, samples:samples.sort((a,b)=>a.angleDeg-b.angleDeg),
  };
}

export function buildPlantedCtLegTrack(rigReference, meshKeys, samples, standingDeg) {
  const accepted = samples.filter(row=>row.accepted);
  const standingIndex = accepted.findIndex(row=>row.angleDeg===standingDeg);
  if (standingIndex < 0 || accepted.length < 2) return null;
  const lower = accepted.slice(0, standingIndex);
  const upper = accepted.slice(standingIndex+1);
  // A diagnostic replay of the checked spatial samples about the fixed foot.
  const path = [accepted[standingIndex], ...lower.slice().reverse(), ...accepted.slice(1), ...upper.slice(0,-1).reverse()];
  if (upper.length) path.push(accepted[standingIndex]);
  return {version:1, rigReference, meshKeys, frames:path.map(({angleDeg, matrices},i)=>({
    t:i*.075, angleDeg, matrices,
  }))};
}
