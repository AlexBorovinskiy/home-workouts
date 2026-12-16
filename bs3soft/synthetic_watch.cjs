// Node-only, fabricated DOM events and scalar poses. No Chrome, WebGL, ZIP or real clock.
'use strict';
const fs = require('node:fs'), vm = require('node:vm');
const {mode, action, edges, times, fault, watch} = JSON.parse(fs.readFileSync(0, 'utf8'));
const [left, enter, leave, right] = edges;
const el = () => ({
  listeners: {}, addEventListener(k,f) { (this.listeners[k] ??= []).push(f); },
  removeEventListener(k,f) { this.listeners[k] = this.listeners[k].filter(x => x !== f); },
  fire(k,e) { for (const fn of this.listeners[k] || []) fn(e); },
  getBoundingClientRect: () => ({width:20, height:20, left:0, top:0, right:20, bottom:20})
});
const nodes = Object.fromEntries(['ab-a','ab-b','ab-values','ab-lock','play','bottom','counter','canvas']
  .map(id => [id,el()]));
const document = {...el(),getElementById:id=>nodes[id],querySelector:()=>nodes.canvas};
nodes['ab-a'].getAttribute = () => String(mode === 'A');
nodes['ab-b'].getAttribute = () => String(mode === 'B');
nodes['ab-values'].textContent = mode + ' · 0.000000 с';
class MutationObserver {
  constructor(fn) { this.cb = () => fn([{}]); }
  observe(node) { this.node = node; node.changed = this.cb; }
  disconnect() { this.node.changed = null; }
}
const pose = x => Array.from({length:160}, () => [x]);
const frames = times.map((t,i) => {
  const d = i === 240 ? 2 : i === 239 || i === 241 ? 1 : 0;
  return {t, matrices:pose(d), pelvisDropMm:d};
});
frames[240].holdUntil = leave;
let state = {index:0, playbackTime:0, playing:false, matrices:pose(0), depthMm:0};
let wall = 0, frame;
const marks = [], rows = [];
const context = vm.createContext({
  document, window:{CT_REPLAY:{frames}}, innerWidth:480, innerHeight:480, MutationObserver,
  console:{log:msg=>rows.push([wall,JSON.parse(msg.slice('pose-play '.length))])},
  getCtReplayState:()=>state, requestAnimationFrame:f=>{frame=f;return 1;},
  cancelAnimationFrame:()=>{},setInterval:()=>1,clearInterval:()=>{},
  performance:{now:()=>wall, mark:name=>marks.push({name,startTime:wall}),
               getEntriesByName:n=>marks.filter(m=>m.name===n)}
});
const panel = vm.runInContext(fs.readFileSync(__dirname+'/ab_watch.js','utf8'),context)({mode,action,edges});
const stop = vm.runInContext(watch,context)(action);
const ready = panel(false);
const target = nodes[action], click = {type:'click',target,isTrusted:true};
document.fire('click',click);
target.fire('click',click);
if (action === 'play') { target.textContent = 'Пауза'; target.changed(); }
const seq = action === 'bottom' ? [2] : fault === 'skip' ? [left,right,4.5] :
  [left,(left+enter)/2,2,2.2,2.5,(leave+right)/2,right,4.5];
for (const t of seq) {
  wall = action === 'play' ? Math.round(t*1000)+5 : 4;
  const hold = t >= enter && t <= leave;
  const i = t === 4.5 ? 480 : t >= right ? 241 : t >= enter ? 240 : 239;
  const u = hold || i > 240 ? 0 : i === 239 ? (t-left)/(enter-left) : (t-leave)/(right-leave);
  // The fixture samples only endpoints and midpoints. No copy of the cubic.
  const a = u === 0 ? 0 : mode === 'A' ? u : i === 239 ? 0.6250000000000016 : 0.375;
  const d = i === 480 ? 0 : i === 239 ? 1+a : i === 241 ? 1 : 2-a;
  let text = mode + ' · ' + t.toFixed(6) + ' с';
  if (hold) text += ' · удержание';
  else if (i < 241) text += (i===239 ? ' · вход' : ' · выход') +
     ' · u ' + u.toFixed(6) + ' · α ' + a.toFixed(6);
  const show = i !== state.index || d !== state.depthMm;
  state = {index:i, playbackTime:t, playing:t<4.5 && action==='play', matrices:pose(d),
           depthMm:d, drawCalls:1, triangles:1};
  if (fault==='lock') nodes['ab-lock'].checked = true;
  if (fault==='mode') nodes['ab-b'].getAttribute = () => 'false';
  if (fault==='phase') text = text.replace('0.625000','0.500000');
  if (fault==='pose' && t===2.2) state.matrices = pose(1.9);
  if (fault==='depth' && i===239 && a>0) state.depthMm = 1.5;
  if (fault==='hold' && t===2.5) text = text.replace('удержание','выход');
  if (fault==='interfere') document.fire('input',{type:'input',target:nodes['ab-lock']});
  nodes['ab-values'].textContent = text;
  if (show) nodes.counter.changed();
  nodes['ab-values'].changed();
  if (t===4.5) { target.textContent = 'Воспроизвести'; target.changed(); }
  frame(wall);
}
wall = 10000;
frame(wall);
stop();
process.stdout.write(JSON.stringify({ready,rows,panel:panel(true)}));
