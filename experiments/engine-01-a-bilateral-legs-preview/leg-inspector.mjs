// Pick against the actual meshes in the current camera. Only change the
// materials of computed views. The recording and the two poses stay intact.
import {Box3,Raycaster,Vector2} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';

const el=id=>document.getElementById(id);
const titles={
  demo:['Носок','Подошва','Щиток 1','Щиток 2','Щиток 3','Пластина','Наконечник'],
  seek2:['Ладьевидная','Кубовидная','Медиальная клиновидная','Промежуточная клиновидная',
    'Латеральная клиновидная','Плюсневая кость','Группа фаланг']
};
const families={demo:['Корпус','Пластины','Наконечники'],seek2:['Предплюсна','Плюсна','Фаланги']};

export function inspector(canvas,camera,draw,fail) {
  const ray=new Raycaster(), ndc=new Vector2(), box=new Box3();
  let pair, sticky=null, pane=null, foot=false, right=false;
  const buttons=new Map();
  const safe=fn=>e=>{
    if (!pair) return;
    try {fn(e);} catch {fail('inspection');}
  };
  const active=()=>foot?(right?pair.rightDistal:pair.distal):pair.selectable;
  function label(r) {
    const i=r.slot-(r.side==='R'?4:25);
    const name=titles[pair.data.kind][Math.min(4,i)+(i>=5?1:0)+(i>=10?1:0)];
    return name+(r.ray?' · луч '+r.ray:'');
  }
  function describe() {
    const r=pair.entries.find(x=>x.slot===pair.selected);
    const a=r?label(r):right?'Правая стопа':'Левая стопа';
    const b=r?r.slot+'  /  '+r.id:'Наведите курсор или выберите ID';
    el('partTitle').textContent=a;
    el('partName').textContent=b;
    el('partHint').hidden=foot || !r;
    el('partHint').textContent=r?a+'   ·   '+b:'';
    for (const [id,button] of buttons) {
      button.classList.toggle('active',id===r?.slot);
      button.setAttribute('aria-pressed',String(id===sticky));
    }
  }
  function choose(slot,side=null) {
    if (pair.selected===slot && pane===side) return;
    pane=side;
    pair.inspect(slot);
    describe();
    draw();
  }
  function pick(x,y) {
    const rect=canvas.getBoundingClientRect(), w=Math.floor(rect.width/2);
    const self=x-rect.left, side=self<w?0:1, dx=self-(side?rect.width-w:0);
    if (dx<0 || dx>=w || !rect.height) return choose(sticky);
    ndc.set(2*dx/w-1,1-2*(y-rect.top)/rect.height);
    ray.setFromCamera(ndc,camera);
    const objects=side?pair.right:pair.left;
    const nearby=o=>ray.ray.intersectsBox(box.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld));
    if (!active().some(i=>nearby(objects[i]))) return choose(sticky);
    // Include occluders. Do not select an invisible ray through another bone.
    const hit=ray.intersectObjects(objects.filter(nearby),false)[0];
    const i=hit?objects.indexOf(hit.object):-1;
    if (!active().includes(i)) return choose(sticky);
    need(hit.object.name===pair.entries.find(r=>r.slot===i)?.id,'picked-id');
    choose(i,side);
  }
  canvas.addEventListener('pointermove',safe(e=>{
    if (e.buttons || e.pointerType==='touch') return choose(sticky);
    pick(e.clientX,e.clientY);
  }));
  canvas.addEventListener('pointerleave',safe(()=>choose(sticky)));
  canvas.addEventListener('pointerdown',safe(()=>choose(sticky)));
  document.addEventListener('keydown',safe(e=>{
    if (e.key==='Escape' && !el('guide').open) {
      sticky=null;choose(null);describe();
    }
  }));
  function mount(current) {
    pair=current;
    right=false;
  }
  function populate() {
    buttons.clear();
    const entries=pair.entries.filter(r=>r.side===(right?'R':'L'));
    need(entries.length===15,'inspector-count');
    el('inspector').setAttribute('aria-label',right?'Правая стопа':'Левая стопа');
    for (const j of [0,1,2]) {
      const group=el('ids'+j);
      const title=document.createElement('span');
      title.textContent=families[pair.data.kind][j];
      group.replaceChildren(title);
      for (const r of entries.slice(j*5,j*5+5)) {
        const b=document.createElement('button');
        const slot=r.slot;
        b.dataset.slot=slot;
        b.textContent=slot;
        b.title=label(r)+' · '+r.id;
        b.setAttribute('aria-label',slot+' · '+b.title);
        b.onpointerenter=safe(()=>choose(slot));
        b.onpointerleave=safe(()=>choose(sticky));
        b.onfocus=safe(()=>choose(slot));
        b.onblur=safe(()=>choose(sticky));
        b.onclick=safe(()=>{
          sticky=sticky===slot?null:slot;
          choose(sticky);
          describe();
        });
        buttons.set(slot,b);
        group.appendChild(b);
      }
    }
    describe();
  }
  function select(view) {
    if (view==='custom') return;
    sticky=null;
    pair.inspect(null);
    pane=null;
    right=view==='rFoot';
    foot=right || view==='foot';
    if (foot) populate();
    el('inspector').hidden=!foot;
    document.querySelector('.legend').hidden=foot;
    describe();
  }
  function clear() {
    pair=null;
    sticky=null;
    pane=null;
    foot=right=false;
    buttons.clear();
    for (const j of [0,1,2]) el('ids'+j).replaceChildren();
    el('inspector').hidden=el('partHint').hidden=true;
    document.querySelector('.legend').hidden=false;
  }
  return {mount,select,clear,get state() {
    const r=pair.entries.find(x=>x.slot===pair.selected);
    return {side:r?.side??null,slot:r?.slot??null,id:r?.id??null,ray:r?.ray??null,pane,sticky,
      accent:r && pair.highlighted?pair.right[r.slot].material.isMeshBasicMaterial===true:false};
  }};
}
