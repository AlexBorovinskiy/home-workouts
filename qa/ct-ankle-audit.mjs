import {ctAnkleRangeReport} from './ct-ankle-motion.mjs';
import {createVisualAnkleContactCheck} from './ct-visual-squat-contacts.mjs';
import {ankleAtlasFrame,captureCtAnkleAtlasMeshes} from './ct-ankle-atlas-capture.mjs';

const bones = ['TIBIA', 'FIBULA', 'TALUS', 'CALCANEUS'];
const pairs = bones.flatMap((name, i) => bones.slice(i+1).map(other => [name, other]));
const jointLabel = {ankle: 'Голеностопный', subtalar: 'Подтаранный'};
const sides = {r: 'Правая', l: 'Левая'};
const versions = {before: 'Шарнир', after: 'С поправками'};

function angles([low, high], step) {
  const grid = Array.from({length: Math.floor((high-low)/step)+1}, (_, i) => low+i*step);
  return [...new Set([...grid, low, 0, high])].sort((a,b)=>a-b);
}

function camera(side, view) {
  const sign = side === 'r' ? 1 : -1;
  return view === 'side' ? [.08,.10,sign] : [1,.16,.3*sign];
}

const error = (a,b) => Math.max(...a.elements.map((value,i)=>Math.abs(value-b.elements[i])));

export function ankleImageName(side, joint, view, version, index) {
  return ['ankle',side,joint,view,version,String(index).padStart(3,'0')].join('-')+'.jpg';
}

export async function auditCtAnkle({
  THREE, contexts, neutral, referenceSequence, makePose, world, collisionHit, depthLines, closeup, captureAtlas,
}) {
  const pictures = [], report = {referenceSequence, stepDeg:.25, sides:{}};
  const atlas = captureAtlas ? {
    version:1,
    referenceSequence,
    coordinates:"Metres; +X anterior, +Y superior, +Z right; column-major local-to-world",
    sides:{},
  } : null;
  const axisDeviation = (a,b) => Math.acos(Math.min(1,Math.max(-1,a.clone().normalize().dot(b.clone().normalize()))))*180/Math.PI;

  for (const side of Object.keys(sides)) {
    const c = contexts[side];
    const standingWorld = name => world(c.os.get(name), neutral);
    const getWorld = rig => name => world(c.os.get(name),rig);
    const contact = createVisualAnkleContactCheck({
      geometries:c.gs,
      points:name=>{
        const p=c.gs.get(name).getAttribute('position');
        const step=Math.ceil(p.count/1800);
        return Array.from({length:Math.ceil(p.count/step)},(_,i)=>new THREE.Vector3().fromBufferAttribute(p,i*step));
      },
      standingWorld, collisionHit,
    });
    const hitPairs = local => pairs.filter(([a,b])=>collisionHit(c.gs.get(a),c.gs.get(b),local(a),local(b)));
    const neutralHits = hitPairs(standingWorld).map(pair=>pair.join('–'));
    const footPitchDeg = Math.atan2(c.forward.y,Math.hypot(c.forward.x,c.forward.z))*180/Math.PI;
    const row = {
      talocrural:ctAnkleRangeReport(side),
      subtalar:{pivotM:c.k.center.toArray(),axis:c.k.axis.toArray(),supportDeg:[...c.extension.originalRange]},
      axisAngleDeg:axisDeviation(c.ax,c.k.axis),
      footPitchDeg, neutralHits,
      meshes:bones.map(name=>{
        const mesh=c.os.get(name),position=mesh.geometry.getAttribute('position');
        return {name,file:mesh.userData.file,triangles:position.count/3};
      }),
      motions:{},
    };
    report.sides[side]=row;
    if(atlas)atlas.sides[side]={
      axes:{ankle:{pivotM:row.talocrural.pivotM,axis:row.talocrural.calibratedAxis},
        subtalar:{pivotM:row.subtalar.pivotM,axis:row.subtalar.axis}},
      motions:{},
    };

    for (const joint of Object.keys(jointLabel)) {
      const sub = joint === 'subtalar', range = sub ? c.extension.originalRange : c.range;
      const pose = (a, version) => c.applyLower(makePose(),sub?0:a,sub?a:0,null,version==='after');
      const frames=[];
      const dense = angles(range,.25).map(angle=>{
        const before=pose(angle,'before'),after=pose(angle,'after');
        const unchanged = sub ? ['TIBIA','FIBULA','TALUS'] : ['TIBIA'];
        let independenceError = Math.max(...unchanged.map(name=>error(standingWorld(name),getWorld(after)(name))));
        if (!sub) {
          const calcnFromTalus = rig => rig.moves.get('talus_'+side).clone().invert().multiply(rig.moves.get('calcn_'+side));
          independenceError=Math.max(independenceError,error(calcnFromTalus(neutral),calcnFromTalus(after)));
        }
        if(atlas)frames.push({angle,matrices:ankleAtlasFrame(c,world,after)});
        return {angle,before:hitPairs(getWorld(before)).map(pair=>pair.join('–')),
          after:hitPairs(getWorld(after)).map(pair=>pair.join('–')),independenceError};
      });
      const zero=pose(0,'after');
      const neutralError=Math.max(...bones.map(name=>error(standingWorld(name),getWorld(zero)(name))));
      const rendered=[];
      for (const [i,angle] of (closeup?angles(range,4):[]).entries()) {
        const check=dense.find(sample=>sample.angle===angle);
        rendered.push(check);
        for (const version of Object.keys(versions)) {
          const rig=pose(angle,version), w=getWorld(rig);
          if (i===0 || i===Math.floor(angles(range,4).length/2) || i===angles(range,4).length-1) {
            const hotspots=hitPairs(w).map(([a,b])=>{
              const lines=depthLines(c.gs.get(a),c.gs.get(b),w(a).clone().invert().multiply(w(b)),w(a));
              const center=lines.segments.length?
                lines.segments.reduce((sum,p)=>sum.add(p),new THREE.Vector3()).multiplyScalar(1/lines.segments.length).toArray():null;
              return {pair:a+'–'+b,triangles:lines.hits,centerM:center};
            });
            check[version+'Contacts']={...contact(w),hotspots};
          }
          const point=(sub?c.k.center:c.ac).clone().add(new THREE.Vector3(.025,.053,0));
          for (const view of ['side','front']) {
            pictures.push(await closeup(rig,point,{
              side:side.toUpperCase(),view:camera(side,view),filename:ankleImageName(side,joint,view,version,i),
              caption:sides[side]+' · '+jointLabel[joint]+' · '+angle+'° · '+versions[version],
            }));
          }
        }
        if (i%3===0) await new Promise(resolve=>setTimeout(resolve,0));
      }
      row.motions[joint]={
        range, sampleCount:dense.length, neutralError,
        maxIndependenceError:Math.max(...dense.map(item=>item.independenceError)),
        beforeHitFrames:dense.filter(item=>item.before.length).length,
        afterHitFrames:dense.filter(item=>item.after.length).length,
        dense, rendered,
      };
      if(atlas)atlas.sides[side].motions[joint]={
        range:[...range],
        frames:frames.map((frame,index)=>({...frame,intersections:dense[index].after})),
      };
    }
  }
  if(atlas){
    const nativeMeshes=await captureCtAnkleAtlasMeshes(contexts);
    for(const [side,meshes] of Object.entries(nativeMeshes))atlas.sides[side].meshes=meshes;
  }
  return {ctAnkle:report,pictures,...(atlas?{atlas}:{})};
}
