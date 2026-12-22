import {clockDigest, digest} from './archive.mjs';

// Original, dimensionless design for checking the player. No donor samples.
export async function demoInput(T) {
  const meshes = [], geometry = [], placements = [];
  const {sin, cos, PI, atan2} = Math;
  const base64 = a => {
    const b = new Uint8Array(a.buffer, a.byteOffset, a.byteLength);
    let text = '';
    for (let i = 0; i < b.length; i += 8192) text += String.fromCharCode(...b.subarray(i, i + 8192));
    return btoa(text);
  };
  const shape = (x, y, z, exponent = .72) => {
    const g = new T.SphereGeometry(1, 28, 18);
    const a = g.getAttribute('position').array;
    for (let i = 0; i < a.length; i++) a[i] = Math.sign(a[i]) * Math.abs(a[i]) ** exponent;
    return g.scale(x, y, z);
  };
  const capsule = (r, length, depth = 1) =>
    new T.CapsuleGeometry(r, length - 2*r, 6, 24).scale(1, 1, depth);
  const disc = (r, width) => new T.CylinderGeometry(r, r, width, 32).rotateX(PI / 2);
  const ring = (r, tube) => new T.TorusGeometry(r, tube, 8, 32);
  const add = (key, parent, group, g, x, y, z, pair = false, uint32 = false) => {
    const xyz = g.getAttribute('position').array;
    const record = {id: key, positionsF32LE: base64(xyz), positionCount: xyz.length / 3};
    if (g.index) {
      const indices = uint32 ? new Uint32Array(g.index.array) : g.index.array;
      Object.assign(record, {indicesLE: base64(indices), indexBits: indices.BYTES_PER_ELEMENT * 8,
        indexCount: indices.length});
    }
    geometry.push(record);
    for (const side of pair ? [1, -1] : [1]) {
      meshes.push({id: key + (pair ? (side > 0 ? '-r' : '-l') : ''), geometry: key, mirrorZ: side < 0, group});
      const offset = new T.Matrix4().makeTranslation(x, y, z * side);
      placements.push(joints => joints[parent].clone().multiply(offset).toArray());
    }
    g.dispose();
  };

  add('chassis', 'hip', 'graphite', shape(.136, .097, .209), 0, 0, 0);
  add('belt', 'hip', 'brass', shape(.144, .035, .214), 0, .037, 0);
  add('pelvis', 'hip', 'porcelain', shape(.147, .081, .191), .014, -.008, 0);
  add('lumbar', 'torso', 'rubber', capsule(.089, .25, 1.6), 0, .13, 0);
  for (let i = 0; i < 3; i++)
    add('rib-' + i, 'torso', 'porcelainDark', shape(.105, .012, .147), 0, .105+i*.032, 0);
  add('frame', 'torso', 'graphite', shape(.142, .198, .228), -.018, .337, 0);
  add('breastplate', 'torso', 'porcelain', shape(.154, .177, .24), .02, .353, 0);
  add('stripe', 'torso', 'brass', shape(.055, .117, .095), .003, .36, .182, true);
  add('core', 'torso', 'graphite', shape(.015, .039, .059, .5), .171, .36, 0);
  add('pulse', 'torso', 'cyan', shape(.006, .007, .036, .52), .186, .36, 0);
  add('neck', 'torso', 'graphite', capsule(.062, .18), .01, .529, 0);
  add('helmet', 'head', 'porcelain', shape(.143, .135, .151, .63), 0, 0, 0);
  add('glass', 'head', 'visor', shape(.072, .081, .143, .63), .09, .003, 0);
  add('sensor', 'head', 'cyan', capsule(.009, .041), .162, .007, .047, true);
  add('audio', 'head', 'graphite', disc(.059, .022), -.028, .001, .149, true);
  add('cap', 'head', 'brass', disc(.045, .022), -.028, .001, .159, true);
  add('trim', 'head', 'porcelain', ring(.026, .004), -.028, .001, .17, true);

  for (const [joint, r, z] of [['shoulder', .094, .269], ['elbow', .067, .269],
    ['knee', .087, .151], ['ankle', .063, .151], ['hip', .084, .151]]) {
    add(joint + '-joint', joint, 'graphite', shape(r,r,r,1), 0, 0, z, true);
    add(joint + '-cover', joint, 'porcelainDark', disc(.83*r,.4*r), 0, 0, z+.64*r, true);
    add(joint + '-edge', joint, 'brass', ring(.62*r,.108*r), 0, 0, z+.86*r, true);
    add(joint + '-pin', joint, 'rubber', disc(.4*r,.3*r), 0, 0, z+.8*r, true);
  }
  add('upper-arm', 'upper', 'porcelain', capsule(.075,.255), 0,0,.269,true);
  add('forearm', 'fore', 'shell', shape(.072,.126,.066), 0,0,.269,true,true);
  add('wrist', 'wrist', 'graphite', capsule(.045,.116), 0,0,.269,true);
  add('grip', 'wrist', 'brass', shape(.062,.082,.051).toNonIndexed(), .01,-.07,.269,true);
  add('thumb', 'wrist', 'graphite', capsule(.024,.089), .047,-.068,.226,true);
  add('thigh', 'thigh', 'porcelain', shape(.099,.194,.09,.78), 0,0,.151,true);
  add('quad-trim', 'thigh', 'brass', shape(.018,.121,.015), .016,0,.232,true);
  add('shank', 'shank', 'graphite', capsule(.069,.362), 0,0,.151,true);
  add('shin', 'shank', 'shell', shape(.069,.159,.08), .04,.006,.151,true);
  add('shoe', 'foot', 'porcelain', shape(.176,.073,.092,.57), .067,.083,.151,true);
  add('sole', 'foot', 'rubber', shape(.188,.028,.099,.46), .069,.029,.151,true);
  add('toe', 'foot', 'brass', shape(.057,.036,.083), .202,.066,.151,true);
  for (const g of geometry) g.positionsSha256 = await digest(Uint8Array.from(atob(g.positionsF32LE), c => c.charCodeAt(0)));

  function pose(d) {
    const place = (x,y,a = 0) => new T.Matrix4().makeRotationZ(a).setPosition(x,y,0);
    const shift = (p,a,l) => [p[0]+l*sin(a), p[1]-l*cos(a)];
    const midpoint = (a,b,r) => place((a[0]+b[0])/2,(a[1]+b[1])/2,r);
    const x = -.02-.292*d, y = 1.001-.422*d, lean = -.065-.62*d;
    const leg = Math.hypot(x, y-.138);
    const proj = (leg*leg + .433**2 - .454**2)/(2*leg);
    const offset = Math.sqrt(.433**2 - proj**2);
    const kx = (x*proj+(y-.138)*offset)/leg, ky = .138+((y-.138)*proj-x*offset)/leg;
    const base = place(x,y,lean);
    const local = (u,v) => [x+u*cos(lean)-v*sin(lean),y+u*sin(lean)+v*cos(lean)];
    const shoulder = local(.004,.398), head = local(.048,.668);
    const a = .15+1.29*d, b = .47+1.16*d;
    const elbow = shift(shoulder,a,.298), wrist = shift(elbow,b,.27);
    return {
      hip: place(x,y,lean*.35), torso: base, head: place(...head,-.058-.107*d),
      shoulder: place(...shoulder), elbow: place(...elbow),
      upper: midpoint(shoulder,elbow,a), fore: midpoint(elbow,wrist,b), wrist: place(...wrist,b),
      ankle: place(0,.138), knee: place(kx,ky), foot: place(0,0),
      thigh: midpoint([kx,ky],[x,y],atan2(kx-x,y-ky)),
      shank: midpoint([0,.138],[kx,ky],-atan2(kx,ky-.138))
    };
  }
  const frames = Array.from({length: 33}, (_, i) => {
    const fraction = Math.min(i,32-i)/16, elapsed = 2*fraction**1.16;
    const d = (1-cos(PI*elapsed/2))/2, joints = pose(d);
    const row = {t:i <= 16 ? elapsed : 4.5-elapsed, phase:i <= 16 ? 'descent' : 'ascent',
      pelvisDropMm:422*d, matrices:placements.map(fn => fn(joints))};
    if (i === 16) row.holdUntil = 2.5;
    return row;
  });
  return {kind:'demo', geometry, meshes, frames, floorY:0, clockHash:await clockDigest(frames)};
}
