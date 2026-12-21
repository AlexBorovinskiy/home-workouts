'use strict';
// One scalar, never a mesh. The caller projects the swept AABB candidates
// for the current pose onto the plane normal to the proposed translation.
// pair() is the original triangle-overlap primitive from a6d4867.
const {pair} = require('../distal/approach.cjs');
const data = require('node:fs').readFileSync(0);
const stride = 2*3*4*8;
if (process.stdout.isTTY || !data.length || data.length % stride) throw Error('projection input');
let travel = 0, blocked = false;
function add(gap, weight) {
  if (!Number.isFinite(gap) || !Number.isFinite(weight)) throw Error('projection');
  if (gap <= 0) return;
  if (weight <= 1e-9) {blocked = true; return;}
  travel = Math.max(travel, gap/weight);
}
const vertex = i => [0, 8, 16, 24].map(j => data.readDoubleLE(i+j));
const triangle = i => [vertex(i), vertex(i+32), vertex(i+64)];
for (let k=0; k<data.length; k+=stride) pair(triangle(k), triangle(k+stride/2), add);
process.stdout.write(JSON.stringify({blocked, travel}));
