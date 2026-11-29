import assert from 'node:assert/strict';
import test from 'node:test';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {createMotionTargets, motionResidual, readReference, shankInclinationChanges} from './exercise-reference.mjs';
import {loadCTReference} from './ct-reference-input.mjs';

const marker = position => ({position, confidence: null, occluded: false});
const document = {
  schemaVersion: '0.1',
  coordinates: {
    units: 'm', timeUnits: 's', handedness: 'right', axes: {x: 'forward', y: 'up', z: 'right'},
    sourceToCanonical: {rotationRowMajor: [1,0,0,0,1,0,0,0,1], translationM: [1,0,2]},
    calibration: {scaleKnown: true}
  },
  frames: [
    {t: .3, phase: 'standing', markers: {
      pelvis: marker([0, 2, 0]), hip: marker([0, 2, 0]), knee: marker([0, 1, 0]),
      ankle: marker([0, 0, 0]), heel: marker([0, 0, 0]), toe: marker([1, 0, 0])
    }},
    {t: .7, phase: 'bottom', markers: {
      pelvis: marker([0, 1.5, 0]), hip: marker([0, 1.5, 0]), knee: marker([1, 1, 0]), ankle: marker([0, 0, 0])
    }},
    {t: 1.2, phase: 'ascent', markers: {knee: {...marker([1, 1, 0]), occluded: true}}}
  ]
};
const map = Object.fromEntries(['pelvis','hip','knee','ankle','heel','toe'].map(role => [role, role]));

test('preserves timing and masks occluded samples in a single canonical frame', () => {
  const frames = readReference(document, map);
  assert.deepEqual(frames[0].markers.knee.position, [1,1,2]);
  assert.deepEqual(shankInclinationChanges(frames), [
    {t: .3, changeDeg: 0}, {t: .7, changeDeg: 45}, {t: 1.2, changeDeg: null}
  ]);
  const unknown = structuredClone(document);
  unknown.coordinates.calibration.scaleKnown = false;
  assert.throws(() => readReference(unknown, map), /Unknown scale/);
  const duplicate = structuredClone(document);
  duplicate.frames[1].t = duplicate.frames[0].t;
  assert.throws(() => readReference(duplicate, map), /Timestamps/);
});

test('retargets directions at fixed rig lengths and scales root displacement once', () => {
  const frames = readReference(document, map);
  const targets = createMotionTargets(frames, {
    root: 'pelvis', segments: [['hip', 'knee'], ['knee', 'ankle']],
    standingRigPoints: {pelvis:[0,1,0], hip:[0,1,0], knee:[0,.5,0], ankle:[0,0,0]},
    displacementScale: .5
  });
  assert.deepEqual(targets[1].rootTarget, [0,.75,0]);
  assert.equal(targets[1].segments[0].length, .5);
  assert.deepEqual(motionResidual(targets[0], {
    pelvis:[0,1,0], hip:[0,1,0], knee:[0,.5,0], ankle:[0,0,0]
  }).residual, Array(9).fill(0));
  assert.deepEqual(motionResidual(targets[2], {}).residual, []);
});

test('preflight identifies the exact time of the first unusable planted frame', async t => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'ct-reference-test-'));
  t.after(() => fs.rm(dir, {recursive: true}));
  const trial = structuredClone(document);
  trial.trialId = 'SYNTHETIC-PREFLIGHT-TEST';
  trial.source = {kind: 'synthetic'};
  const contacts = {left:{state:'contact'}, right:{state:'contact'}};
  const channels = ['pelvis','hipR','kneeR','ankleR','hipL','kneeL','ankleL'];
  const markers = Object.fromEntries(channels.map((role, i) => [role, marker([0,i,0])]));
  trial.frames = [
    {t:.3, phase:'standing', markers, contacts},
    {t:.7, phase:'descent', markers:{...markers, kneeR:marker(null)}, contacts:{left:contacts.left}}
  ];
  const config = {
    referenceFile:'trial.json', channelMap:Object.fromEntries(channels.map(role=>[role,role])),
    displacementScale:1, scaleMethod:'synthetic test', stepDurationS:.1
  };
  const configPath = path.join(dir, 'config.json');
  await fs.writeFile(path.join(dir, 'trial.json'), JSON.stringify(trial));
  await fs.writeFile(configPath, JSON.stringify(config));
  const {preflight} = await loadCTReference(configPath);
  assert.deepEqual(preflight, {frameCount:2, firstUnavailable:{t:.7, missing:['kneeR'], unconfirmedContacts:['right']},
    standingFootChannelsMissing:['heelR','toeR','heelL','toeL']});
  config.channelMap.kneeR = 'kneeL';
  await fs.writeFile(configPath, JSON.stringify(config));
  await assert.rejects(loadCTReference(configPath), /distinct source channels/);

  trial.source = {
    kind:'measured_markers', url:'https://example.org/trial', version:'1', toolVersion:'1', license:null
  };
  config.channelMap.kneeR = 'RKNE';
  for (const frame of trial.frames) frame.markers = {...frame.markers, RKNE:frame.markers.kneeR};
  config.channelDefinitions = Object.fromEntries(channels.map(role => [config.channelMap[role], {
    kind:role === 'pelvis' ? 'pelvis_origin' : 'joint_center',
    anatomicalDefinition:role, derivation:'Test calibration'
  }]));
  config.channelDefinitions.RKNE.kind = 'surface_marker';
  await fs.writeFile(path.join(dir, 'trial.json'), JSON.stringify(trial));
  await fs.writeFile(configPath, JSON.stringify(config));
  await assert.rejects(loadCTReference(configPath), /joint_center definition and derivation for kneeR \(RKNE\)/);
  config.channelMap.kneeR = 'kneeR';
  config.channelDefinitions.kneeR = {
    kind:'joint_center', anatomicalDefinition:'Right tibiofemoral center',
    derivation:'Test center reconstructed from a calibrated segment model'
  };
  await fs.writeFile(configPath, JSON.stringify(config));
  assert.deepEqual((await loadCTReference(configPath)).preflight, preflight);
  config.virtualPelvisMarkers = {
    landmarkDefinition:'Synthetic rest-space points',
    restPoints:{RPSI:[1,-1,0], LASI:[-1,1,0], RASI:[1,1,0], LPSI:[-1,-1,0]}
  };
  await fs.writeFile(configPath, JSON.stringify(config));
  assert.deepEqual((await loadCTReference(configPath)).virtualPelvisMarkers.restPoints,
    [[-1,1,0], [1,1,0], [-1,-1,0], [1,-1,0]]);
  config.trackPelvisOrientation = true;
  await fs.writeFile(configPath, JSON.stringify(config));
  await assert.rejects(loadCTReference(configPath), /four distinct source marker channels/);
  for (const [name, point] of Object.entries(config.virtualPelvisMarkers.restPoints)) {
    config.channelMap[name] = name;
    trial.frames[0].markers[name] = marker(point);
    trial.frames[1].markers[name] = marker(name === 'RPSI' ? null : point);
  }
  await fs.writeFile(path.join(dir, 'trial.json'), JSON.stringify(trial));
  await fs.writeFile(configPath, JSON.stringify(config));
  const tracked = await loadCTReference(configPath);
  assert.equal(tracked.trackPelvisOrientation, true);
  assert.deepEqual(tracked.preflight.firstUnavailable.missing, ['kneeR', 'RPSI']);
  delete config.virtualPelvisMarkers.restPoints.RPSI;
  await fs.writeFile(configPath, JSON.stringify(config));
  await assert.rejects(loadCTReference(configPath), /four finite rest-space XYZ triples/);
});
