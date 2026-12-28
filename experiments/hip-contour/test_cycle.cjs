'use strict';
const {auditLinear,cycle,jointCycle}=require('./cycle.cjs');
let count=0;
function check(value) {if(!value) throw Error('failed check '+count);count++;}
const close=(a,b)=>check(Math.abs(a-b)<1e-10);
function throws(f) {let caught=false;try {f();}catch(e){caught=true;}check(caught);}
const faces=[0,2,1, 0,1,3, 0,3,2, 1,2,3];
const tetra=(x,y,z)=>[0,0,0,x,0,0,0,y,0,0,0,z];
const t=tetra(1,1,1);
const same=[t,t];
const example=auditLinear(same,[t,tetra(2,.5,1)],faces,[0,1]);
close(example.high.value,1.125);
close(example.high.time,.5);
close(example.error.value,.125);
// V(u)=(1+u)^2*(1-.75u); V(0)=V(1)=1 and peak at 5/9.
const skew=auditLinear(same,[t,tetra(2,2,.25)],faces,[3,12]);
close(skew.high.time,8);
close(skew.high.value,(14/9)**2*(7/12));
close(skew.error.time,8);
const flat=auditLinear(same,[t,tetra(-1,-1,1)],faces,[0,1]);
close(flat.low.value,0);close(flat.low.time,.5);
close(flat.error.value,1);
throws(()=>auditLinear(same,same,faces,[1,1]));
throws(()=>auditLinear(same,[t,[0,1]],faces,[0,1]));
throws(()=>auditLinear(same,[t,tetra(1,NaN,1)],faces,[0,1]));

// Seven motion samples are not enough to check between keys. Compare
// analytic bounds against an independently evaluated determinant function.
for(let k=1;k<=70;k++) {
  const x=1.5*Math.sin(k*7), y=1.2*Math.cos(k*11), z=Math.sin(k*3);
  const p=auditLinear(same,[t,tetra(1+x,1+y,1+z)],faces,[0,1]);
  const value=u=>(1+x*u)*(1+y*u)*(1+z*u);
  close(value(p.low.time),p.low.value);close(value(p.high.time),p.high.value);
  for(let i=0;i<=200;i++){
    const v=value(i/200);
    check(p.low.value<=v+1e-10 && p.high.value>=v-1e-10);
  }
}
const times=Array.from({length:271},(_,k)=>k/60);
const axes=times.map(()=>[1,0,0]);
const weights=times.map((_,k)=>{
  const u=Math.min(1,k/120,(270-k)/120);
  return u*u*(3-2*u);
});
const before=weights.map(w=>tetra(1+w,1,1));
const opts={times,axes,before,weights,triangles:faces,requested:[0,-.2,0,0],
  reserve:[1,0,0,0],pins:[0,0,1,1],maxMove:1,maxSpeed:.2,maxSpeedJump:.02,
  maxVolumeError:1e-8,minVolume:.1,hold:[2,2.5],stillTolerance:1e-10,
  strengths:[1,.5,.25],guard:frames=>frames[130][3]>=1.85};
const good=cycle(opts);
check(good.log.length===1 && good.log[0].reason==='guard');
close(good.strength,.5);
check(good.report.error.value<1e-10);
for(let k=0;k<=270;k++){
  close(good.trial[k][3]-before[k][3],-.1*weights[k]);
  close(good.trial[k][0],-.1*weights[k]);
  for(let i=6;i<12;i++) close(good.trial[k][i],before[k][i]);
}
const tryIt=o=>cycle({...opts,...o});
const impulse=times.map((_,k)=>+(k===40));
const slip=times.map((_,k)=>+(k===131));
for(const [o,want] of [[{weights:impulse},'speed'],[{weights:slip},'drift'],
  [{guard:()=>null},'guard'],[{maxMove:.00001},'move limit']]) {
  const result=tryIt(o);
  check(!result.trial && result.log.length===3 && result.log.every(x=>x.reason===want));
}
throws(()=>tryIt({hold:[2.001,2.5]}));
throws(()=>tryIt({guard:null}));
throws(()=>tryIt({before:before.map((v,k)=>k===270?tetra(1.1,1,1):v)}));

// The area's sensitivity to the backup endpoint varies with x width.
// A key-only test would pass all strengths. The worst error is between keys.
const extreme=[0,1,2,3], weights4=[0,1,1,0];
const brief=tryIt({times:extreme,hold:[1,2],weights:weights4,
  axes:extreme.map(()=>[1,1,0]),before:weights4.map(w=>tetra(1+w,1,1)),
  requested:[0,-.2,0,0],reserve:[0,0,1,0],pins:[1,0,0,1],
  maxSpeed:5,maxSpeedJump:5,maxVolumeError:.01,guard:()=>true});
check(brief.log[0].reason==='volume' && brief.strength===.5);
close(brief.log[0].report.error.value,.2/Math.SQRT2/8);

// Different clocks for the same analytic trajectory, inclusive pause and loop.
const lite=[0,1,3,4,6,7,9,10,12,14,16,18,20,22,25,27,30,32,35,36,37,39,40,42,
  44,45,47,48,49,50,51,52,54,55,57,60,75,78,80,81,83,84,85,86,87,88,90,
  91,93,95,96,98,99,100,103,105,108,110,113,115,117,119,121,123,125,
  126,128,129,131,132,134,135];
const full=Array.from({length:136},(_,k)=>k);
const streams=[];
for(const schedule of [full,lite]) {
  const sub=arr=>schedule.map(k=>arr[2*k]);
  streams.push({...opts,times:sub(times),axes:sub(axes),weights:sub(weights),
    before:sub(before),guard:()=>true,maxSpeedJump:.015,maxSpeed:1});
  const thin=tryIt({times:sub(times),axes:sub(axes),weights:sub(weights),
    before:sub(before),guard:frames=>frames[schedule.indexOf(60)][3]>=1.85});
  check(!!thin.trial && thin.strength===good.strength);
  for(let i=0;i<schedule.length;i++)for(let j=0;j<12;j++)
    close(thin.trial[i][j],good.trial[schedule[i]*2][j]);
  console.log('clock',schedule.length,thin.strength,thin.speed,thin.jump,thin.report.error.value);
}
const both=jointCycle(streams,[1,.5,.25],frames=>frames[1].every((v,k)=>
  v.every((x,j)=>Math.abs(x-frames[0][lite[k]][j])<1e-10)));
check(both.log[0].reason==='speed' && both.log[0].stream===1 && both.strength===.5);
check(both.results.length===2 && both.results.every(x=>x.strength===.5));
const neither=jointCycle(streams,[.5],()=>false);
check(!neither.results && neither.log[0].reason==='joint guard');
console.log('PASS',count);
