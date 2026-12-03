import {test} from 'node:test';
import assert from 'node:assert/strict';
import {verify} from './contact.mjs';
import {readFileSync} from 'node:fs';
test('synthetic paired contact and negative controls',()=>{const result=verify();assert.equal(result.assertions,66);assert.deepEqual(result,JSON.parse(readFileSync(new URL('./synthetic-results.json',import.meta.url),'utf8')));});
