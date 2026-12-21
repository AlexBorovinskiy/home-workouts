'use strict';
// Offline display experiment, deliberately not installed in the R1 player.
// Nothing returned here is approved for display. An independent 3-D screen
// must inspect the emitted Float32 triangles, including strips and end fans.
const {add,sub,mul,dot,norm,unit,cross}=require('../section.js');
const {local,apply}=require('../path.js');
const FIRST=45, FULL=63, LAST=66, SIDES=24, TIP=(LAST+1)*SIDES+1;
const zeros=[0,0,0];

function weight(i) {
  if(i===TIP || i===TIP-1) return 0;
  const s=Math.min(1,Math.max(0,(Math.floor(i/SIDES)-FIRST)/(FULL-FIRST)));
  return s*s*(3-2*s);
}
const weights=Array.from({length:TIP+1},(_,i)=>weight(i));
function read(flat,i) {return [flat[3*i],flat[3*i+1],flat[3*i+2]];}
function stop(reason) {throw new RangeError(reason);}
function hidden(reason) {return {visible:false,reason};}

// Project onto a plane normal to the *current* lift. Intersections of
// projected triangles are convex polygons. Their vertices are original
// vertices inside the other projection or projected edge crossings.
// For a shared ray, the bone height minus the loft height is affine, as
// is the loft's barycentric lift weight. A bound at all those vertices
// thus bounds the gap over the polygon. A 3-D check is still required for
// degeneracies, numerical conditioning, nonlocal folds and other supports.
const area=(x,y,u,v)=>x*v-y*u;
function projectBasis(d) {
  const x=unit(cross(d,Math.abs(d[0])<.7?[1,0,0]:[0,1,0]));
  return [x,cross(d,x),d];
}
function project(p,origin,axes,w) {
  const q=sub(p,origin);
  return [dot(q,axes[0]),dot(q,axes[1]),dot(q,axes[2]),w];
}

function vertexOn(p,a,b,c,bonePoint,record) {
  const x=b[0]-a[0], y=b[1]-a[1], u=c[0]-a[0], v=c[1]-a[1];
  const h=p[0]-a[0], k=p[1]-a[1];
  const det=area(x,y,u,v);
  if(Math.abs(det)<1e-20) return;
  const s=area(h,k,u,v)/det,t=area(x,y,h,k)/det;
  if(s< -1e-10 || t< -1e-10 || s+t>1+1e-10) return;
  const z=a[2]+s*(b[2]-a[2])+t*(c[2]-a[2]);
  if(bonePoint) record(p[2]-z,a[3]+s*(b[3]-a[3])+t*(c[3]-a[3]));
  else record(z-p[2],p[3]);
}

function edges(a,b,c,d,record) {
  const x=b[0]-a[0], y=b[1]-a[1], u=d[0]-c[0], v=d[1]-c[1];
  const h=c[0]-a[0], k=c[1]-a[1], det=area(x,y,u,v);
  if(Math.abs(det)<1e-20) return; // Collinear endpoints use vertexOn.
  const s=area(h,k,u,v)/det,t=area(h,k,x,y)/det;
  if(s< -1e-10 || s>1+1e-10 || t< -1e-10 || t>1+1e-10) return;
  record(c[2]+t*(d[2]-c[2])-a[2]-s*(b[2]-a[2]),a[3]+s*(b[3]-a[3]));
}

function pair(a,b,record) {
  for(let i=0;i<3;i++) {
    vertexOn(a[i],b[0],b[1],b[2],false,record);
    vertexOn(b[i],a[0],a[1],a[2],true,record);
    for(let j=0;j<3;j++) edges(a[i],a[(i+1)%3],b[j],b[(j+1)%3],record);
  }
}

