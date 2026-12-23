// A world-key calculation, followed by the existing world sampler. No
// interpolated delta and no file/credential acceptance in this module.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {queries} from '../engine-01-a-upper-integration/times.mjs';
import {newHash,hashRow,sha} from '../engine-01-a-upper-integration/profile.mjs';
import {checkBank,seal} from '../engine-01-a-par-body/bank.mjs';
import {all,freeze,matrixCheck,need} from '../engine-01-a-par-body/contract.mjs';

function playback(keys) {
  const objects=all.map(()=>({matrix:new T.Matrix4()}));
  const player=worldPlayback(T,objects,keys);
  need(player.end===4.5 && player.bottom===285,'schedule');
  return {player,row:objects.map(o=>o.matrix.elements)};
}

export function forecast(bank,{base,keys}) {
  checkBank(bank);
  const a=playback(bank.frames), b=playback(keys), times=queries(bank.frames);
  const reference=newHash(), result=newHash(), bottom=newHash();
  const values=new Float64Array(571*160*16);
  const same=(p,q)=>p.every((x,j)=>Object.is(x,q[j]));
  let pos=0,held=0,keySha256;
  need(keys.length===571 && times.length===1149 && new Set(times).size===1149,'times');
  for (const [q,t] of times.entries()) {
    const left=a.player.seek(t), hit=b.player.seek(t);
    need(['index','time','depth','u','held'].every(k=>Object.is(left[k],hit[k])) &&
      hit.time===t && hit.held===(t>=2 && t<=2.5) &&
      (!hit.held || hit.index===285 && hit.u===0),'sample-clock');
    if (hit.held) held++;
    need(base.bottom.every(k=>same(a.row[k],b.row[k])),'protected-sample');
    for (const k of all) {
      matrixCheck(b.row[k]);
      if (q<571) {
        need(hit.index===q && hit.u===0 && same(b.row[k],keys[q].matrices[k]),'key-sample');
        values.set(b.row[k],pos);
        pos+=16;
      }
    }
    hashRow(reference,a.row);
    hashRow(result,b.row);
    hashRow(bottom,base.bottom.map(k=>b.row[k]));
    if (q===570) keySha256=result.copy().digest('hex');
  }
  const cells=Buffer.from(values.buffer),lowerSha256=bottom.digest('hex');
  need(held===6 && reference.digest('hex')===seal.forecastSha256,'baseline-forecast');
  // Exact raw 45-role order from 0dfe5dee. Do not normalize signed zeros.
  need(lowerSha256==='bd0329c792ed0426222eab5ce0871c4c86e19a2fa180ba8584ac87ed00f79304',
    'protected-hash');
  need(pos===values.length && sha(cells)===keySha256,'storage');
  const sums=freeze({keySha256,forecastSha256:result.digest('hex'),lowerSha256});
  return {cells,sums};
}
