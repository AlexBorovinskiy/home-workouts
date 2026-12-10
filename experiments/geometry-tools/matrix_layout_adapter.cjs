// Explicit layout/unit adapter. No auto-detection; points and planes remain in mm.
function toRowMajorMm(m, layout, unit) {
 if(!Array.isArray(m)||m.length!==16||!m.every(Number.isFinite))throw Error("invalid matrix");
 if(!["row-major","column-major"].includes(layout)||!["m","mm"].includes(unit))throw Error("explicit layout/unit required");
 const a=Array.from({length:16},(_,i)=>m[layout==="row-major"?i:4*(i%4)+Math.floor(i/4)]);
 if(a.slice(12).some((x,i)=>Math.abs(x-[0,0,0,1][i])>1e-8))throw Error("invalid homogeneous row");
 for(const i of [3,7,11])a[i]*=unit==="m"?1000:1;
 return a;
}
function adapterTests(){
 const row=[0,-1,0,100,1,0,0,200,0,0,1,300,0,0,0,1];
 const col=[0,1,0,0,-1,0,0,0,0,0,1,0,.1,.2,.3,1];
 const eq=(a,b)=>a.every((x,i)=>Math.abs(x-b[i])<1e-9);
 const reject=(m,l,u)=>{try{toRowMajorMm(m,l,u);return false}catch{return true}};
 const a=toRowMajorMm(col,"column-major","m");
 return {columnMetres:eq(a,row),rowMm:eq(toRowMajorMm(row,"row-major","mm"),row),wrongLayout:reject(col,"row-major","m"),unknownUnit:reject(col,"column-major","cm"),nonfinite:reject([...col.slice(0,15),NaN],"column-major","m"),point:eq([a[0]*10+a[3],a[4]*10+a[7],a[8]*10+a[11]],[100,210,300])};
}

if(typeof module!=="undefined"){module.exports={toRowMajorMm,adapterTests};if(require.main===module){const r=adapterTests();console.log(JSON.stringify(r));if(Object.values(r).some(x=>!x))process.exitCode=1;}}
