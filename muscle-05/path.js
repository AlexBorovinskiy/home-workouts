// Provisional extensor envelopes. Work in a femur-local frame. Each terminal
// point is a patella-local search candidate. There is deliberately no tibial
// shortcut and no inferred ligament, fascicle, activation or force.
(function(root) {
  'use strict';
  const cjs=typeof module!=='undefined' && module.exports;
  const section=cjs ? require('./section.js') : root.M05Section;
  const {add,sub,mul,mix,dot,norm,cross,unit,loft}=section;
  const sides=24, subdivisions=3, tailCount=13;
  const clamp=x=>Math.max(0,Math.min(1,x));
  const ease=x=>{const t=clamp(x);return t*t*(3-2*t);};
  const lerp=(a,b,t)=>a+(b-a)*t;

  // Column-major rigid transforms match the pinned Three.js viewer.
  function apply(m,p) {
    return [0,1,2].map(i=>m[i]*p[0]+m[4+i]*p[1]+m[8+i]*p[2]+m[12+i]);
  }
  function multiply(a,b) {
    const m=[];
    for (let j=0;j<16;j+=4) for (let i=0;i<4;i++)
      m.push(a[i]*b[j]+a[4+i]*b[j+1]+a[8+i]*b[j+2]+a[12+i]*b[j+3]);
    return m;
  }
  function local(m,p) {
    // Invert the observed basis without forcing the stored axes to be exactly
    // orthonormal. Never repair, project or otherwise modify a source matrix.
    const q=sub(p,m.slice(12,15)), a=m.slice(0,3), b=m.slice(4,7), c=m.slice(8,11);
    const bc=cross(b,c), den=dot(a,bc);
    if (!Number.isFinite(den) || Math.abs(den)<1e-12) throw Error('Singular display frame');
    return [dot(q,bc)/den,dot(q,cross(c,a))/den,dot(q,cross(a,b))/den];
  }

  function radialLimit(env,a) {
    const f=clamp((a-env.start)/env.step/(env.radii.length-1))*(env.radii.length-1);
    const lo=Math.min(Math.floor(f),env.radii.length-2);
    return lerp(env.radii[lo],env.radii[lo+1],f-lo);
  }

  function arcSamples(shape,cap,env,height) {
    const start=shape.body.at(-1), p=start[0];
    const a=sub(p,env.center), b=sub(cap,env.center);
    const r0=Math.hypot(a[0],a[1]), r1=Math.hypot(b[0],b[1]);
    const theta=Math.atan2(a[0],a[1]);
    let change=Math.atan2(b[0],b[1])-theta;
    if (change<-Math.PI) change+=2*Math.PI;
    if (change>Math.PI) change-=2*Math.PI;
    const thickness=norm(start[2]), n=80;
    const dense=[p], chordY=[a[1]];
    for(let i=1;i<n;i++) {
      const t=i/n, angle=theta+change*t;
      // Polar radius of the chord. Lift its interior above the anterior silhouette.
      const den=r1*Math.sin(change*(1-t))+r0*Math.sin(change*t);
      const chord=Math.abs(den)>1e-10 ? r0*r1*Math.sin(change)/den : lerp(r0,r1,t);
      const clearance=lerp(thickness,.005*height,ease(t*1.6))+.005*height;
      const limit=radialLimit(env,angle)+clearance;
      const r=lerp(chord,Math.max(chord,limit),ease(t*6)*ease((1-t)*9));
      chordY.push(chord*Math.cos(angle));
      dense.push(add(env.center,[r*Math.sin(angle),r*Math.cos(angle),lerp(a[2],b[2],ease(t))]));
    }
    dense.push(cap);
    chordY.push(b[1]);
    // A sagittal silhouette also includes the shaft at other lateral offsets.
    // A sharp rise in that template must not turn a descending path backwards.
    // Limit only the *extra* radial lift, along the same ray. Leave both ends
    // fixed. Actual support intersections still need a separate 3-D screen.
    const forward=chordY.every((y,i)=>!i || y<chordY[i-1]);
    if (forward) {
      function limitLift(i,j,sign) {
        const q=sub(dense[i],env.center), prev=dense[j][1]-env.center[1];
        const bound=prev+.42*(chordY[i]-chordY[j]);
        if (sign*q[1]>1e-10 && sign*q[1]>sign*bound) {
          dense[i][0]=env.center[0]+q[0]*bound/q[1];
          dense[i][1]=env.center[1]+bound;
        }
      }
      for(let i=1;i<n;i++) limitLift(i,i-1,1);
      for(let i=n-1;i>0;i--) limitLift(i,i+1,-1);
    }
    // Filter the guide only. Do not change the body, endpoints or source bones.
    for(let pass=0;pass<4;pass++) {
      const old=dense.slice();
      for(let i=1;i<n;i++) dense[i]=mix(old[i],mix(old[i-1],old[i+1],.5),.5);
    }
    const distance=[0];
    for(let i=1;i<=n;i++) distance.push(distance[i-1]+norm(sub(dense[i],dense[i-1])));
    if (!(distance[n]>1e-6)) throw Error('Unresolved extensor path');
    const points=[p];
    let j=1;
    for(let i=1;i<tailCount;i++) {
      const target=distance[n]*i/tailCount;
      while(j<n && distance[j]<target) j++;
      const u=(target-distance[j-1])/(distance[j]-distance[j-1]);
      points.push(mix(dense[j-1],dense[j],u));
    }
    points.push(cap);
    return points;
  }

  function stations(shape,cap,env,height) {
    const points=arcSamples(shape,cap,env,height);
    const start=shape.body.at(-1), out=shape.body.slice();
    const span=norm(start[1]), depth=norm(start[2]);
    for(let i=1;i<=tailCount;i++) {
      const t=i/tailCount;
      // Bring the transverse planes out of the shaft gradually. A snap to
      // the very first tangent can invert the broad edge of a distal lobe.
      const direction=unit(sub(points[Math.min(tailCount,i+1)],points[i-1]));
      const tangent=unit(mix([0,-1,0],direction,ease((t-.18)*1.6)));
      const across=unit(mix(unit(start[1]),[0,0,-1],ease(t*1.7)));
      const radial=unit(cross(tangent,across));
      const widthDir=unit(cross(radial,tangent));
      const taper=ease(t*1.5);
      const width=lerp(span,.008*height,taper);
      const thickness=lerp(depth,.003*height,ease(t*1.75));
      out.push([points[i],mul(widthDir,width),mul(radial,thickness),start[3]*(1-taper),
                lerp(start[4],1,ease(t*1.65))]);
    }
    return out;
  }

  // The renderer and the CPU screen share this exact code. They never write the
  // source transforms or resample the clock. Cap motion is evaluated on every
  // pose, including SLERP between keys, not attached to the femur by index.
  function rig(recipe) {
    const surfaces=recipe.members.map(shape=>({
      id:shape.id, shape, geometry:loft(shape.body.length+tailCount,sides,subdivisions)
    }));
    function pose(femur,patella) {
      const frame=multiply(femur,recipe.frame);
      for(const {shape,geometry} of surfaces) {
        const cap=local(frame,apply(patella,shape.cap));
        geometry.update(stations(shape,cap,recipe.envelope,recipe.height));
      }
      return frame;
    }
    return {surfaces,pose};
  }
  const api=Object.freeze({rig,apply,multiply,local,sides,subdivisions,tailCount});
  if (cjs) module.exports=api;
  else root.M05Path=api;
})(globalThis);