function envelope(points,index,obstacle,q,d) {
  const axes=projectBasis(d);
  const loft=[];
  // The stored tip remains bitwise unchanged. Use the unrounded centre
  // only to solve the contact constraint, never to replace an emitted point.
  for(let i=FIRST*SIDES;i<=TIP;i++)
    loft[i]=project(i===TIP?q:points[i],q,axes,weights[i]);
  const region=loft.slice(FIRST*SIDES,TIP-1);
  const minX=Math.min(...region.map(p=>p[0]),0), maxX=Math.max(...region.map(p=>p[0]),0);
  const minY=Math.min(...region.map(p=>p[1]),0), maxY=Math.max(...region.map(p=>p[1]),0);
  const minZ=Math.min(...region.map(p=>p[2]),0);
  if(!(maxX>minX && maxY>minY)) stop('projection');
  const side=24;
  const cell=(x,l,h)=>Math.min(side-1,Math.max(0,Math.floor(side*(x-l)/(h-l))));
  const grid=Array.from({length:side*side},()=>[]);
  const vertices=obstacle.points.map(p=>project(p,q,axes,0));
  for(const [i,j,k] of obstacle.triangles) {
    const a=vertices[i],b=vertices[j],c=vertices[k];
    const high=Math.max(a[2],b[2],c[2]);
    if(high<minZ) continue;
    const l=Math.min(a[0],b[0],c[0]),r=Math.max(a[0],b[0],c[0]);
    if(l>maxX || r<minX) continue;
    const s=Math.min(a[1],b[1],c[1]),t=Math.max(a[1],b[1],c[1]);
    if(s>maxY || t<minY) continue;
    const row={p:[a,b,c],l,r,s,t,high,used:-1};
    const x1=cell(r,minX,maxX),y1=cell(t,minY,maxY);
    for(let x=cell(l,minX,maxX);x<=x1;x++)
      for(let y=cell(s,minY,maxY);y<=y1;y++) grid[x*side+y].push(row);
  }
  let lift=0;
  const record=(gap,w)=>{
    if(!(Number.isFinite(gap) && Number.isFinite(w))) stop('nonfinite constraint');
    if(gap<=0) return;
    if(w<=1e-9) {
      if(gap>1e-10) stop('blocked fixed point');
      return;
    }
    lift=Math.max(lift,gap/w);
  };
  for(let i=0;i<index.length;i+=3) {
    const a=index[i],b=index[i+1],c=index[i+2];
    if(!weights[a]&&!weights[b]&&!weights[c]) continue;
    const p=[loft[a],loft[b],loft[c]];
    const l=Math.min(p[0][0],p[1][0],p[2][0]),r=Math.max(p[0][0],p[1][0],p[2][0]);
    const s=Math.min(p[0][1],p[1][1],p[2][1]),t=Math.max(p[0][1],p[1][1],p[2][1]);
    const low=Math.min(p[0][2],p[1][2],p[2][2]);
    const x1=cell(r,minX,maxX),y1=cell(t,minY,maxY);
    for(let x=cell(l,minX,maxX);x<=x1;x++) {
      for(let y=cell(s,minY,maxY);y<=y1;y++) {
        for(const o of grid[x*side+y]) {
          if(o.used===i || o.high<low || o.l>r || o.r<l || o.s>t || o.t<s) continue;
          o.used=i;
          pair(p,o.p,record);
        }
      }
    }
  }
  return lift;
}

function support(obstacle,face,cap) {
  if(!obstacle || obstacle.closed!==true || !Array.isArray(obstacle.points) || !obstacle.points.length ||
      !Array.isArray(obstacle.triangles) || !obstacle.triangles[face])
    stop('no surface');
  const tri=obstacle.triangles[face].map(i=>obstacle.points[i]);
  const [a,b,c]=tri;
  const origin=mul(add(add(a,b),c),1/3);
  if(!(norm(sub(origin,cap))<1e-9)) stop('wrong cap face');
  const normal=unit(cross(sub(b,a),sub(c,a)));
  return {origin,normal,face,obstacle};
}

function solve(geometry,frame,patella,region) {
  const {positions,index,rings,sides}=geometry;
  if(!(positions instanceof Float32Array) || rings!==LAST+1 || sides!==SIDES || positions.length!==(TIP+1)*3 ||
      index.length!==3216*3 || !positions.every(Number.isFinite)) stop('R1 topology');
  const {origin,normal,obstacle}=region;
  const toBone=p=>local(patella,apply(frame,p));
  const toShaft=p=>local(frame,apply(patella,p));
  const points=[];
  for(let i=FIRST*SIDES;i<=TIP;i++) points[i]=toBone(read(positions,i));
  if(!(norm(sub(points[TIP],origin))<1e-6)) stop('wrong parent');
  const ring=i=>points[LAST*SIDES+i];
  const width=mul(sub(ring(0),ring(12)),.5), depth=mul(sub(ring(6),ring(18)),.5);
  // Moving the rim strictly upstream makes a non-flat fan about the original
  // search point. No retargeting, thinning or baking offsets by key or time.
  const upstream=unit(cross(depth,width));
  const d=unit(add(normal,mul(upstream,Math.max(0,.4-dot(normal,upstream)))));
  if(dot(d,normal)<.25 || dot(d,upstream)<.25) stop('no exterior arrival');
  const centre=i=>mul(add(points[i*SIDES],points[i*SIDES+12]),.5);
  let length=0;
  for(let i=FIRST;i<FULL;i++) length+=norm(sub(centre(i+1),centre(i)));
  const bound=Math.min(3*norm(width),length/3);
  const lift=envelope(points,index,obstacle,origin,d)+norm(depth)/3;
  if(!(lift>0 && lift<=bound)) stop('lift exceeds local bound');
  const offset=sub(toShaft(mul(d,lift)),toShaft(zeros));
  const candidate=positions.slice();
  for(let i=(FIRST+1)*SIDES;i<TIP-1;i++)
    for(let j=0;j<3;j++) candidate[3*i+j]+=weights[i]*offset[j];
  if(!candidate.every(Number.isFinite)) stop('nonfinite candidate');
  // This is a proposed audit buffer only. The unmodified control never
  // becomes the candidate if construction, verification or support fails.
  return {visible:false,reason:null,pending:candidate,lift,bound};
}

function propose(surface,frame,patella,region) {
  if(!surface || !['VM','VI'].includes(surface.id)) return hidden('control only');
  if(!region || !region.obstacle || region.obstacle.closed!==true) return hidden('no surface');
  try {return solve(surface.geometry,frame,patella,region);}
  catch(e) {return hidden(e instanceof RangeError?e.message:'invalid inputs');}
}
module.exports={propose,support,weight,pair,FIRST,FULL,LAST,TIP,SIDES};
