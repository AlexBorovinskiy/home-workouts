import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {fitPlantarTangentPlane} from './ct-plantar-support.mjs';

test('finds the common support plane of the heel and both forefoot regions', () => {
  const point = (x,y,z) => new THREE.Vector3(x,y,z);
  const rotation = new THREE.Matrix4().makeRotationX(.17);
  const actual = [point(0,0,0),point(.15,0,-.045),point(.14,0,.045)].map(p=>p.applyMatrix4(rotation));
  const normal = point(0,1,0).transformDirection(rotation);
  const regions = actual.map(p => [p.clone().addScaledVector(normal,.01),p]);
  const landmarks = actual.map((p,i) => p.clone().addScaledVector(normal,i*.004));
  const fit = fitPlantarTangentPlane({regions,landmarks});
  assert.ok(fit.spreadMm < 1e-8);
  assert.ok(fit.normal.distanceTo(normal) < 1e-10);
  assert.ok(fit.points.every((p,i)=>p.equals(actual[i])));
  assert.ok(fit.deviationDeg > 1);
});
