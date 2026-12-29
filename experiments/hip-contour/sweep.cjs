'use strict';
// Finite height grid and one pose. Only azimuth varies continuously.
// With u = tan(yaw), support on (-90,90) is max(X + Z*u) / hypot(1,u).
// X is reflected into the outward direction. Keep the denominator out of
// the upper envelopes, chord differences and comparisons until evaluation.
function grid(o) {
  const {side, low, count, step = 1} = o;
  if (!['R', 'L'].includes(side) || !Number.isInteger(count) ||
      count < 3 || count > 10000 || !Number.isFinite(low) ||
      !Number.isFinite(step) || step <= 0 || !Number.isFinite(low + count * step))
    throw Error('bad section grid');
  return {low, count, step, sign: side === 'R' ? -1 : 1};
}

// Same inclusive planes as trace in hip.cjs. Horizontal edges contribute
// both ends. Duplicated support lines are removed during hull construction.
function sections(meshes, options) {
  const {low, count, step, sign} = grid(options);
  if (!Array.isArray(meshes) || !meshes.length) throw Error('meshes required');
  const ids = new Set(), rows = Array.from({length: count}, () => []);
  for (const {id, xyz, triangles} of meshes) {
    if (typeof id !== 'string' || !id || ids.has(id)) throw Error('bad tissue ID');
    ids.add(id);
    if (!xyz.length || !triangles.length || xyz.length % 3 || triangles.length % 3)
      throw Error('bad triple count');
    for (const x of xyz) if (!Number.isFinite(x)) throw Error('non-finite vertex');
    const seen = new Set();
    function cut(a, b) {
      if (a > b) [a, b] = [b, a];
      const key = a + '/' + b;
      if (seen.has(key)) return;
      seen.add(key);
      const i = 3*a, j = 3*b, y = xyz[i+1], z = xyz[j+1];
      const start = Math.max(0, Math.ceil((Math.min(y,z) - low) / step - 1e-9));
      const stop = Math.min(count-1, Math.floor((Math.max(y,z) - low) / step + 1e-9));
      for (let k = start; k <= stop; k++) {
        const sample = t => rows[k].push([
          sign * ((1-t)*xyz[i] + t*xyz[j]), (1-t)*xyz[i+2] + t*xyz[j+2]
        ]);
        if (y === z) { sample(0); sample(1); }
        else sample(Math.min(1, Math.max(0, (low + k*step - y) / (z-y))));
      }
    }
    for (let i = 0; i < triangles.length; i += 3) {
      const a = triangles[i], b = triangles[i+1], c = triangles[i+2];
      if (![a,b,c].every(x => Number.isInteger(x) && x >= 0 && x < xyz.length/3) ||
          a === b || b === c || a === c) throw Error('bad triangle');
      cut(a,b); cut(b,c); cut(c,a);
    }
  }
  return rows;
}

// Every non-empty piecewise function spans the same closed angular domain.
// Each line stores the index of its height. Adjacent pieces agree at a kink.
function append(out, l, h, x, z, k) {
  if (l >= h) return;
  if (![x,z,l,h].every(Number.isFinite)) throw Error('projection overflow');
  const last = out.at(-1);
  if (last && last.x === x && last.z === z && last.k === k && last.h === l) last.h = h;
  else out.push({l,h,x,z,k});
}

function hull(points, k, lo, hi) {
  if (!Array.isArray(points)) throw Error('bad height row');
  if (!points.length) return null;
  for (const p of points) {
    if (!p || p.length !== 2 || !Number.isFinite(p[0]) || !Number.isFinite(p[1]))
      throw Error('bad section point');
  }
  const lines = points.slice().sort((a,b) => a[1]-b[1] || b[0]-a[0]);
  const stack = [], out = [];
  for (const [x,z] of lines) {
    if (stack.length && stack.at(-1).z === z) continue;
    let l = -Infinity;
    while (stack.length) {
      const prev = stack.at(-1);
      l = (prev.x - x) / (z - prev.z);
      if (Number.isNaN(l)) throw Error('undefined hull intersection');
      if (l > prev.l) break;
      stack.pop();
    }
    stack.push({x,z,l: stack.length ? l : -Infinity});
  }
  for (let i = 0; i < stack.length; i++) {
    const {x,z,l} = stack[i];
    append(out, Math.max(lo,l), Math.min(hi,stack[i+1]?.l ?? hi), x,z,k);
  }
  if (!out.length) throw Error('empty envelope');
  return out;
}

function overlay(A, B, emit) {
  let i = 0, j = 0;
  while (i < A.length && j < B.length) {
    const a = A[i], b = B[j];
    const l = Math.max(a.l,b.l), h = Math.min(a.h,b.h);
    if (l < h) emit(l,h,a,b);
    if (a.h === h) i++;
    if (b.h === h) j++;
  }
}

function linear(A, B, sa, sb) {
  const out = [];
  overlay(A, B, (l,h,a,b) => {
    append(out,l,h,sa*a.x+sb*b.x,sa*a.z+sb*b.z,a.k);
  });
  return out;
}

