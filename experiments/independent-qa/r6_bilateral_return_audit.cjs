// Independent diagnostic, not ZIP acceptance. Input r6 historical JSON.
const fs=require('node:fs');
const audit=(D)=>{const F=D.frames, errors=[];const keys=['bones_right','bones_left'];let max=0, pairs=0;for(let i=0;i<F.length;i++){const f=F[i];if(i&&!(f.t>F[i-1].t))errors.push('clock '+i);const g=F[F.length-1-i];for(const k of keys)for(const b of Object.keys(f[k])){const x=f[k][b],y=g[k][b];if(!y||x.length!==16||y.length!==16||!x.every(Number.isFinite)||!y.every(Number.isFinite)){errors.push('matrix '+i+' '+k+' '+b);continue}const e=Math.max(...x.map((v,j)=>Math.abs(v-y[j])));max=Math.max(max,e);pairs++;if(e>1e-10)errors.push('return '+i+' '+k+' '+b);}}return {frames:F.length,pairs,max,errors}};
const d=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const result=audit(d); const neg=JSON.parse(JSON.stringify(d)); neg.frames.at(-1).bones_left.patella[12]+=.001; const negative=audit(neg);
console.log(JSON.stringify({result,negative},null,2)); if(result.errors.length||!negative.errors.length)process.exitCode=1;
