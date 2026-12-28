'use strict';
// node test_hip.cjs. Analytic fixtures only, no patient, donor or player data.
const {trace,relief}=require('./hip.cjs');
let checks=0;
function check(value,msg='failed') {if (!value) throw Error(msg); checks++;}
function close(x,y) {check(Math.abs(x-y)<1e-8, x+' != '+y);}
function throws(f) {let failed=false;try {f();} catch(e) {failed=true;} check(failed);}
const opts={side:'L',low:-48,count:97};
function strip(id,points,side=1) {
  const xyz=[],triangles=[];
  points.forEach(([y,x,z=0],i) => {
    xyz.push(side*x,y,z,side*(x-1),y,z);
    const k=2*i;
    if (i) triangles.push(k-2,k-1,k,k,k-1,k+1);
  });
  return {id,xyz,triangles};
}
const base=strip('A',[[-48,50],[48,50]]);
const peak=strip('B',[[-24,50],[0,62],[24,50]]);
const p=trace([base,peak],opts);
const score=relief(p,24);
close(score.ridge.delta,12);close(score.ridge.here.y,0);
close(score.ridge.here.margin,12);check(score.ridge.here.next==='A');
check(score.valid===49 && score.missing===0);
check(p[24].owners.length===2 && p[24].margin===null);
check(p[48].owners[0].id==='B' && p[0].owners[0].id==='A');
close(p[36].w,56);close(p[36].owners[0].t,.5);
close(relief(trace([base],opts),24).values[48],0);
const ramp=trace([strip('C',[[-48,18],[48,114]])],opts);
check(relief(ramp,24).values.slice(24,73).every(x=>Math.abs(x)<1e-8));
const hollow=trace([strip('D',[[-48,35],[0,11],[48,35]])],opts);
close(relief(hollow,24).notch.delta,-12);
const hole=trace([strip('E',[[-48,10],[-5,14]]),strip('F',[[5,12],[48,10]])],opts);
check(hole[48]===null);check(relief(hole,24).valid===0);
check(relief(hole,24).notch===null && relief(hole,24).ridge===null);
const A=strip('A',[[-48,40,0],[48,40,0]]);
const B=strip('B',[[-48,30,30],[48,30,30]]);
const mr=m=>({...m,xyz:m.xyz.map((x,i)=>i%3===0?-x:x)});
for (const yaw of [-55,-28,0,28,55,90]) {
  const a=yaw*Math.PI/180, w1=40*Math.cos(a), w2=30*Math.cos(a)+30*Math.sin(a);
  const x=trace([A,B],{...opts,yaw}), y=trace([mr(B),mr(A)],{...opts,yaw,side:'R'});
  for (let k=0;k<97;k++) {
    close(x[k].w,Math.max(w1,w2));close(y[k].w,x[k].w);
    close(y[k].margin,Math.abs(w1-w2));
    check(x[k].owners[0].id===y[k].owners[0].id);
    check(x[k].owners[0].id===(w1>w2?'A':'B'));
  }
}
const flat={id:'flat',xyz:[10,0,0,12,0,0,17,0,5],triangles:[0,1,2]};
const row=trace([flat],opts);close(row[48].w,17);check(!row[49]);
throws(()=>trace([base,base],opts));
throws(()=>trace([{...flat,triangles:[0,1,-1]}],opts));
throws(()=>trace([{...flat,xyz:[0,1,NaN]}],opts));
throws(()=>trace([flat],{...opts,step:0}));
throws(()=>trace([flat],{...opts,side:'X'}));
throws(()=>relief(p,49));
console.log('PASS',checks);
