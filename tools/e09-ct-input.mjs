import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {readReference} from '../qa/exercise-reference.mjs';

const RAW_SHA256 = 'cd0eea1102bf245dc9070102696be11c1c1de769bb7e40ea28d0bf5f942cfbf4';
const FRAME_COUNT = 233;
const SAMPLE_RATE = 100;
const CENTRE_ROLES = ['pelvis', 'hipR', 'kneeR', 'ankleR', 'hipL', 'kneeL', 'ankleL'];
const PELVIS_MARKERS = ['LASI', 'RASI', 'LPSI', 'RPSI'];
const FOOT_MARKERS = ['heelL', 'toeL', 'heelR', 'toeR'];
const MARKER_INDICES = {LASI: 23, RASI: 24, LPSI: 25, RPSI: 26, heelL: 31, toeL: 32, heelR: 37, toeR: 38};

const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const nonempty = value => typeof value === 'string' && Boolean(value.trim());
const position = point => Array.isArray(point) && point.length === 3 && point.every(Number.isFinite);
const marker = point => ({position: point, confidence: null, occluded: null});
const mapRoles = roles => Object.fromEntries(roles.map(role => [role, role]));

function ensure(condition, message) {
  if (!condition) throw new Error(message);
}

export function convert(raw, sidecar, synthetic = false) {
  const rawSha256 = sha256(raw);
  ensure(synthetic || rawSha256 === RAW_SHA256, 'Unexpected raw E09 SHA256');
  ensure(sidecar?.rawSha256 === rawSha256, 'Sidecar raw SHA mismatch');
  const {axisEvidence, contactEvidence, phaseEvidence, coordinates, channelDefinitions, samples} = sidecar;
  ensure([axisEvidence, contactEvidence, phaseEvidence].every(nonempty), 'Missing axis/contact/phase evidence');

  const supportedProvenance = ['model_estimate', 'measured_center', 'reconstructed_video'];
  if (synthetic) supportedProvenance.push('synthetic');
  for (const role of CENTRE_ROLES) {
    const definition = channelDefinitions?.[role];
    ensure(definition?.kind === (role === 'pelvis' ? 'pelvis_origin' : 'joint_center') &&
      nonempty(definition.anatomicalDefinition) && nonempty(definition.derivation) &&
      supportedProvenance.includes(definition.provenance), 'Missing centre definition: ' + role);
  }

  ensure(Array.isArray(samples) && samples.length === FRAME_COUNT, 'Expected 233 sidecar samples');
  const lines = raw.toString('utf8').replace(/^\uFEFF/, '').replace(/\r?\n$/, '').split(/\r?\n/);
  ensure(lines.length === FRAME_COUNT, 'Expected 233 raw samples');
  const frames = lines.map((line, index) => {
    const cells = line.split(',');
    if (cells.length === 118 && cells[117].trim() === '') cells.pop();
    ensure(cells.length === 117 && cells.every(value => value.trim() !== '' && Number.isFinite(Number(value))),
      'Invalid raw row ' + index);
    const {t, phase, centres, contacts} = samples[index] ?? {};
    ensure(t === index / SAMPLE_RATE && nonempty(phase) && (index !== 0 || phase === 'standing'),
      'Invalid time/phase ' + index);
    const markers = Object.fromEntries(Object.entries(MARKER_INDICES).map(([name, column]) => [
      name, marker(cells.slice(3 * column, 3 * column + 3).map(value => Number(value) / 1000))
    ]));
    for (const role of CENTRE_ROLES) {
      const centre = centres?.[role];
      ensure(position(centre), 'Missing centre ' + role + ' at ' + index);
      markers[role] = marker(centre);
    }
    for (const side of ['left', 'right']) {
      const contact = contacts?.[side];
      ensure(contact?.state === 'contact' && nonempty(contact.evidence),
        'Planted contact not documented at ' + index + ' ' + side);
    }
    return {t, phase, markers, contacts};
  });

  const document = {
    schemaVersion: '0.1',
    trialId: synthetic ? 'synthetic-fixture' : 'm01_s02_e09',
    source: {
      kind: synthetic ? 'synthetic' : 'measured_markers',
      url: synthetic ? null : 'https://zenodo.org/records/23104965',
      version: '1.0', toolVersion: 'e09-ct-input/1', license: synthetic ? null : 'PDDL', rawSha256
    },
    coordinates, channelDefinitions,
    provenance: {axisEvidence, contactEvidence, phaseEvidence, centres: 'sidecar; not inferred from raw markers',
      centreUnits: 'm in source axes'},
    frames
  };
  // Validate the calibration and sample metadata, then leave the document in
  // source coordinates. The CT loader applies the transform during replay.
  readReference(document, mapRoles([...CENTRE_ROLES, ...Object.keys(MARKER_INDICES)]));
  return document;
}