function higher(A, B) {
  const out = [];
  function take(l,h,p) { append(out,l,h,p.x,p.z,p.k); }
  overlay(A, B, (l,h,a,b) => {
    const x = a.x-b.x, z = a.z-b.z;
    if (!Number.isFinite(x) || !Number.isFinite(z)) throw Error('comparison overflow');
    const t = z ? -x/z : l;
    if (t > l && t < h) {
      take(l,t,z > 0 ? b : a);
      take(t,h,z > 0 ? a : b);
    } else take(l,h,x + z*(l+h)/2 >= 0 ? a : b);
  });
  return out;
}

function maximum(lines) {
  while (lines.length > 1) {
    const next = [];
    for (let i = 0; i < lines.length; i += 2)
      next.push(lines[i+1] ? higher(lines[i], lines[i+1]) : lines[i]);
    lines = next;
  }
  return lines[0];
}

// Compare extrema that may have migrated to a different height as well as
// the actual change at the same row. The latter can reveal a smaller new dent.
function compare(A, B, yAt) {
  if (!A.length) return null;
  function scan(xs, ys) {
    let high = null, low = null;
    function visit(l,h,a,b) {
      const x = b.x-a.x, z = b.z-a.z;
      // d/du ((x + z*u)/sqrt(1+u*u)) has the sign of z - x*u.
      function probe(u) {
        const den = Math.hypot(1,u);
        const before = (a.x+a.z*u)/den, after = (b.x+b.z*u)/den;
        const change = (x+z*u)/den;
        if (![before,after,change].every(Number.isFinite)) throw Error('non-finite change');
        if (high && low && change <= high.change && change >= low.change) return;
        const p = {change, yaw: Math.atan(u)*180/Math.PI, before, after,
          yBefore: yAt(a.k), yAfter: yAt(b.k)};
        if (!high || change > high.change) high = p;
        if (!low || change < low.change) low = p;
      }
      probe(l); probe(h);
      if (x && l < z/x && z/x < h) probe(z/x);
    }
    for (let i = 0; i < xs.length; i++) overlay(xs[i],ys[i],visit);
    return {high,low};
  }
  return {peak: scan([maximum(A)], [maximum(B)]), local: scan(A,B)};
}

// X in the input sections has ALREADY been reflected. Empty rows are [],
// never [0,0]. Use only heights with valid data in both versions.
function sweepSections(before, after, options) {
  const {low, step, count} = grid(options);
  const {radius: r, first = r, last = count-r-1, yaw = [-35,35]} = options;
  if (![r,first,last].every(Number.isInteger) || r < 1 || first < r ||
      last >= count-r || first > last) throw Error('bad chord domain');
  if (!Array.isArray(yaw) || yaw.length !== 2 || !yaw.every(Number.isFinite) ||
      yaw[0] <= -90 || yaw[1] >= 90 || yaw[0] >= yaw[1]) throw Error('bad yaw interval');
  const [lo, hi] = yaw.map(a => Math.tan(a*Math.PI/180));
  if (!(lo < hi)) throw Error('collapsed interval');
  function project(rows) {
    if (!Array.isArray(rows) || rows.length !== count) throw Error('section count mismatch');
    return Array.from(rows, (row,k) => hull(row,k,lo,hi));
  }
  const P = project(before), Q = project(after);
  const missingBefore = [], missingAfter = [], absent = [0], valid = [], centers = [];
  for (let k = 0; k < count; k++) {
    if (!P[k]) missingBefore.push(k);
    if (!Q[k]) missingAfter.push(k);
    const ok = P[k] && Q[k];
    if (ok) valid.push(k);
    absent.push(absent[k] + (ok ? 0 : 1));
  }
  for (let k = first; k <= last; k++)
    if (absent[k+r+1] === absent[k-r]) centers.push(k);
  const yAt = k => low + k*step;
  function features(F) {
    const width = valid.map(k => F[k]), notch = [], ridge = [];
    for (const k of centers) {
      const chord = linear(F[k-r], F[k+r], .5, .5);
      const zero = [{l:lo,h:hi,x:0,z:0,k}];
      notch.push(higher(zero,linear(F[k],chord,-1,1)));
      ridge.push(higher(zero,linear(F[k],chord,1,-1)));
    }
    return {width,notch,ridge};
  }
  const A = features(P), B = features(Q);
  const coverage = {heights: valid.length, windows: centers.length,
    skippedWindows: last-first+1-centers.length, missingBefore, missingAfter};
  return {coverage, width: compare(A.width,B.width,yAt),
    notch: compare(A.notch,B.notch,yAt), ridge: compare(A.ridge,B.ridge,yAt)};
}

function sweep(before, after, options) {
  const A = sections(before,options), B = sections(after,options);
  const ids = new Set(before.map(x => x.id));
  if (ids.size !== after.length || after.some(x => !ids.has(x.id)))
    throw Error('different tissue sets');
  return sweepSections(A,B,options);
}

module.exports = {sections,sweepSections,sweep};
