import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const [expectedPath, actualPath] = process.argv.slice(2);
assert(expectedPath && actualPath, 'Pass the committed and replayed JSON paths');
const [expected, actual] = await Promise.all([expectedPath, actualPath].map(async file =>
  JSON.parse(await readFile(file, 'utf8'))));
let maxError = 0;
function compare(a, b, field) {
  if (typeof a === 'number') {
    assert.equal(typeof b, 'number', field);
    const error = Math.abs(a - b);
    assert(error <= 1e-6, field + ' numeric discrepancy: ' + error);
    maxError = Math.max(maxError, error);
    return;
  }
  if (a !== null && typeof a === 'object') {
    assert(b !== null && typeof b === 'object', field);
    assert.equal(Array.isArray(a), Array.isArray(b), field);
    assert.deepEqual(Object.keys(a).sort(), Object.keys(b).sort(), field);
    for (const key of Object.keys(a)) compare(a[key], b[key], field + '.' + key);
    return;
  }
  assert.equal(a, b, field);
}
compare(expected, actual, 'comparison');
console.log('Pinned JSON replay matched. Largest numeric discrepancy: ' + maxError);
