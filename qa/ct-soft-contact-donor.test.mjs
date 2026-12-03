import test from 'node:test';
import assert from 'node:assert/strict';
import {donorMotionStarts,donorStanceStarts,donorThicknessProfile} from './ct-soft-contact-donor.mjs';
import {applySoftContactMorphology} from './ct-soft-contact-stance.mjs';

test('donor medians remain side-specific when forming the fixed patch geometry',()=>{
  const ids=['r-heel','r-mt1','r-mt5','l-heel','l-mt1','l-mt5'];
  const report={status:'native-patch-rays-sampled',scope:'single acquisition with unknown loading',
    regions:Object.fromEntries(ids.map((id,i)=>[id,{summary:{usableRays:36,thickness:{medianMm:12+i}}}]))};
  const profile=donorThicknessProfile(report);
  const patches=applySoftContactMorphology(ids.map(id=>({id,region:id.slice(2)})),'donor',{donor:profile});
  assert.deepEqual(patches.map(patch=>patch.thickness),
    [.012,.013000000000000001,.014,.015,.016,.017]);
  assert.throws(()=>donorThicknessProfile({...report,scope:'known force'}),/unknown-load/);
});

test('donor starts probe only qualified historical trials under original limits and preserve distinct fitted starts',()=>{
  const trials=['10','14','22'].map(index=>({id:'medial-thick-nominal-strict-'+index,passed:true,calibrationModel:'nominal'}));
  const starts=donorStanceStarts(trials);
  assert.equal(starts.length,24);
  assert.deepEqual([...new Set(starts.map(start=>start.reserve))],[0,2,4,6]);
  assert.throws(()=>donorStanceStarts(trials.slice(1)),/qualified original-limit/);
  const rows=[{sourceTrialId:'10',id:'A'},{sourceTrialId:'10',id:'B'},{sourceTrialId:'14',id:'C'}].map(row=>({row}));
  assert.deepEqual(donorMotionStarts(rows).map(({row})=>row.id),['A','C']);
});
