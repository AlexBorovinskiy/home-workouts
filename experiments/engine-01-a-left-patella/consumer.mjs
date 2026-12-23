// Single isolated output. The consumer owns its pose object, never a
// recorded mesh. Keys and held poses use only the issued 40 and its factor.
import {Matrix4,Mesh} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {verify,track} from './source.mjs';
import {player,same,sameHit,sweep} from './timeline.mjs';

export function consumer(source,template=null) {
  verify(source);
  need(!template || (template.isMesh && template.name==='patella-l' &&
    template.geometry.userData.localReflectionZ===true),'patella-view');
  const view=template?new Mesh(template.geometry,template.material):{matrix:new Matrix4()};
  view.name='patella-l';
  view.matrixAutoUpdate=false;
  const work=view.matrix;
  let revision=0, last;
  const data=new Proxy(work.elements,{
    set(a,key,value){revision++;return Reflect.set(a,key,value);},
    defineProperty(a,key,desc){revision++;return Reflect.defineProperty(a,key,desc);},
    deleteProperty(a,key){revision++;return Reflect.deleteProperty(a,key);}
  });
  work.elements=data;
  const sample=player(source.clock,source.keys);
  function confirm(result) {
    need(last && last.result===result,'stale-event');
    need(view.name==='patella-l' && view.matrix===work && work.elements===data &&
      revision===last.revision && same(data,result.world),'second-writer');
    if (template) need(view!==template && view.geometry===template.geometry &&
      view.matrix!==template.matrix && view.matrixWorld!==template.matrixWorld &&
      view.parent===null && view.matrix.equals(view.matrixWorld),'detached-view');
  }
  function seek(t) {
    need(arguments.length===1,'one-time');
    const reference=sample(t), {hit}=reference;
    const i=hit.index;
    let placement=reference.world;
    if (!hit.u) {
      const parent=source.drive.frames[i].matrices[3];
      const child=source.advance(i,source.clock[i].t,40,parent,source.locals[i]);
      placement=source.consume(i,41,parent,child);
    }
    const before=revision;
    work.fromArray(placement);
    if (template) view.updateMatrixWorld(true);
    need(revision===before+16 && same(work.elements,reference.world),'consumer-pose');
    const result=Object.freeze({hit,world:Object.freeze(work.toArray())});
    last={result,revision};
    confirm(result);
    return result;
  }
  return Object.freeze({seek,confirm,view});
}

export function checkView(source,template) {
  const actor=consumer(source,template);
  const measured=sweep(source.clock,t=>actor.seek(t));
  need(measured.every((r,i)=>sameHit(r.hit,source.samples[i].hit) &&
    same(r.world,source.samples[i].world)),'view-forecast');
  need(track(measured.slice(0,571).map(r=>r.world))===source.report.keysSha256 &&
    track(measured.slice(571).map(r=>r.world))===source.report.samplesSha256,'view-digest');
  return Object.freeze({slot:41,orders:3,seeks:3447,sameForecast:true});
}
