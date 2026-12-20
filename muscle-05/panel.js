// Presentation only. The caller owns the original seek2 time and camera.
(() => {
  'use strict';
  const help = Object.freeze({
    RF: 'общий объём без разделения проксимальных головок',
    VL: 'наружная сторона бедра',
    VM: 'внутренняя сторона бедра',
    VI: 'глубже прямой мышцы',
  });
  window.createM05Panel = (container, heads, refresh, {ligamentAvailable=false}={}) => {
    const ids = heads.map(entry=>entry.id);
    const vasti = ids.filter(k=>k!=='RF');
    const all = new Set(ids);
    if (!ids.length || all.size!==ids.length || heads.some(h=>!Object.hasOwn(help,h.id) || !h.name || h.group!=='quadriceps'))
      throw Error('Состав слоя не распознан');
    let shown = new Set(ids), detail = false, ligament = ligamentAvailable;
    const buttons = [];
    function node(tag,parent,text,cls) {
      const n = document.createElement(tag);
      if (text) n.textContent = text;
      if (cls) n.className = cls;
      parent.append(n);
      return n;
    }
    function group(parent,cls,name) {
      const g = node('div',parent,'',cls);
      g.setAttribute('role','group');
      g.setAttribute('aria-label',name);
      return g;
    }
    function button(parent,id,label,handle,pressed) {
      const b = node('button',parent,label);
      b.id='m05-'+id;
      b.type='button';
      b.addEventListener('click',()=>{handle(); sync(); refresh();});
      buttons.push([b,pressed]);
      return b;
    }
    function choose(parent,id,label,items) {
      return button(parent,id,label,()=>{shown=new Set(items);},
        ()=>shown.size===items.length && items.every(i=>shown.has(i)));
    }
    container.classList.add('m05');
    const bar = node('div',container,'','m05-bar');
    const groups = group(bar,'m05-groups','Видимые мышцы');
    choose(groups,'all',ids.includes('RF')?'Квадрицепс':'Все широкие',ids);
    if (!ids.includes('RF') && ['VL','VM','VI'].every(k=>all.has(k)))
      choose(groups,'sides','VL + VM',['VL','VM']);
    if (vasti.length && vasti.length!==ids.length) choose(groups,'vasti','Широкие',vasti);
    choose(groups,'off','Скелет',[]);
    const view = group(bar,'m05-views','Кадрирование');
    button(view,'whole','Весь рост',()=>{detail=false;},()=>!detail);
    button(view,'close','Правое бедро',()=>{detail=true;},()=>detail);
    const list = group(container,'m05-heads','Квадрицепс справа');
    for (const {id,color,name} of heads) {
      const row=node('div',list,'','m05-head');
      const short=name.split(' ')[0];
      const toggle=button(row,'toggle-'+id,short,()=>{
        if (shown.has(id)) shown.delete(id);
        else shown.add(id);
      },()=>shown.has(id));
      toggle.title=name+' · '+id;
      toggle.setAttribute('aria-label',name+' · '+id);
      toggle.style.setProperty('--swatch',color);
      const single=choose(row,'solo-'+id,'Соло',[id]);
      single.title='Оставить только '+id;
      single.setAttribute('aria-label',single.title);
    }
    const foot=node('div',container,'','m05-foot');
    const ligamentButton=button(foot,'ligament',
      ligamentAvailable ? 'Связка надколенника' : 'Связка надколенника · путь отложен',
      ()=>{ligament=!ligament;},()=>shown.size>0 && ligament);
    const status=node('span',foot);
    status.setAttribute('role','status');
    function read() {
      return {shown:ids.filter(i=>shown.has(i)),detail,ligament:ligament && shown.size>0};
    }
    function sync() {
      for (const [b,current] of buttons) b.setAttribute('aria-pressed',String(current()));
      const active=read().shown;
      ligamentButton.disabled=!ligamentAvailable || !active.length;
      status.textContent=active.length===1 ? active[0]+' · '+help[active[0]] :
        active.length ? 'Показано '+active.length+' из '+ids.length+' · «Соло» оставит одну мышцу' :
        'Слой выключен · исходный скелет B';
    }
    sync();
    return read;
  };
})();