export function buildCTConfig(document, referenceFile, settings, markerExportBytes) {
  const {displacementScale, scaleMethod, stepDurationS, markerExportSha256, landmarkReview, footLandmarkReview} = settings;
  ensure(nonempty(referenceFile) && Number.isFinite(displacementScale) && displacementScale > 0 && nonempty(scaleMethod) &&
    Number.isFinite(stepDurationS) && stepDurationS > 0, 'Expected a reference path, explicit displacement scale/method and positive stepDurationS');
  ensure(nonempty(landmarkReview) && markerExportSha256 === sha256(markerExportBytes),
    'Expected a review reference and the matching SHA256 of the CT marker export');
  ensure(footLandmarkReview === undefined || nonempty(footLandmarkReview), 'Expected a review reference for foot landmarks');

  const {units, reference, virtualPelvisMarkers} = JSON.parse(markerExportBytes.toString('utf8'));
  const axes = reference?.axes;
  ensure(units === 'm' && nonempty(reference?.sequenceId) && reference.frameIndex === 0 &&
    axes?.x === 'anterior' && axes.y === 'superior' && axes.z === 'right',
    'Expected CT marker export in the registered rest pose with canonical axes and metres');
  ensure(nonempty(virtualPelvisMarkers?.landmarkDefinition) &&
    PELVIS_MARKERS.every(name => position(virtualPelvisMarkers.restPoints?.[name])),
    'Expected reviewed CT pelvis placements for all four markers');

  return {
    referenceFile,
    channelMap: mapRoles([...CENTRE_ROLES, ...PELVIS_MARKERS, ...(footLandmarkReview ? FOOT_MARKERS : [])]),
    channelDefinitions: document.channelDefinitions,
    displacementScale, scaleMethod, stepDurationS, virtualPelvisMarkers,
    trackPelvisOrientation: true,
    landmarkReview: {evidence: landmarkReview, markerExportSha256, reference},
    ...(footLandmarkReview ? {footLandmarkReview} : {})
  };
}

export function selftest() {
  const raw = Buffer.from(Array(FRAME_COUNT).fill(Array(117).fill('1000').join(',')).join('\n'));
  const sidecar = {
    rawSha256: sha256(raw), axisEvidence: 'synthetic', contactEvidence: 'synthetic', phaseEvidence: 'synthetic',
    coordinates: {units: 'm', timeUnits: 's', handedness: 'right', axes: {x: 'anterior', y: 'superior', z: 'right'},
      calibration: {scaleKnown: true}, sourceToCanonical: {rotationRowMajor: [1,0,0,0,1,0,0,0,1], translationM: [0,0,0]}},
    channelDefinitions: Object.fromEntries(CENTRE_ROLES.map(role => [role, {
      kind: role === 'pelvis' ? 'pelvis_origin' : 'joint_center', anatomicalDefinition: 'synthetic',
      derivation: 'synthetic', provenance: 'synthetic'
    }])),
    samples: Array.from({length: FRAME_COUNT}, (_, index) => ({
      t: index / SAMPLE_RATE, phase: index === 0 ? 'standing' : 'synthetic',
      centres: Object.fromEntries(CENTRE_ROLES.map(role => [role, [0,0,0]])),
      contacts: {left: {state: 'contact', evidence: 'synthetic'}, right: {state: 'contact', evidence: 'synthetic'}}
    }))
  };
  const document = convert(raw, sidecar, true);
  ensure(document.frames.length === FRAME_COUNT && document.frames.at(-1).t === 2.32 &&
    document.frames[0].markers.LASI.position[0] === 1, 'Preservation failure');
  for (const mutate of [value => delete value.axisEvidence, value => delete value.channelDefinitions.hipL,
    value => delete value.samples[50].contacts.left, value => { value.samples[50].t = 0; }]) {
    const invalid = structuredClone(sidecar);
    mutate(invalid);
    let rejected = false;
    try { convert(raw, invalid, true); } catch { rejected = true; }
    ensure(rejected, 'Negative test failed');
  }
  console.log('Synthetic preservation and four rejection tests PASS');
}

function runCLI(args) {
  if (args.length === 1 && args[0] === '--selftest') return selftest();
  const [rawPath, sidecarPath, trialPath, flag, settingsPath, configPath] = args;
  ensure(args.length === 3 || (args.length === 6 && flag === '--ct-config'),
    'Usage: node tools/e09-ct-input.mjs raw.txt sidecar.json trial.json [--ct-config settings.json config.json]');
  const trial = convert(fs.readFileSync(rawPath), JSON.parse(fs.readFileSync(sidecarPath, 'utf8')));
  let config;
  if (configPath) {
    const settings = JSON.parse(fs.readFileSync(settingsPath, 'utf8'));
    ensure(nonempty(settings.markerExportFile), 'Expected markerExportFile relative to the settings file');
    const markerPath = path.resolve(path.dirname(settingsPath), settings.markerExportFile);
    ensure(new Set([trialPath, configPath].map(file => path.resolve(file))).size === 2 &&
      [rawPath, sidecarPath, settingsPath, markerPath].every(input =>
        [trialPath, configPath].every(output => path.resolve(input) !== path.resolve(output))),
      'Use distinct trial and config output files separate from the inputs');
    config = buildCTConfig(trial, path.relative(path.dirname(configPath), trialPath), settings, fs.readFileSync(markerPath));
  }
  fs.writeFileSync(trialPath, JSON.stringify(trial, null, 2) + '\n');
  if (config) fs.writeFileSync(configPath, JSON.stringify(config, null, 2) + '\n');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) runCLI(process.argv.slice(2));
