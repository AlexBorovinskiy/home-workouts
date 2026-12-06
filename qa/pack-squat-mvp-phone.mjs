import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, stat, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {gzipSync} from 'node:zlib';

const [input, output, fflateFolder, mediaBase] = process.argv.slice(2);
assert(input && output && fflateFolder, 'Pass the reduced player, the publication folder and the fflate npm package folder');
const mediaUrl = mediaBase ? new URL(mediaBase) : undefined;
if (mediaUrl) assert(mediaUrl.protocol === 'https:' && mediaUrl.pathname.endsWith('/'), 'Use an HTTPS directory for video delivery');
function clipHref(view) {
  const file = `squat-r5-${view}.mp4`;
  return mediaUrl ? new URL(file, mediaUrl).href.replaceAll('&', '&amp;') : file;
}
await mkdir(output, {recursive: true});

const read = file => readFile(join(input, file));
const write = (file, value) => writeFile(join(output, file), value);
const sha256 = value => createHash('sha256').update(value).digest('hex');
const fromScript = (text, prefix, suffix) => {
  assert(text.startsWith(prefix) && text.trimEnd().endsWith(suffix));
  return text.trimEnd().slice(prefix.length, -suffix.length);
};
const motion = await read('replay-data.js');
const original = fromScript(motion.toString('utf8'), 'window.CT_REPLAY = ', ';');
const track = JSON.parse(original);
assert.equal(track.sourceCommit, 'cc7d6f65a1d58d902d168050c1b3f79180124bbf');
assert.equal(track.meshes.length, 160);
assert.equal(track.frames.length, 337);

const geometry = '[' + fromScript((await read('ct-geometry-phone.js')).toString('utf8'),
  'window.CT_REPLAY.geometry.push(', ');') + ']';
assert(JSON.parse(geometry).length > 100, 'The mobile geometry inventory is incomplete');
const parts = [
  ['phone-motion.js', 'CT_PHONE_MOTION', original],
  ['phone-geometry.js', 'CT_PHONE_GEOMETRY', geometry],
];
for (const [file, global, content] of parts) {
  await write(file, `window.${global} = '${gzipSync(content, {level: 9}).toString('base64')}';\n`);
}
const library = JSON.parse(await readFile(join(fflateFolder, 'package.json')));
assert.equal(library.name, 'fflate');
assert.equal(library.version, '0.8.2');
await Promise.all([
  copyFile(join(fflateFolder, 'umd/index.js'), join(output, 'fflate.js')),
  copyFile(join(fflateFolder, 'LICENSE'), join(output, 'FFLATE-MIT-LICENSE.txt')),
  ...['viewer.js', 'three-offline.js', 'THREE-MIT-LICENSE.txt'].map(file => copyFile(join(input, file), join(output, file))),
]);

const loader = `(() => {
  const decoder = new TextDecoder();
  function decompress(value) {
    const raw = atob(value);
    const bytes = Uint8Array.from(raw, character => character.charCodeAt(0));
    return JSON.parse(decoder.decode(fflate.gunzipSync(bytes)));
  }
  window.CT_REPLAY = decompress(window.CT_PHONE_MOTION);
  window.CT_REPLAY.geometry = decompress(window.CT_PHONE_GEOMETRY);
  delete window.CT_PHONE_MOTION;
  delete window.CT_PHONE_GEOMETRY;
})();\n`;
await write('phone-load.js', loader);
const originalHtml = (await read('index.html')).toString('utf8');
const assetTags = /[ \t]*<script defer src="replay-data\.js"><\/script>\r?\n[ \t]*<script defer src="ct-geometry-phone\.js"><\/script>/;
assert(assetTags.test(originalHtml), 'The reduced player asset tags changed');
const markup = originalHtml.match(/<h2>Ракурс<\/h2>\s*(<div class="views"[^>]*>[\s\S]*?<\/div>)/);
assert(markup && originalHtml.includes('<div class="timeline panel">'), 'Expected the view buttons and timeline');
const scripts = ['fflate.js', ...parts.map(([file]) => file), 'phone-load.js'];
const html = originalHtml.replace(assetTags, scripts.map(file => `<script defer src="${file}"></script>`).join('\n'))
  .replace(markup[0], '')
  .replace('<div class="timeline panel">', '<div class="timeline panel">\n' + markup[1])
  .replace('</style>', `.timeline .views{margin:0 0 .65rem}
  .phone-clips{display:flex;flex-wrap:wrap;gap:.45rem 1rem;margin-top:1rem}
  .phone-clips span{color:#c3cee2}.phone-clips a{color:#bfd2ff}
  </style>`)
  .replace('</main>', `<nav class="phone-clips" aria-label="Видео приседания">
    <span>Видео</span><a href="${clipHref('side')}">Сбоку</a><a href="${clipHref('front')}">Спереди</a>
    <a href="${clipHref('oblique')}">Три четверти</a>
  </nav>\n</main>`)
  .replace(/^[\t ]+$/gm, '');
await write('index.html', html);

const files = ['index.html', 'viewer.js', 'three-offline.js', ...scripts];
const kb = await Promise.all(files.map(async file => ({file, bytes: (await stat(join(output, file))).size})));
const result = {sourceCommit: track.sourceCommit, meshes: track.meshes.length, frames: track.frames.length,
  unmodifiedMotionSha256: sha256(motion), originalGeometrySha256: sha256(geometry),
  scriptAndPageBytes: kb.reduce((sum, row) => sum + row.bytes, 0), files: kb};
await write('phone-payload-report.json', JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify(result, null, 2));
