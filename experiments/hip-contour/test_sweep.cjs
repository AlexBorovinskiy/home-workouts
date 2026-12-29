'use strict';
// node test_sweep.cjs. Self-contained geometric control data only.
const {trace,relief} = require('./hip.cjs');
const {sections,sweepSections,sweep} = require('./sweep.cjs');
let checks = 0, maxError = 0;
function check(v, msg = 'check failed') { if (!v) throw Error(msg + ' #' + checks); checks++; }
function close(a,b) {
  check(Number.isFinite(a) && Number.isFinite(b) && Math.abs(a-b) < 1e-8, a+' vs '+b);
  maxError = Math.max(maxError,Math.abs(a-b));
}
function throws(f) { let caught = false; try { f(); } catch { caught = true; } check(caught); }
const opts = {side:'L',low:-1,count:3,radius:1};
const base = [[[100,0]],[[95,0]],[[100,0]]];
const t = Math.tan(2.5*Math.PI/180);
const alt = [[[100,0]],[[94.6-10*t,10],[94.6+10*t,-10]],[[100,0]]];
const res = sweepSections(base,alt,opts);
const missed = res.notch.peak.high;
close(missed.yaw,2.5);
close(missed.change,.4*Math.cos(2.5*Math.PI/180));
let coarse = -Infinity;
for (let yaw = -35; yaw <= 35; yaw += 5) {
  const u = Math.tan(yaw*Math.PI/180);
  const c = 1/Math.hypot(u,1);
  const depth = a => Math.max(0,100-Math.max(...a[1].map(([x,z]) => x+z*u)))*c;
  coarse = Math.max(coarse,depth(alt)-depth(base));
}
check(coarse < -.03 && missed.change > .39, 'hidden maximum');

// No kink here. A genuine interior stationary point wins over both endpoints.
const line = (x,z) => Array.from({length:3}, () => [[x,z]]);
const stationary = sweepSections(line(50,5),line(51,5.2),opts).width.peak.high;
close(stationary.yaw,Math.atan(.2)*180/Math.PI);
close(stationary.change,Math.hypot(1,.2));
const clipped = sweepSections(line(50,5),line(51,5.2),{...opts,yaw:[-22,-7]});
close(clipped.width.peak.high.yaw,-7);

// The largest notch improves. A new smaller notch at a different height is worse locally.
const A = [20,10,20,20,20,20,20].map(x => [[x,0]]);
const B = [20,13,20,20,20,14,20].map(x => [[x,0]]);
const o7 = {...opts,count:7};
const shift = sweepSections(A,B,o7);
close(shift.notch.peak.low.change,-3);
check(shift.notch.peak.high.change < 0);
close(shift.notch.local.high.change,6);
close(shift.notch.local.high.yAfter,4);
const migrated = sweepSections(A,B.map((v,k) => k===5 ? [[8,0]] : v),o7);
close(migrated.notch.peak.high.yBefore,0);
close(migrated.notch.peak.high.yAfter,4);
close(migrated.notch.peak.high.change,2);
close(migrated.notch.local.high.change,12);
close(sweepSections(A,B,{...o7,last:1}).notch.local.low.change,-3);

// Empty samples between the endpoints invalidate the entire chord.
const hole = A.map((r,k) => k===1 ? [] : r);
const masked = sweepSections(A,hole,{...o7,radius:3});
check(masked.notch===null && masked.ridge===null);
check(masked.coverage.heights===6 && masked.coverage.skippedWindows===1);
check(masked.coverage.missingAfter.join(',')==='1');
const none = sweepSections(base,[[],[],[]],opts);
check(none.width===null && none.notch===null);
const negative = sweepSections(line(-32,0),line(-30,0),opts);
close(negative.width.peak.high.change,2);
close(sweepSections(base,base.map(r => [...r,...r]),opts).width.local.high.change,0);

