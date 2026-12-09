// Synthetic bilateral duplicate guard regression; no production acceptance.
function samePose(a,b){return Object.keys(a.bones_right).every(k=>a.bones_right[k].every((v,i)=>Math.abs(v-b.bones_right[k][i])<=1e-12))&&a.pelvis.trunk_pitch_deg===b.pelvis.trunk_pitch_deg}
function full(a,b){return samePose(a,b)&&Object.keys(a.bones_left).every(k=>a.bones_left[k].every((v,i)=>Math.abs(v-b.bones_left[k][i])<=1e-12))}
function keep(F,eq){let k=[0];for(let i=1;i<F.length;i++){if(!eq(F[i],F[k.at(-1)]))k.push(i);else if(i===F.length-1)k[k.length-1]=i}return k}
const pose=(r,l)=>({bones_right:{patella:[r]},bones_left:{patella:[l]},pelvis:{trunk_pitch_deg:0}});
const F=[pose(0,0),pose(0,.001),pose(.01,.01)];
const result={sourceGuard:keep(F,samePose),bilateralGuard:keep(F,full),exactDuplicate:keep([F[0],F[0],F[2]],full),rightChange:keep([F[0],pose(.001,0),F[2]],samePose)};
if(JSON.stringify(result)!==JSON.stringify({sourceGuard:[0,2],bilateralGuard:[0,1,2],exactDuplicate:[0,2],rightChange:[0,1,2]}))throw Error('unexpected');
console.log(JSON.stringify(result));
