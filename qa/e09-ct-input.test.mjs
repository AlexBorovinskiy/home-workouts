import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {buildCTConfig, convert} from '../tools/e09-ct-input.mjs';
import {loadCTReference} from './ct-reference-input.mjs';

const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const centres = {
  pelvis: [0, 0, .8], hipR: [.12, 0, .8], kneeR: [.12, 0, .45], ankleR: [.12, 0, .1],
  hipL: [-.12, 0, .8], kneeL: [-.12, 0, .45], ankleL: [-.12, 0, .1]
};
const rawRow = Array.from({length: 117}, (_, index) => index).join(',');
const raw = Buffer.from(Array(233).fill(rawRow).join(',\r\n') + ',\r\n');
const sidecar = {
  rawSha256: sha256(raw), axisEvidence: 'Synthetic calibration', contactEvidence: 'Synthetic support',
  phaseEvidence: 'Synthetic event times',
  coordinates: {
    units: 'm', timeUnits: 's', handedness: 'right', axes: {x: 'right', y: 'anterior', z: 'superior'},
    calibration: {scaleKnown: true},
    sourceToCanonical: {rotationRowMajor: [0,1,0,0,0,1,1,0,0], translationM: [1,2,3]}
  },
  channelDefinitions: Object.fromEntries(Object.keys(centres).map(role => [role, {
    kind: role === 'pelvis' ? 'pelvis_origin' : 'joint_center', anatomicalDefinition: role,
    derivation: 'Synthetic construction', provenance: 'synthetic'
  }])),
  samples: Array.from({length: 233}, (_, index) => ({
    t: index / 100,
    phase: index === 0 || index === 232 ? 'standing' : index < 116 ? 'descent' : index === 116 ? 'bottom' : 'ascent',
    centres: {...centres},
    contacts: {left: {state: 'contact', evidence: 'Synthetic support'}, right: {state: 'contact', evidence: 'Synthetic support'}}
  }))
};
const markerExport = {
  units: 'm', reference: {sequenceId: 'SYNTHETIC', frameIndex: 0, axes: {x: 'anterior', y: 'superior', z: 'right'}},
  virtualPelvisMarkers: {
    landmarkDefinition: 'Synthetic rest markers',
    restPoints: {LASI: [.1, .03, -.12], RASI: [.1, .03, .12], LPSI: [-.1, 0, -.08], RPSI: [-.1, 0, .08]}
  }
};
const markerBytes = Buffer.from(JSON.stringify(markerExport));
const settings = {
  displacementScale: .9, scaleMethod: 'Synthetic scale fixture', stepDurationS: .01,
  markerExportSha256: sha256(markerBytes), landmarkReview: 'Synthetic marker review fixture'
};

test('converts and loads a synthetic 233-frame trial with reviewed CT config', async t => {
  const folder = await fs.mkdtemp(path.join(os.tmpdir(), 'e09-ct-config-'));
  t.after(() => fs.rm(folder, {recursive: true, force: true}));
  await fs.mkdir(path.join(folder, 'config'));
  const document = convert(raw, sidecar, true);
  const config = buildCTConfig(document, '../trial.json', settings, markerBytes);
  assert.equal(document.source.kind, 'synthetic');
  assert.equal(document.source.rawSha256, sidecar.rawSha256);
  assert.equal(document.provenance.contactEvidence, sidecar.contactEvidence);
  assert.deepEqual(document.frames[0].markers.toeL.position, [.096, .097, .098]);
  assert.deepEqual(config.channelDefinitions, sidecar.channelDefinitions);
  assert.equal(config.landmarkReview.markerExportSha256, settings.markerExportSha256);

  const configPath = path.join(folder, 'config', 'ct.json');
  await fs.writeFile(path.join(folder, 'trial.json'), JSON.stringify(document));
  await fs.writeFile(configPath, JSON.stringify(config));
  const loaded = await loadCTReference(configPath);
  assert.equal(loaded.kind, 'synthetic');
  assert.deepEqual(loaded.frames.map(frame => frame.t), sidecar.samples.map(sample => sample.t));
  assert.deepEqual(loaded.frames.map(frame => frame.phase), sidecar.samples.map(sample => sample.phase));
  assert.deepEqual(loaded.frames[0].markers.pelvis.position, [1, 2.8, 3]);
  assert.deepEqual(loaded.frames[0].markers.LASI.position, [1.07, 2.071, 3.069]);
  assert.equal(loaded.trackPelvisOrientation, true);
  assert.equal(loaded.displacementScale, .9);
  assert.equal(loaded.stepDurationS, .01);
  assert.deepEqual(loaded.virtualPelvisMarkers.restPoints, Object.values(markerExport.virtualPelvisMarkers.restPoints));
  assert.deepEqual(loaded.preflight, {frameCount: 233, firstUnavailable: null,
    standingFootChannelsMissing: ['heelR', 'toeR', 'heelL', 'toeL']});

  const withFeet = buildCTConfig(document, '../trial.json', {...settings, footLandmarkReview: 'Synthetic correspondence'}, markerBytes);
  await fs.writeFile(configPath, JSON.stringify(withFeet));
  assert.deepEqual((await loadCTReference(configPath)).preflight.standingFootChannelsMissing, []);
});

test('rejects missing or inconsistent data before producing a CT trial or config', () => {
  assert.throws(() => convert(raw, sidecar), /Unexpected raw E09 SHA256/);
  assert.throws(() => convert(raw, {...sidecar, rawSha256: 'bad'}, true), /Sidecar raw SHA mismatch/);

  const unavailableContact = structuredClone(sidecar);
  unavailableContact.samples[50].contacts.left.state = 'unknown';
  assert.throws(() => convert(raw, unavailableContact, true), /Planted contact not documented at 50 left/);

  const reflectedCalibration = structuredClone(sidecar);
  reflectedCalibration.coordinates.sourceToCanonical.rotationRowMajor[1] = -1;
  assert.throws(() => convert(raw, reflectedCalibration, true), /proper and orthonormal/);

  const untrackedCentre = structuredClone(sidecar);
  delete untrackedCentre.samples[49].centres.hipR;
  assert.throws(() => convert(raw, untrackedCentre, true), /Missing centre hipR at 49/);

  const document = convert(raw, sidecar, true);
  assert.throws(() => buildCTConfig(document, 'trial.json', {...settings, stepDurationS: 0}, markerBytes), /positive stepDurationS/);
  assert.throws(() => buildCTConfig(document, 'trial.json', {...settings, markerExportSha256: 'bad'}, markerBytes), /matching SHA256/);
  assert.throws(() => buildCTConfig(document, 'trial.json', {...settings, landmarkReview: ''}, markerBytes), /review reference/);
  const wrongRestFrame = Buffer.from(JSON.stringify({...markerExport, reference: {...markerExport.reference, frameIndex: 4}}));
  assert.throws(() => buildCTConfig(document, 'trial.json', {...settings, markerExportSha256: sha256(wrongRestFrame)}, wrongRestFrame),
    /registered rest pose/);
});
