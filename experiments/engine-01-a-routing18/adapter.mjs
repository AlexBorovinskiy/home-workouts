// Test-only consumer between the 160-slot par-A feed and world interpolation.
// Uses the producer's descriptor map verbatim. Never opens A/B recordings.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {applyWorldKey} from './world-key.mjs';
import {freeze,need} from '../engine-01-a-par-body/contract.mjs';
import {checkSource} from './source.mjs';
import {checkSignal} from './signals.mjs';

export function routeKey(base,signal,i) {
  checkSource(base);
  checkSignal(signal);
  return applyWorldKey(base,base.keys[i],signal.at(i));
}

export function laboratory(base,signal) {
  need(arguments.length===2,'lab-inputs');
  checkSource(base);
  checkSignal(signal);
  // Materialize once. No correction operation exists in seek(). No bank
  // credential is issued to this separate diagnostic output.
  const keys=freeze(base.keys.map((_,i)=>routeKey(base,signal,i)));
  const objects=base.columns.map(()=>{
    const o=new T.Object3D();
    o.matrixAutoUpdate=false;
    return o;
  });
  const player=worldPlayback(T,objects,keys);
  return freeze({kind:'synthetic-routing-result/1',keys,seek(t) {
    need(arguments.length===1 && Number.isFinite(t) && t>=0 && t<=player.end,'lab-time');
    const hit=player.seek(t);
    const world=objects.map(o=>{
      o.updateMatrixWorld(true);
      return freeze(o.matrixWorld.toArray());
    });
    return freeze({hit:freeze(hit),world:freeze(world)});
  }});
}
