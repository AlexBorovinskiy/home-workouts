// Counterfactuals on the source inputs. No result here can be issued as a forecast.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {residual} from '../engine-01-a-left-knee/left.mjs';
import {sample,samePose} from '../engine-01-a-left-chain/timeline.mjs';
import {links,solve} from './chain.mjs';
import {verify} from './source.mjs';

export function localControls(source) {
  verify(source);
  const {right,parents,factors,keys}=source;
  const matrix=a=>new Matrix4().fromArray(a);
  const results={};
  for (const [j,r] of links.entries()) {
    const expected=keys.map(row=>row[j]);
    function variant(change) {
      const rows=factors.map((row,i)=>{
        const copy=row.slice();
        change(copy,i);
        return solve(parents[i],copy)[j];
      });
      const delta=residual(rows,expected);
      need(delta.maxAbs>1e-8,'insensitive-'+r.left);
      return delta;
    }
    // Alter only the named local, leave every other link unchanged.
    const noMirror=variant((row,i)=>{
      row[j]=matrix(right[i][j]).invert().multiply(matrix(right[i][j+1])).toArray();
    });
    const frozen=variant(row=>{row[j]=factors[0][j];});
    const fixedTranslation=variant(row=>{
      row[j]=row[j].slice();
      for (const n of [12,13,14]) row[j][n]=factors[0][j][n];
    });
    // Omit the previous link to force the grandparent, keeping this local intact.
    const bypass=j?variant(row=>{row[j-1]=new Matrix4().toArray();}):null;
    results[r.left]={noMirror,frozen,fixedTranslation,bypass};
  }
  return results;
}

// Apply a world translation upstream once, then recompute and replay the
// resulting world keys. An unchanged recording cannot follow this shift.
export async function transfer(source,reference) {
  verify(source);
  const shifted=source.parents.map((parent,i)=>{
    const v=parent.slice();
    v[12]+=.01;
    return solve(v,source.factors[i]);
  });
  const played=await sample(source.clock,shifted);
  const results={};
  for (const [j,r] of links.entries()) {
    let maxErrorMm=0,minReplayGapMm=Infinity,maxReplayGapMm=0;
    for (const [i,{pose,world}] of played.entries()) {
      need(samePose(pose,source.samples[i].pose) && samePose(pose,reference[i].pose),'shift-clock');
      const a=world[j], b=source.samples[i].world[j], c=reference[i].world[j];
      need(a.every((v,n)=>n===12 || v===b[n]),'shift-other-column');
      maxErrorMm=Math.max(maxErrorMm,Math.abs((a[12]-b[12])*1000-10));
      const gap=1000*Math.hypot(a[12]-c[12],a[13]-c[13],a[14]-c[14]);
      minReplayGapMm=Math.min(minReplayGapMm,gap);
      maxReplayGapMm=Math.max(maxReplayGapMm,gap);
    }
    need(maxErrorMm<1e-9 && minReplayGapMm>9.999999 && maxReplayGapMm<10.000001,'replay-bypass');
    results[r.left]={count:played.length,shiftMm:10,maxErrorMm,minReplayGapMm,maxReplayGapMm};
  }
  return results;
}