// Compare witnesses and bounds with the independent fixed-camera mesh implementation.
// This includes horizontal edges, tissue switches, unequal grid steps, mirrored
// coordinates, translations, and a range of radii and angular intervals.
let seed = 2679;
function rand() { seed = (1664525*seed+1013904223)>>>0; return seed/4294967296; }
function ribbon(id) {
  const xyz = [], triangles = [];
  for (let k=0; k<=5; k++) {
    for (let j=0; j<2; j++) xyz.push(35+rand()*12, -3+1.5*k, 25*rand()-12);
    const i=2*k;
    if (k) triangles.push(i-2,i-1,i, i-1,i,i+1);
  }
  return {id,xyz,triangles};
}
const mirror = m => ({...m, xyz:m.xyz.map((x,i) => i%3===0 ? -x : x)});
const shiftZ = m => ({...m, xyz:m.xyz.map((x,i) => i%3===2 ? x+42 : x)});
function fixed(mesh,o,yaw) {
  const rows = trace(mesh,{...o,yaw}), r=relief(rows,o.radius);
  const d = r.values.slice(o.first,o.last+1);
  check(rows.every(Boolean) && d.every(Number.isFinite));
  return {width:rows.map(p=>p.w),notch:d.map(v=>Math.max(0,-v)),ridge:d.map(v=>Math.max(0,v))};
}
function at(a,b,type,worst) {
  const diffs = b.map((x,i) => x-a[i]);
  if (type==='peak') return Math.max(...b)-Math.max(...a);
  return worst==='high' ? Math.max(...diffs) : Math.min(...diffs);
}
let nAngles = 0;
for (let i=0; i<10; i++) {
  const x = [ribbon('A'),ribbon('B')], y = [ribbon('B'),ribbon('A')];
  const r = i%3+1;
  const o = {side:'L',low:-3,count:16,step:.5,radius:r,first:r+1,last:15-r,yaw:[-47+i,32+i]};
  const f = sweep(x,y,o);
  const rev = sweep(y,x,o);
  const mirrored = sweep(x.map(mirror),y.map(mirror),{...o,side:'R'});
  const moved = sweep(x.map(shiftZ),y.map(shiftZ),o);
  const angles = Array.from({length:81},(_,k)=>o.yaw[0]+(o.yaw[1]-o.yaw[0])*k/80);
  const samples = angles.map(a => [fixed(x,o,a),fixed(y,o,a)]);
  nAngles += angles.length;
  for (const kind of ['notch','ridge','width']) for (const mode of ['peak','local']) {
    const {high,low} = f[kind][mode];
    check(high.change >= low.change);
    for (const bound of ['high','low']) {
      const w=f[kind][mode][bound];
      check(w.yaw>=o.yaw[0]-1e-8 && w.yaw<=o.yaw[1]+1e-8);
      close(w.after-w.before,w.change);
      close(mirrored[kind][mode][bound].change,w.change);
      close(moved[kind][mode][bound].change,w.change);
      close(-rev[kind][mode][bound==='high'?'low':'high'].change,w.change);
      const ax = fixed(x,o,w.yaw)[kind], by = fixed(y,o,w.yaw)[kind];
      close(at(ax,by,mode,bound),w.change);
      const index = y => Math.round((y-o.low)/o.step)-(kind==='width'?0:o.first);
      close(ax[index(w.yBefore)],w.before); close(by[index(w.yAfter)],w.after);
      if (mode==='local') check(w.yBefore===w.yAfter);
      for (const [a,b] of samples) {
        const d=at(a[kind],b[kind],mode,bound);
        check(d<=high.change+1e-8 && d>=low.change-1e-8,'outside computed interval');
      }
    }
  }
}

// An entire synthetic time series. The old maximum stays put, the second
// notch grows and shrinks. The flanks and the central notch use repeated
// collinear points, and the maximum is identical for all oblique views.
let localPeak = -Infinity, location = -1;
const before = Array.from({length:61},(_,i) => [[i===13?75:92,-16],[i===13?75:92,19]]);
for (let frame=0; frame<=270; frame++) {
  const shape = Math.max(0,1-Math.abs(135-frame)/100);
  const after = before.map((p,i) => i===46 ? p.map(([x,z]) => [x-7*shape,z]) : p);
  const q = sweepSections(before,after,{...opts,count:61,low:0,radius:5});
  close(q.notch.peak.high.change,0);
  close(q.notch.peak.low.change,0);
  close(q.notch.local.high.change,7*shape);
  close(q.width.peak.high.change,0);
  if (shape>0) close(q.notch.local.high.yAfter,46);
  if (q.notch.local.high.change>localPeak) {
    localPeak=q.notch.local.high.change; location=frame;
  }
}
check(location===135);
close(localPeak,7);

const sample = ribbon('single');
const flat = {id:'flat',xyz:[1,0,0,2,0,1,3,0,1],triangles:[0,1,2]};
const rows = sections([flat],opts);
check(!rows[0].length && rows[1].length && !rows[2].length);
close(Math.max(...rows[1].map(p=>p[0])),3);
throws(() => sweep([flat],[sample],opts));
throws(() => sections([flat,flat],opts));
throws(() => sections([{...flat,triangles:[0,1,1]}],opts));
throws(() => sections([{...flat,xyz:[0,0,Infinity]}],opts));
throws(() => sweepSections(base,base.slice(1),opts));
throws(() => sweepSections(base,[[],[[1,NaN]],[]],opts));
for (const bad of [{side:'B'},{step:0},{yaw:[2,2]},{yaw:[-90,25]},{first:0},{radius:0},{radius:1.5}])
  throws(() => sweepSections(base,alt,{...opts,...bad}));
console.log('PASS', {checks,maxError,nAngles,coarse,location,localPeak,hidden:missed.change,yaw:missed.yaw});
