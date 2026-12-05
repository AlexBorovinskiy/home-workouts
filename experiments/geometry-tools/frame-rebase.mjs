// Synthetic fixture only; row-major matrices, column vectors, rigid transforms, origin-plane reflection.
function mul(a,b){return a.map(r=>b[0].map((_,j)=>r.reduce((s,v,k)=>s+v*b[k][j],0)))}
function tr(a){return a[0].map((_,i)=>a.map(r=>r[i]))}
function vec(a,v){return mul(a,v.map(x=>[x])).flat()}
function det(a){return a[0][0]*(a[1][1]*a[2][2]-a[1][2]*a[2][1])-a[0][1]*(a[1][0]*a[2][2]-a[1][2]*a[2][0])+a[0][2]*(a[1][0]*a[2][1]-a[1][1]*a[2][0])}
function rigid(r,t){return [...r.map((v,i)=>[...v,t[i]]),[0,0,0,1]]}
function inv(m){const r=tr(m.slice(0,3).map(v=>v.slice(0,3)));return rigid(r,vec(r,m.slice(0,3).map(v=>-v[3])))}
function local(p,w){return mul(inv(p),w)}
function mirror(m,s){return mul(mul(s,m),s)}
function polar(s,v){return vec(s,v)}
function axial(s,v){return vec(s,v).map(x=>x*det(s))}
function cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
function paired(n,pairs){if(!Object.hasOwn(pairs,n)||pairs[pairs[n]]!==n||pairs[n]===n)throw Error("unpaired name");return pairs[n]}
function test(){const s=[[-1,0,0],[0,1,0],[0,0,1]], S=rigid(s,[0,0,0]), I=[[1,0,0],[0,1,0],[0,0,1]], a=0.73,b=0.41,P=rigid([[Math.cos(a),-Math.sin(a),0],[Math.sin(a),Math.cos(a),0],[0,0,1]],[3,4,5]), L=rigid([[1,0,0],[0,Math.cos(b),-Math.sin(b)],[0,Math.sin(b),Math.cos(b)]],[7,-2,1]), W=mul(P,L), M=mirror(W,S), R=M.slice(0,3).map(r=>r.slice(0,3)), p=[2,3,4,1], u=[1,2,0],v=[0,1,3], results={};function check(n,x,y){const e=Math.max(...[x].flat(Infinity).map((z,i)=>Math.abs(z-[y].flat(Infinity)[i])));if(!Number.isFinite(e)||e>1e-12)throw Error(n+":"+e);results[n]=e}check("local",local(P,W),L);check("mirror_chain",mul(mirror(P,S),mirror(L,S)),M);check("roundtrip",mirror(M,S),W);check("proper",det(R),1);check("orthogonal",mul(tr(R),R),I);check("attachment",vec(M,vec(S,p)),vec(S,vec(W,p)));check("axial_cross",cross(polar(s,u),polar(s,v)),axial(s,cross(u,v)));check("winding_normal",cross(polar(s,v),polar(s,u)),polar(s,cross(u,v)));check("name_roundtrip",Number(paired(paired("R",{R:"L",L:"R"}),{R:"L",L:"R"})==="R"),1);return results}
export {mul,tr,vec,det,rigid,inv,local,mirror,polar,axial,cross,paired,test};
console.log(JSON.stringify({fixture:'synthetic',errors:test()}));
