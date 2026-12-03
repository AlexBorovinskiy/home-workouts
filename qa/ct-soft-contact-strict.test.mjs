import test from 'node:test';
import assert from 'node:assert/strict';
import {strictStanceResidual,tightenedSubtalarRanges} from './ct-soft-contact-strict.mjs';

test('strict continuation terminates at the exact original range on each side', () => {
  const original={r:[-15,9],l:[-15,8]}, historical={r:[-23,9],l:[-35,8]};
  const stages=tightenedSubtalarRanges(original,historical,'continuation');
  assert.deepEqual(stages.at(-1),original);
  for(const [side,[lower,upper]] of Object.entries(original)){
    assert(stages.every(stage=>stage[side][0]>=historical[side][0]&&stage[side][1]===upper));
    assert(stages.slice(0,-1).every(stage=>stage[side][0]<lower));
  }
  assert.deepEqual(tightenedSubtalarRanges(original,historical,'direct'),[original]);
});

test('near-contact and inside-width margins favor feasible support without redefining gates', () => {
  const soft={intervals:[{id:'r-heel'},{id:'r-mt1'},{id:'l-heel'},{id:'l-mt5'}],residualMm:[0,.1,1.06,2.09]};
  const input={soft,pads:soft.intervals.map(row=>row.id),contactMarginMm:.25,widthRangeMm:[329,427.35],
    activeMarginMm:-42.88,originalMarginMm:5.99,geometry:{signedWidthMm:431.96,signedYawDeg:[10,5]}};
  const residual=strictStanceResidual(input);
  assert(residual[2]>100&&residual[3]>200);
  assert(residual[5]>150&&residual[10]>800&&residual[11]===0);
  assert(strictStanceResidual({...input,soft:{...soft,residualMm:[0,0,0,0]},
    geometry:{...input.geometry,signedWidthMm:420},activeMarginMm:3}).every(x=>x===0));
});
