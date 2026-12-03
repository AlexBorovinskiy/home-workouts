import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {Matrix4} from '../opensim-lab/vendor/three-anatomy.mjs';

const names=['TIBIA','FIBULA','TALUS','CALCANEUS'];
const sides=['r','l'];
const joints=['ankle','subtalar'];
const hash=value=>createHash('sha256').update(value).digest('hex');
const close=(a,b)=>a.every((value,i)=>Math.abs(value-b[i])<1e-8);
const readJson=async file=>JSON.parse(await readFile(file,'utf8'));

const [folder,oldReportPath,standingPath,bundlePath]=process.argv.slice(2);
assert(folder&&oldReportPath&&standingPath&&bundlePath,'Pass atlas folder, pinned ankle report, pinned stance summary and JavaScript bundle');
const [atlas,report,oldReport,standing,script,template]=await Promise.all([
  readJson(join(folder,'ct-ankle-atlas-data.json')),readJson(join(folder,'ct-ankle.json')),
  readJson(oldReportPath),readJson(standingPath),readFile(bundlePath,'utf8'),
  readFile(new URL('./ct-ankle-atlas.html',import.meta.url),'utf8'),
]);
assert.equal(atlas.version,1);
assert.equal(atlas.referenceSequence,oldReport.referenceSequence);
assert.equal(report.stepDeg,.25);
assert.equal(standing.selected,'vhm-donor-median-nominal-12');
atlas.stepDeg=report.stepDeg;
atlas.standing={source:'98ad7a6740a0426716cf8b7e65f95a59229377c3',ankleDeg:{},reserveDeg:{}};

for (const side of sides) {
  const row=atlas.sides[side];
  const old=oldReport.sides[side];
  const current=report.sides[side];
  assert.deepEqual(row.meshes.map(mesh=>mesh.name),names);
  assert.deepEqual(row.axes.ankle,{pivotM:old.talocrural.pivotM,axis:old.talocrural.calibratedAxis});
  assert.deepEqual(row.axes.subtalar,{pivotM:old.subtalar.pivotM,axis:old.subtalar.axis});
  atlas.standing.reserveDeg[side]=standing.comparison.jointGates[side].ankleReserveDeg;
  assert.equal(atlas.standing.reserveDeg[side],2);
  atlas.standing.ankleDeg[side]=old.talocrural.supportedAngleDeg[1]-atlas.standing.reserveDeg[side];
  for (const [i,mesh] of row.meshes.entries()) {
    const source=old.meshes[i];
    assert.equal(mesh.id,source.file);
    assert.equal(mesh.triangles,source.triangles);
    const bytes=Buffer.from(mesh.positionsF32LE,'base64');
    assert.equal(bytes.length,mesh.triangles*3*3*4);
    assert.equal(hash(bytes),mesh.positionsSha256);
    for(let i=0;i<bytes.length;i+=4)assert(Number.isFinite(bytes.readFloatLE(i)),'Nonfinite CT mesh '+mesh.id);
  }
  for(const joint of joints) {
    const motion=row.motions[joint];
    const audited=current.motions[joint];
    const previous=old.motions[joint];
    assert.deepEqual(motion.range,previous.range);
    assert.equal(motion.frames.length,previous.sampleCount);
    assert.equal(audited.beforeHitFrames,previous.beforeHitFrames);
    assert.equal(audited.afterHitFrames,0);
    motion.hingeHitFrames=audited.beforeHitFrames;
    const zero=motion.frames.find(frame=>frame.angle===0);
    assert(zero,'Missing donor zero');
    const calcaneusFromTalus=matrices=>new Matrix4().fromArray(matrices[2]).invert()
      .multiply(new Matrix4().fromArray(matrices[3])).toArray();
    const relative=calcaneusFromTalus(zero.matrices);
    for(const [i,frame] of motion.frames.entries()) {
      const expected=previous.dense[i];
      assert.equal(frame.angle,expected.angle);
      assert.deepEqual(frame.intersections,expected.after);
      assert.deepEqual(audited.dense[i].before,expected.before);
      assert.equal(frame.matrices.length,names.length);
      for(const matrix of frame.matrices) {
        assert.equal(matrix.length,16);
        assert(matrix.every(Number.isFinite));
        assert(close([matrix[3],matrix[7],matrix[11],matrix[15]],[0,0,0,1]));
        assert(Math.abs(new Matrix4().fromArray(matrix).determinant()-1)<1e-8,'Nonrigid CT matrix');
      }
      const fixed=joint==='ankle'?[0]:[0,1,2];
      for(const bone of fixed)assert(close(frame.matrices[bone],zero.matrices[bone]),'Independent parent moved '+side+' '+joint);
      if(joint==='ankle')assert(close(calcaneusFromTalus(frame.matrices),relative),'Subtalar angle changed during isolated ankle motion');
    }
    const distal=joint==='ankle'?2:3;
    assert(!close(motion.frames[0].matrices[distal],motion.frames.at(-1).matrices[distal]),'Distal bone did not move');
  }
  assert(row.motions.ankle.frames.find(frame=>frame.angle===0).matrices.every((matrix,i)=>
    close(matrix,row.motions.subtalar.frames.find(frame=>frame.angle===0).matrices[i])));
}

const data=JSON.stringify(atlas).replaceAll('<','\\u003c');
const html=template.replace('<!--ATLAS_JSON-->',()=>data)
  .replace('<!--ATLAS_SCRIPT-->',()=>script.replaceAll('</script','<\\/script'));
await writeFile(join(folder,'ct-ankle-atlas.html'),html);
for(const row of Object.values(atlas.sides))for(const mesh of row.meshes)delete mesh.positionsF32LE;
await writeFile(join(folder,'ct-ankle-atlas-track.json'),JSON.stringify(atlas,null,2));
const source={
  sourceCommit:process.env.GITHUB_SHA ?? null,
  workflowRun:process.env.GITHUB_RUN_ID ? 'https://github.com/'+process.env.GITHUB_REPOSITORY+'/actions/runs/'+process.env.GITHUB_RUN_ID : null,
  frozenAnkleReport:{previewCommit:'7b956e408c9ce01cf30112cc9e72bc20fc07a2c7',sha256:hash(await readFile(oldReportPath))},
  donorStance:{previewCommit:atlas.standing.source,sha256:hash(await readFile(standingPath))},
  ctReportSha256:hash(await readFile(join(folder,'ct-ankle.json'))),
  trackSha256:hash(await readFile(join(folder,'ct-ankle-atlas-track.json'))),
  htmlSha256:hash(html),
  nativeMeshes:Object.values(atlas.sides).flatMap(({meshes})=>meshes.map(({id,triangles,positionsSha256})=>({id,triangles,positionsSha256}))),
};
await writeFile(join(folder,'source.json'),JSON.stringify(source,null,2));
console.log('Verified exact mesh buffers, 532 reference poses and isolated transforms.');
