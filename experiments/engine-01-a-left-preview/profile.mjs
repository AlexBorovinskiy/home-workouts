import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest,digest} from '../engine-01-a-offline-player/archive.mjs';
import {weldSolver} from '../engine-01-a-offline-player/weld.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {fixed,mul,need} from '../engine-01-a-left-hip/basis.mjs';
import {calculate,hashRows,queries,slots} from './chain-view.mjs';

export const pins = Object.freeze({
  chain:'ad2ca23be6182828a84dc56408d31eafac79b174',
  report:'a5a01b80aa380743f9b8c4dbc4f7d8a20de852a886715125bb08e36d7b8366fe',
  source:'ae36661f5f94fc11c7a230f39c9a29539089a5323a8b2a5ce77fdb81ac551326',
  fields:'0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef',
  clock:'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3',
  keys:'09d907b04d28ce028f4d91026d368bfa768cf2d6f4df311511bb72955f27ce62',
  samples:'f2e2aa449bfa277d06c29a833fa029d352cb28ea7a9385b0b9ec7568660a7a16',
  drive:'a3fe5746e3c12bb54064949a31cc00021b290155294716f740250a41c95b28af'
});
export const header = 'engine-01/left-preview/1 '+pins.chain+' '+pins.report+'\n';
const clockEnd = header.length + 43112;
const commands = 3*16+3, localStart=commands+571*5;
export const size = clockEnd + (localStart+571*2*16)*8;
const issued = new WeakSet();

export function checkProfile(value) {
  need(issued.has(value),'profile-required');
}

// Both digest gates precede enabling the local archive chooser.
// The projection stores one source reference and relative commands, no five world tracks.
export async function projectProfile(bytes) {
  need(arguments.length===1 && bytes instanceof Uint8Array && bytes.length===size,'profile-size');
  const raw = new Uint8Array(bytes);
  need(await digest(raw)===pins.drive,'profile-identity');
  const decode = a=>new TextDecoder('utf-8',{fatal:true}).decode(a);
  need(decode(raw.subarray(0,header.length))===header &&
    new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'profile-format');
  const clock = JSON.parse(decode(raw.subarray(header.length,clockEnd)));
  need(await clockDigest(clock)===pins.clock,'profile-clock');
  const v = new Float64Array(raw.slice(clockEnd).buffer);
  need(v.every(Number.isFinite),'profile-finite');
  const block = i=>Array.from(v.subarray(i,i+16));
  const matrix = a=>new T.Matrix4().fromArray(a);
  const weld = await weldSolver();
  const reference=matrix(block(0)), H=matrix(block(16)), D=fixed(matrix(block(32)));
  const shift=(x,y,z)=>new T.Matrix4().makeTranslation(x,y,z);
  const fromMid=shift(-v[48],-v[49],-v[50]);
  const base = mul(weld(reference).world,H);
  const result = await calculate(clock,base,D,i=>{
    const k=commands+5*i, c=v[k+3], s=v[k+4];
    const rotation=new T.Matrix4().set(c,-s,0,0, s,c,0,0, 0,0,1,0, 0,0,0,1);
    const {anchor,world}=weld(mul(shift(v[k],v[k+1],v[k+2]),rotation,fromMid,reference));
    return {anchor:fixed(anchor),pelvis:mul(world,H),hip:matrix(block(localStart+16*i)),
      knee:block(localStart+16*(571+i))};
  });
  need(result.clock===pins.clock && result.keys===pins.keys,'profile-prediction');
  const targets = slots.map(()=>({matrix:new T.Matrix4()}));
  const player = worldPlayback(T,targets,result.frames);
  const samples = await hashRows(queries(clock).slice(571).map(t=>{
    const hit=player.seek(t);
    need(hit.time===t && hit.held===(t>=2 && t<=2.5),'sample-time');
    return targets.map(o=>o.matrix.toArray());
  }));
  need(samples===pins.samples,'profile-playback');
  const out = Object.freeze({...result,samples,kind:'seek2',sha:pins.drive});
  issued.add(out);
  return out;
}
