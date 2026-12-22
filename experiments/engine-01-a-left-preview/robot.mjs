// Synthetic exhibit. The command law and fixture dimensions below are invented.
// This module has no input for a file, an archive, a drive profile or a donor.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {fixed,inverse,mul,need} from '../engine-01-a-left-hip/basis.mjs';
import {digest} from '../engine-01-a-offline-player/archive.mjs';
import {calculate,slots} from './chain-view.mjs';

const {sin,cos,PI,atan2} = Math;
const translate=(x,y,z)=>new T.Matrix4().makeTranslation(x,y,z);
const place=(x,y,a=0,z=0)=>new T.Matrix4().makeRotationZ(a).setPosition(x,y,z);
const cross=translate(.012,-.008,0);
const minor=0.151;
const clock = Array.from({length:571},(_,i)=>{
  const elapsed=2*(Math.min(i,570-i)/285)**1.16;
  const row={t:i<=285?elapsed:4.5-elapsed,phase:i<=285?'descent':'ascent',
    pelvisDropMm:422*(1-cos(PI*elapsed/2))/2};
  if (i===285) row.holdUntil=2.5;
  return Object.freeze(row);
});

// Analytic two-bar leg with feet fixed on the synthetic floor. The upper body
// has separate arm/neck commands. All units and offsets belong only to the robot.
function pose(d) {
  const x=-.02-.292*d, y=1.001-.422*d, lean=-.065-.62*d;
  const leg=Math.hypot(x,y-.138);
  const proj=(leg*leg+.433**2-.454**2)/(2*leg), bend=Math.sqrt(.433**2-proj**2);
  const kx=(x*proj+(y-.138)*bend)/leg, ky=.138+((y-.138)*proj-x*bend)/leg;
  const local=(u,v)=>[x+u*cos(lean)-v*sin(lean),y+u*sin(lean)+v*cos(lean)];
  const shoulder=local(.004,.398), head=local(.048,.668);
  const shift=(p,a,l)=>[p[0]+l*sin(a),p[1]-l*cos(a)];
  const a=.18+1.31*d, b=.47+1.16*d;
  const elbow=shift(shoulder,a,.298), wrist=shift(elbow,b,.27);
  const mid=(u,v,r)=>place((u[0]+v[0])/2,(u[1]+v[1])/2,r);
  const hip=place(x,y,lean*.35);
  return {hip,pelvis:mul(hip,cross),torso:place(x,y,lean),head:place(...head,-.058-.107*d),
    shoulder:place(...shoulder),elbow:place(...elbow),wrist:place(...wrist,b),
    upper:mid(shoulder,elbow,a),fore:mid(elbow,wrist,b),ankle:place(0,.138),knee:place(kx,ky),
    foot:place(0,0),thigh:mid([kx,ky],[x,y],atan2(kx-x,y-ky)),
    shank:mid([0,.138],[kx,ky],-atan2(kx,ky-.138))};
}

async function syntheticDrive() {
  const rig=bindRig([{id:'chassis',restWorld:new T.Matrix4().toArray()},
    {id:'belt',parentId:'chassis',restWorld:cross.toArray()}]);
  const mirror=new T.Matrix4().makeScale(1,1,-1);
  const leg=m=>mul(m,translate(0,0,minor));
  const design=pose(.31);
  const reference=mul(inverse(design.pelvis),leg(design.thigh));
  const result=await calculate(clock,design.pelvis,reference,i=>{
    const k=pose(clock[i].pelvisDropMm/422);
    const world=composeMatrixPose(rig,new Map([['chassis',k.hip.elements]])).world;
    const thigh=leg(k.thigh);
    return {anchor:fixed(world.get('chassis')),pelvis:world.get('belt'),
      hip:mul(inverse(k.pelvis),thigh),knee:mul(mirror,inverse(thigh),leg(k.shank),mirror).toArray()};
  });
  return Object.freeze({...result,kind:'demo',sha:null});
}

function encode(array) {
  const a=new Uint8Array(array.buffer,array.byteOffset,array.byteLength);
  let s='';
  for (let i=0;i<a.length;i+=8192) s+=String.fromCharCode(...a.subarray(i,i+8192));
  return btoa(s);
}

