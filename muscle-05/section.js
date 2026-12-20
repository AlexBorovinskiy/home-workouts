// Pure geometry for *illustrative* volumes, in metres. DOM and THREE independent.
// A station is [centre, transverse half-span, outward half-thickness, arch, tendon].
// The arch is a lateral bend across a section, not a length-dependent scale.
(function (root) {
  'use strict';
  const add = (a,b) => [a[0]+b[0], a[1]+b[1], a[2]+b[2]];
  const sub = (a,b) => [a[0]-b[0], a[1]-b[1], a[2]-b[2]];
  const mul = (a,k) => [a[0]*k, a[1]*k, a[2]*k];
  const dot = (a,b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
  const mix = (a,b,k) => add(mul(a,1-k),mul(b,k));
  const cross = (a,b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
  const norm = a => Math.sqrt(dot(a,a));
  function unit(a) {
    const n = norm(a);
    if (!(n > 1e-12)) throw Error('Degenerate section');
    return mul(a, 1/n);
  }
  // One connected, oriented closed mesh. No repeated seam vertices, zero-area tip
  // triangles, or changing station indices between frames. The cross product of the
  // transverse and thickness vectors points in the direction of increasing station.
  function topology(rings, sides) {
    if (!Number.isInteger(rings) || !Number.isInteger(sides) || rings<2 || sides<6)
      throw RangeError('Section count');
    const end = rings*sides, out = [];
    for (let j=0; j<sides; j++) {
      const next = (j+1)%sides;
      out.push(end, next, j, end+1, end-sides+j, end-sides+next);
      for (let i=0; i<rings-1; i++) {
        const a=i*sides+j, b=i*sides+next;
        out.push(a,b,a+sides, b,b+sides,a+sides);
      }
    }
    return out;
  }

  // Local piecewise cubic with zero slopes at the endpoints. Limit slopes at extrema
  // so a narrowed station does not turn inside out or overshoot the colour range.
  function hermite(v0,v1,v2,v3,u) {
    const d = v2-v1, a=v1-v0, b=v3-v2;
    const s = a*d <= 0 ? 0 : 2*a*d/(a+d);
    const t = d*b <= 0 ? 0 : 2*d*b/(d+b);
    return v1 + u*(s+u*((3*d-2*s-t)+u*(s+t-2*d)));
  }
  function vector(a,b,c,d,u) {
    return [0,1,2].map(j=>hermite(a[j],b[j],c[j],d[j],u));
  }
  function interpolate(stations, i, u) {
    const a=stations[Math.max(0,i-1)], b=stations[i], c=stations[i+1];
    const d=stations[Math.min(stations.length-1,i+2)];
    return [vector(a[0],b[0],c[0],d[0],u),
            vector(a[1],b[1],c[1],d[1],u),
            vector(a[2],b[2],c[2],d[2],u),
            hermite(a[3],b[3],c[3],d[3],u),
            hermite(a[4],b[4],c[4],d[4],u)];
  }

  function loft(n, sides=32, subdivisions=4) {
    if (!Number.isInteger(n) || !Number.isInteger(subdivisions) || n<2 || subdivisions<1)
      throw RangeError('Station count');
    const rings = (n-1)*subdivisions+1;
    const index = topology(rings, sides);
    const count = rings*sides+2;
    const positions = new Float32Array(count*3), tone = new Float32Array(count);
    const xs=Array.from({length:sides},(_,j)=>Math.cos(j*2*Math.PI/sides));
    const ys=Array.from({length:sides},(_,j)=>Math.sin(j*2*Math.PI/sides));
    function update(stations) {
      if (stations.length!==n) throw RangeError('Station count changed');
      let k=0;
      for(let i=0; i<rings; i++) {
        const f=i/subdivisions, r=Math.floor(f);
        const [p,w,h,arch,t] = r===f ? stations[r] : interpolate(stations,r,f-r);
        for(let j=0; j<sides; j++) {
          const x=xs[j], y=ys[j]-arch*x*x;
          for(let d=0; d<3; d++) positions[k*3+d]=p[d]+w[d]*x+h[d]*y;
          tone[k++]=t;
        }
      }
      for(const i of [0,n-1]) {
        positions.set(stations[i][0],k*3);
        tone[k++]=stations[i][4];
      }
    }
    return {positions,index,tone,rings,sides,update};
  }
  const api = Object.freeze({add,sub,mul,dot,mix,cross,norm,unit,loft});
  if (typeof module!=='undefined' && module.exports) module.exports=api;
  else root.M05Section = api;
})(globalThis);
