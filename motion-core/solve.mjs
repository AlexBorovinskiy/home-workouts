import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, mkdtemp, readFile, readdir, rename, rm, writeFile} from 'node:fs/promises';
import {basename, dirname, join, resolve} from 'node:path';
import {bindCtLumbar, lumbarMechanism, sampledMechanism, solveSampledExercise, solveLumbarExercise} from './ct-lumbar.mjs';

if (process.argv[2] === '--calf-v2') {
  const {runCalf} = await import('./calf-v2.mjs');
  await runCalf(process.argv.slice(3));
} else if (process.argv[2] === '--v5d') {
  const {runProbe} = await import('./v5d-probe.mjs');
  await runProbe(process.argv.slice(3));
} else {
  const [neutralPath, registrationPath, exercisePath, assetPlayer, outputPath] = process.argv.slice(2);
  assert(outputPath, 'Usage: node motion-core/solve.mjs NEUTRAL REGISTRATION EXERCISE ASSET_PLAYER OUTPUT');
  const output = resolve(outputPath);
  const sha = bytes => createHash('sha256').update(bytes).digest('hex');
  const topologyUrl = new URL('../unified-rig/topology.json', import.meta.url);
  const [neutralBytes, registrationBytes, exerciseBytes, topologyBytes] = await Promise.all(
    [neutralPath, registrationPath, exercisePath, topologyUrl].map(path => readFile(path)));
  const [neutral, registration, exercise, topology] = [neutralBytes, registrationBytes, exerciseBytes, topologyBytes]
    .map(bytes => JSON.parse(bytes));
  const model = bindCtLumbar(neutral, registration, topology);
  const sampled = exercise.mechanism === sampledMechanism;
  const solved = sampled ? solveSampledExercise(model, exercise) : solveLumbarExercise(model, exercise);
  const report = {schema: 'motion-core/run-v1', status: solved.status, mechanism: sampled ? {id: sampledMechanism} : lumbarMechanism,
    neutral: {schema: neutral.schema, sha256: sha(neutralBytes)}, registrationSha256: sha(registrationBytes),
    exerciseSha256: sha(exerciseBytes), topologySha256: sha(topologyBytes)};

  const prefix = 'window.CT_REPLAY = ';
  const isShard = file => /^ct-geometry-\d+\.js$/.test(file);
  const title = 'Сгибание поясничной цепи';
  function demoHtml(html) {
    return html.replaceAll('Приседание · КТ-скелет v5d r5', title)
      .replace('Расчётное движение всего скелета. Таз и корпус синхронизированы с симметричной моделью ног.',
        'Модель сгибает поясницу в пяти сочленениях. Таз и стопы сохраняют опорную позу.')
      .replace('Воспроизведение приседания', 'Воспроизведение движения')
      .replace('Нижняя точка</button>', 'Максимальное сгибание</button>')
      .replace(/<div>(<dt>.*?<\/dt><dd id="(?:depth|knee|trunk|pelvis)">)/g, '<div style="display:none">$1');
  }
  function demoViewer(viewer) {
    const peak = 'const bottomIndex = frames.reduce((best, row, i) => row.pelvisDropMm > frames[best].pelvisDropMm ? i : best, 0);';
    const labels = "['Исходная стойка', 'Спуск', 'Нижняя точка', 'Подъём', 'Возврат в стойку']";
    assert(viewer.includes(peak) && viewer.includes(labels), 'Unsupported player revision');
    return viewer.replace(peak, 'const bottomIndex = data.engineDemo.peakIndex;')
      .replace(labels, "['Исходная стойка', 'Сгибание', 'Максимальное сгибание', 'Разгибание', 'Возврат в стойку']")
      .replace('Трёхмерная КТ-модель приседания', 'Трёхмерная КТ-модель сгибания поясницы');
  }

  async function exportPlayer(directory) {
    const [script, html, viewer, files] = await Promise.all([
      readFile(join(assetPlayer, 'replay-data.js'), 'utf8'), readFile(join(assetPlayer, 'index.html'), 'utf8'),
      readFile(join(assetPlayer, 'viewer.js'), 'utf8'), readdir(assetPlayer),
    ]);
    assert(script.startsWith(prefix) && script.endsWith(';\n'));
    const assetMetadata = JSON.parse(script.slice(prefix.length, -2));
    const byId = new Map(assetMetadata.meshes.map(mesh => [mesh.id, mesh]));
    const meshes = neutral.meshes.map(({id, geometry, mirrorZ, group}) => {
      assert.deepEqual({id, geometry, mirrorZ, group}, byId.get(id), `Incompatible CT geometry metadata: ${id}`);
      return {id, geometry, mirrorZ, group};
    });
    assert.equal(meshes.length, byId.size);
    const frames = solved.frames.map(frame => ({t: frame.t, holdUntil: frame.holdUntil,
      matrices: meshes.map(mesh => frame.world.get(mesh.id).toArray()), pelvisDropMm: 0, kneeFlexDeg: 0,
      pelvisPitchDeg: 0, trunkDeg: frame.flexionDeg, lumbarFlexDeg: frame.flexionDeg}));
    assert.deepEqual(frames[0].matrices, frames.at(-1).matrices);
    const replay = prefix + JSON.stringify({schema: assetMetadata.schema, modelRevision: assetMetadata.modelRevision,
      geometry: [], meshes, frames, floorY: neutral.floorY, engineDemo: {peakIndex: solved.peakIndex}}) + ';\n';
    const shards = files.filter(isShard).sort();
    assert(shards.length && shards.every(file => html.includes(file)));
    const geometryShas = await Promise.all(shards.map(file => readFile(join(assetPlayer, file)).then(sha)));
    report.assets = {inventoryReplaySha256: sha(script), geometryShards: Object.fromEntries(shards.map((file, i) => [file, geometryShas[i]]))};
    report.replaySha256 = sha(replay);
    report.frames = frames.length;
    report.durationSeconds = frames.at(-1).t;
    report.peakFlexionDeg = solved.frames[solved.peakIndex].flexionDeg;
    report.maxPivotResidualMm = Math.max(...solved.frames.map(frame => frame.maxPivotResidualMm));
    report.maxSupportResidualMm = Math.max(...solved.frames.map(frame => frame.maxSupportResidualMm));
    report.supports = solved.supports;
    await Promise.all([
      ...[...shards, 'three-offline.js', 'THREE-MIT-LICENSE.txt'].map(file => copyFile(join(assetPlayer, file), join(directory, file))),
      writeFile(join(directory, 'index.html'), demoHtml(html)), writeFile(join(directory, 'viewer.js'), demoViewer(viewer)),
      writeFile(join(directory, 'replay-data.js'), replay),
    ]);
  }

  await mkdir(dirname(output), {recursive: true});
  const staging = await mkdtemp(join(dirname(output), `.${basename(output)}-`));
  try {
    if (solved.status === 'solved' && sampled) {
      const links = [...model.rig.byId.keys()];
      const frames = solved.frames.map(({t, world}) => ({t, matrices: links.map(id => world.get(id).toArray())}));
      const json = JSON.stringify({schema: 'motion-core/world-samples-v1', links, frames});
      await writeFile(join(staging, 'world-samples.json'), json);
      Object.assign(report, {frames: frames.length, durationSeconds: frames.at(-1).t, worldSamplesSha256: sha(json),
        maxSupportResidualMm: Math.max(...solved.frames.map(frame => frame.maxSupportResidualMm))});
    } else if (solved.status === 'solved') await exportPlayer(staging);
    else Object.assign(report, {timeS: solved.timeS, violations: solved.violations});
    await writeFile(join(staging, 'run-report.json'), JSON.stringify(report, null, 2) + '\n');
    await rename(staging, output);
  } finally {
    await rm(staging, {recursive: true, force: true});
  }
  console.log(JSON.stringify(report, null, 2));
  if (solved.status === 'infeasible') process.exitCode = 2;
}