export async function robot() {
  const drive=await syntheticDrive();
  const parts=[], geometry=[];
  const shell=(x,y,z,e=.7)=>{
    const g=new T.SphereGeometry(1,24,16), a=g.attributes.position.array;
    for (let i=0;i<a.length;i++) a[i]=Math.sign(a[i])*Math.abs(a[i])**e;
    return g.scale(x,y,z);
  };
  const pin=(r,w)=>new T.CylinderGeometry(r,r,w,24).rotateX(PI/2);
  const ring=(r,d)=>new T.TorusGeometry(r,d,8,28);
  const rod=(r,h)=>new T.CapsuleGeometry(r,h-2*r,5,20);
  function part(id,bone,group,g,x=0,y=0,z=0,both=false) {
    const vertices=g.getAttribute('position'), ix=g.getIndex();
    geometry.push({id,positionCount:vertices.count,positionsF32LE:encode(vertices.array),
      ...(ix?{indicesLE:encode(ix.array),indexCount:ix.count,indexBits:ix.array.BYTES_PER_ELEMENT*8}:{})});
    for (const sign of both?[1,-1]:[1]) {
      parts.push({id:id+(both?(sign===1?'-r':'-l'):''),geometry:id,mirrorZ:sign<0,group,
        support:bone==='foot',bone,offset:translate(x,y,z*sign)});
    }
    g.dispose();
  }
  function twins(...args) { part(...args,true); }
  part('chassis','hip','graphite',shell(.145,.082,.102).translate(-.028,.012,0));
  for (const s of [-1,1]) part(s<0?'port':'starboard','pelvis','porcelain',
    shell(.139,.078,.072).translate(.012,0,s*.122));
  for (let i=0;i<3;i++) part('fin'+i,'torso',i===1?'porcelainDark':'graphite',
    shell(.106,.018,.148),0,.096+.038*i);
  part('frame','torso','graphite',shell(.14,.197,.215),-.017,.329);
  part('carapace','torso','porcelain',shell(.155,.172,.235),.02,.35);
  part('panel','torso','graphite',shell(.016,.038,.061,.4),.172,.349);
  part('pulse','torso','cyan',shell(.008,.007,.038,.5),.188,.349);
  part('neck','torso','graphite',rod(.061,.188),.008,.538);
  part('collar','torso','brass',shell(.082,.014,.102),.007,.521);
  part('helmet','head','porcelain',shell(.143,.138,.154,.62));
  part('visor','head','visor',shell(.078,.079,.144,.58),.091,.005);
  part('chin','head','porcelainDark',shell(.052,.019,.076),.083,-.101);
  part('nape','head','graphite',shell(.029,.046,.074),-.127,-.019);
  twins('sensor','head','cyan',rod(.009,.043),.167,.009,.05);
  twins('speaker','head','graphite',pin(.057,.022),-.029,.004,.151);
  twins('cap','head','brass',pin(.044,.022),-.029,.004,.162);
  twins('trim','head','porcelain',ring(.027,.0036),-.029,.004,.174);
  twins('accent','torso','brass',shell(.05,.114,.09),.004,.36,.181);
  twins('inlay','torso','graphite',shell(.012,.08,.025),.101,.356,.20);
  for (const [joint,r,z] of [['shoulder',.096,.271],['elbow',.068,.271],
    ['knee',.088,minor],['ankle',.066,minor],['hip',.083,minor]]) {
    twins(joint+'-bearing',joint,'graphite',shell(r,r,r,1),0,0,z);
    twins(joint+'-plate',joint,'porcelainDark',pin(.84*r,.4*r),0,0,z+.64*r);
    twins(joint+'-edge',joint,'brass',ring(.63*r,.108*r),0,0,z+.86*r);
    twins(joint+'-plug',joint,'rubber',pin(.41*r,.3*r),0,0,z+.8*r);
    twins(joint+'-spindle',joint,'shell',pin(.215*r,.16*r),0,0,z+.91*r);
    for (const s of [-1,1]) twins(joint+'-bolt'+s,joint,'shell',pin(.057*r,.056*r),
      s*.28*r,0,z+.936*r);
  }
  twins('biceps','upper','porcelain',rod(.075,.252),0,0,.271);
  twins('arm-stripe','upper','shell',shell(.024,.072,.012),-.02,0,.338);
  twins('forearm','fore','shell',shell(.069,.121,.064),0,0,.271);
  twins('cuff','fore','porcelain',shell(.071,.023,.067),0,-.048,.271);
  twins('wrist','wrist','graphite',rod(.043,.112),0,0,.271);
  twins('grip','wrist','brass',shell(.058,.073,.048).toNonIndexed(),.004,-.07,.271);
  twins('thumb','wrist','graphite',rod(.024,.081),.047,-.065,.23);
  twins('finger','wrist','graphite',shell(.039,.018,.053),-.008,-.12,.271);
  twins('thigh','thigh','porcelain',shell(.098,.195,.094,.77),0,0,minor);
  twins('band','thigh','brass',shell(.019,.119,.013),.017,0,.235);
  twins('fitting','thigh','graphite',shell(.078,.038,.072),0,.118,minor);
  twins('shank','shank','graphite',rod(.065,.355),0,0,minor);
  twins('shin','shank','shell',shell(.067,.164,.082).translate(.039,.006,0),0,0,minor);
  twins('trim-calf','shank','brass',shell(.02,.076,.016),.027,.014,.223);
  twins('boot','foot','porcelain',shell(.174,.068,.095,.54),.068,.088,minor);
  twins('sole','foot','rubber',shell(.19,.022,.099,.42),.068,.037,minor);
  twins('toe','foot','brass',shell(.058,.034,.083),.201,.066,minor);
  twins('heel','foot','graphite',shell(.056,.038,.084),-.062,.071,minor);
  for (let i=0;i<13;i++) twins('tread'+i,'foot','rubber',new T.BoxGeometry(.017,.021,.146),
    -.094+.027*i,.0105,minor);

  const ids=['chassis','port','starboard','thigh-l','shin-l'];
  need(parts.length===160,'robot-count');
  const ordered=Array(160);
  ids.forEach((id,j)=>{ordered[slots[j]]=parts.find(p=>p.id===id);});
  const context=parts.filter(p=>!ids.includes(p.id));
  for (let i=0;i<160;i++) if (!ordered[i]) ordered[i]=context.shift();
  for (const g of geometry) {
    g.positionsSha256=await digest(Uint8Array.from(atob(g.positionsF32LE),c=>c.charCodeAt(0)));
  }
  const meshes=ordered.map(({id,geometry,group,mirrorZ,support})=>({id,geometry,group,mirrorZ,support}));
  const frames=clock.map(k=>{
    const joints=pose(k.pelvisDropMm/422);
    return {...k,matrices:ordered.map(p=>mul(joints[p.bone],p.offset).toArray())};
  });
  return {drive,input:{kind:'demo',geometry,meshes,frames,floorY:0,clockHash:drive.clock}};
}
