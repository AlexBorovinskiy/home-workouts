import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {readReference} from './exercise-reference.mjs';

const requiredRoles = ['pelvis', 'hipR', 'kneeR', 'ankleR', 'hipL', 'kneeL', 'ankleL'];
const footRoles = ['heelR', 'toeR', 'heelL', 'toeL'];
const pelvisMarkerOrder = ['LASI', 'RASI', 'LPSI', 'RPSI'];
const nonempty = value => typeof value === 'string' && Boolean(value.trim());

export async function loadCTReference(inputPath) {
  const {referenceFile, channelMap, channelDefinitions, displacementScale, scaleMethod, stepDurationS,
    virtualPelvisMarkers, trackPelvisOrientation = false, landmarkReview, footLandmarkReview} =
    JSON.parse(await fs.readFile(inputPath, 'utf8'));
  if (!nonempty(referenceFile) || !nonempty(scaleMethod) ||
      !Number.isFinite(displacementScale) || displacementScale <= 0 ||
      !Number.isFinite(stepDurationS) || stepDurationS <= 0) {
    throw new Error('Expected referenceFile, an explicit displacement scale/method and positive stepDurationS');
  }
  const unmapped = requiredRoles.filter(role => !nonempty(channelMap?.[role]));
  if (unmapped.length) throw new Error('Missing landmark roles: ' + unmapped.join(', '));
  if (new Set(requiredRoles.map(role => channelMap[role])).size !== requiredRoles.length) {
    throw new Error('Required landmark roles must have distinct source channels');
  }
  const document = JSON.parse(await fs.readFile(path.resolve(path.dirname(inputPath), referenceFile), 'utf8'));
  const {source, trialId} = document;
  if (!nonempty(trialId) || !['measured_markers', 'reconstructed_video', 'synthetic', 'model_estimate'].includes(source?.kind)) {
    throw new Error('Expected trialId and declared source.kind');
  }
  if (['measured_markers', 'reconstructed_video'].includes(source.kind) &&
      (!nonempty(source.url) || !nonempty(source.version) || !nonempty(source.toolVersion) ||
       !(source.license === null || nonempty(source.license)))) {
    throw new Error('Document source URL, version, tool version and license (or null if unknown)');
  }
  if (source.kind !== 'synthetic') {
    for (const role of requiredRoles) {
      const channel = channelMap[role];
      const definition = channelDefinitions?.[channel];
      const expected = role === 'pelvis' ? 'pelvis_origin' : 'joint_center';
      if (definition?.kind !== expected || !nonempty(definition.anatomicalDefinition) ||
          !nonempty(definition.derivation)) {
        throw new Error(`Expected ${expected} definition and derivation for ${role} (${channel})`);
      }
    }
  }
  const frames = readReference(document, channelMap);
  if (virtualPelvisMarkers !== undefined &&
      (!nonempty(virtualPelvisMarkers?.landmarkDefinition) || pelvisMarkerOrder.some(name => {
        const point = virtualPelvisMarkers?.restPoints?.[name];
        return !Array.isArray(point) || point.length !== 3 || !point.every(Number.isFinite);
      }))) {
    throw new Error('Expected virtual pelvis marker placement method and four finite rest-space XYZ triples');
  }
  if (typeof trackPelvisOrientation !== 'boolean' || (trackPelvisOrientation &&
      (!virtualPelvisMarkers || pelvisMarkerOrder.some(name => !nonempty(channelMap[name])) ||
       new Set(pelvisMarkerOrder.map(name => channelMap[name])).size !== pelvisMarkerOrder.length))) {
    throw new Error('Pelvis orientation tracking requires four distinct source marker channels and CT virtual marker placements');
  }
  if (frames[0].phase !== 'standing') throw new Error('The first frame must be standing');
  const firstUnavailable = frames.map(frame => {
    const missing = requiredRoles.filter(role => !frame.markers[role]?.position);
    if (trackPelvisOrientation) missing.push(...pelvisMarkerOrder.filter(name => !frame.markers[name]?.position));
    const unconfirmedContacts = ['left', 'right'].filter(side => frame.contacts?.[side]?.state !== 'contact');
    return {t: frame.t, missing, unconfirmedContacts};
  }).find(row => row.missing.length || row.unconfirmedContacts.length) ?? null;
  const standingFootChannelsMissing = footRoles.filter(role => !frames[0].markers[role]?.position);
  if (firstUnavailable?.t === frames[0].t) {
    throw new Error('The standing frame lacks required data: ' + JSON.stringify(firstUnavailable));
  }
  return {
    kind: source.kind, trialId, source, provenance: document.provenance, channelMap, channelDefinitions,
    displacementScale, scaleMethod, stepDurationS, landmarkReview, footLandmarkReview,
    frames, trackPelvisOrientation,
    virtualPelvisMarkers: virtualPelvisMarkers && {
      markerOrder: pelvisMarkerOrder,
      landmarkDefinition: virtualPelvisMarkers.landmarkDefinition,
      restPoints: pelvisMarkerOrder.map(name => virtualPelvisMarkers.restPoints[name])
    },
    preflight: {frameCount: frames.length, firstUnavailable, standingFootChannelsMissing}
  };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  if (process.argv.length !== 3) throw new Error('Usage: node qa/ct-reference-input.mjs path/to/trial-config.json');
  const {kind, trialId, preflight} = await loadCTReference(process.argv[2]);
  console.log(JSON.stringify({trialId, kind, ...preflight}, null, 2));
}
