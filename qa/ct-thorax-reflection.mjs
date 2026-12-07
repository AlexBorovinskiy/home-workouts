import assert from 'node:assert/strict';
import {Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

export function createCtThoraxReflection(standingSternum, {normal, offset_m: d}) {
  const [x, y, z] = normal;
  assert(Math.abs(new Vector3(x, y, z).length() - 1) < 1e-10);
  assert(Number.isFinite(d));
  // The fitted plane n·p = d in row 0 is carried by the sternum.
  const world = new Matrix4().set(
    1 - 2 * x * x, -2 * x * y, -2 * x * z, 2 * d * x,
    -2 * y * x, 1 - 2 * y * y, -2 * y * z, 2 * d * y,
    -2 * z * x, -2 * z * y, 1 - 2 * z * z, 2 * d * z,
    0, 0, 0, 1,
  );
  const initial = new Matrix4().fromArray(standingSternum);
  const local = initial.clone().invert().multiply(world).multiply(initial);
  return sternum => {
    const chest = new Matrix4().fromArray(sternum);
    return chest.clone().multiply(local).multiply(chest.invert());
  };
}
