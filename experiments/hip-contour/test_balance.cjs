'use strict';
const {balanced}=require('./balance.cjs');
const {trace,relief}=require('./hip.cjs');
let checks=0;
function check(v) {if(!v) throw Error('failed check '+checks); checks++;}
function throws(fn){let failed=false;try{fn();}catch(e){failed=true;}check(failed);}
const triangles=[];
for(let i=0;i<4;i++) triangles.push(4,i,(i+1)%4,5,(i+1)%4,i);
const xyz=[9,0,0, 0,20,0, -3,0,0, 0,-20,0, 0,0,7, 0,0,-7];
const mesh={id:'toy',xyz,triangles};
const opts={axis:[1,0,0],requested:[-1,0,0,0,0,0],reserve:[0,0,2,0,0,0],
  pins:[0,1,0,1,1,1],maxMove:1.001,accept:()=>true};
function bulge(m) {return relief(trace([m],{side:'L',low:-12,count:25}),10).ridge.delta;}
const out=balanced(mesh,opts);
check(Math.abs(out.factor+.5)<1e-10);
check(Math.abs(out.relativeChange)<1e-10);
check(xyz[0]===9 && xyz[6]===-3);
check(Math.abs(out.xyz[0]-8)<1e-10 && Math.abs(out.xyz[6]+4)<1e-10);
check(bulge({...mesh,xyz:out.xyz})<bulge(mesh));
const variant=(o,m=mesh)=>balanced(m,{...opts,...o});
check(variant({reserve:Array(6).fill(0)}).reason==='no reserve');
check(variant({maxMove:.99}).reason==='move limit');
for(const result of [false,null,undefined,1,'yes',{}]) check(variant({accept:()=>result}).reason==='guard');
throws(()=>variant({pins:Array(6).fill(1)}));
throws(()=>variant({accept:undefined}));
throws(()=>variant({axis:[0,0,0]}));
throws(()=>variant({reserve:opts.requested}));
throws(()=>variant({},{...mesh,triangles:triangles.slice(3)}));
throws(()=>variant({},{...mesh,triangles:triangles.slice().reverse()}));
throws(()=>variant({},{...mesh,xyz:[...xyz,...xyz],triangles:[...triangles,...triangles.map(i=>i+6)]}));
for(let i=0; i<=270; i++) {
  const phase=Math.min(1,i/120,(270-i)/120);
  const a=[1,Math.sin(phase),.5*Math.cos(phase)];
  const p=xyz.map((x,j)=>x+(j%3===0?300:((j%3===1)?700+phase*100:60)));
  const q=variant({axis:a,requested:[-.5*phase,0,0,0,0,0],accept:r=>{r.fill(0);return true;}},{...mesh,xyz:p});
  check(Math.abs(q.relativeChange)<1e-10);
  for(let k=0;k<18;k++) if(opts.pins[Math.floor(k/3)]) check(q.xyz[k]===p[k]);
  check(Math.abs(q.xyz[0]-p[0]+.5*phase/Math.hypot(...a))<1e-10);
}
// A second independent volume check: trapezoidal integration of a prism
// with linearly varying depth. Same frontal width, different oblique views.
function prism(side,narrow) {
  const sg=side==='L'?1:-1;
  const xyz=[],triangles=[],requested=[],reserve=[],pins=[];
  const face=(a,b,c)=>triangles.push(a,sg===1?b:c,sg===1?c:b);
  for(let k=0;k<=120;k++) {
    const y=k-60;
    const hump=Math.max(0,1-Math.abs(y)/24);
    const spread=narrow?hump:Math.cos(y*Math.PI/120)**2;
    const front=10+6*hump;
    const i=4*k;
    xyz.push(0,y,-10, 0,y,front, 20*sg,y,front, 20*sg,y,-10);
    requested.push(0,-3*hump,-3*hump,0);
    reserve.push(k&&k<120?spread:0,0,0,k&&k<120?spread:0);
    for(let j=0;j<4;j++) pins.push(!k||k===120);
    if(k) for(let j=0;j<4;j++){
      const a=i+j,b=i+(j+1)%4;
      face(a-4,b-4,b);face(a-4,b,a);
    }
  }
  face(0,2,1);face(0,3,2);face(480,481,482);face(480,482,483);
  function integration(v) {
    let vol=0;
    for(let j=0;j<=120;j++) vol+=20*(v[12*j+5]-v[12*j+2])*(j>0&&j<120?1:.5);
    return vol;
  }
  const m={id:'prism',xyz,triangles};
  const amplitude=(v,yaw)=>relief(trace([{...m,xyz:v}],{side,low:-60,count:121,yaw}),24).values[60];
  const choose=v=>[-55,-28,0,28,55].every(yaw=>{
    const diff=amplitude(v,yaw)-amplitude(xyz,yaw);
    return yaw>0 ? diff< -1 : yaw===0 ? Math.abs(diff)<1e-8 : diff<.5;
  });
  const result=balanced(m,{axis:[0,0,1],pins,requested,reserve,maxMove:3.01,accept:choose});
  if(narrow) {check(result.reason==='guard');return;}
  check(!!result.xyz);
  check(Math.abs(integration(xyz)-integration(result.xyz))<1e-7);
  check(Math.abs(result.factor+1.2)<1e-8);
  for (const yaw of [28,55]) {
    const angle=yaw*Math.PI/180;
    check(Math.abs(amplitude(result.xyz,yaw)-3*Math.sin(angle))<1e-8);
    check(Math.abs(amplitude(xyz,yaw)-6*Math.sin(angle))<1e-8);
    check(Math.abs(amplitude(result.xyz,-yaw)-1.2*Math.sin(angle)*(1-Math.cos(Math.PI/5)**2))<1e-8);
  }
  for(const k of [0,120])for(let i=12*k;i<12*k+12;i++) check(result.xyz[i]===xyz[i]);
}
for(const side of ['L','R']) for(const narrow of [false,true]) prism(side,narrow);
console.log('PASS',checks);
