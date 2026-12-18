'use strict';
(async () => {
  const $ = id => document.getElementById(id);
  const icon = name => '<svg aria-hidden="true"><use href="#i-'+name+'"/></svg>';
  const clamp = (v,a,b) => Math.max(a, Math.min(b,v));
  const fmt = (n,d=2) => n.toFixed(d).replace('.',',');
  const ready = text => { $('loading').textContent=text; };
  const require = (ok,reason) => { if (!ok) throw Error(reason); };
  try {
    const T = window.THREE, payload=$('model');
    require(T, 'Библиотека 3D недоступна.');
    require(window.crypto?.subtle, 'Для проверки файла откройте страницу через serve.py на этом компьютере.');
    const raw = new TextEncoder().encode(payload.textContent);
    async function digest(bytes) {
      const check=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
      return Array.from(check,b=>b.toString(16).padStart(2,'0')).join('');
    }
    require(await digest(raw)===payload.dataset.sha256, 'Неверный хеш локальных данных.');
    const data = JSON.parse(payload.textContent);
    const {layer,frames,bodies,meshes}=data;
    const ids=Object.keys(layer.profiles);
    const edge=layer.shared.achilles;
    const chain=['achilles',...edge.members];
    require(layer.schema==='muscle-03/display-only-v1' && layer.side==='R' && layer.units==='m' &&
      frames.length===309 && frames[154].t===2 && frames[154].holdUntil===2.5 && frames.at(-1).t===4.5 &&
      meshes.length===21 && meshes.every(m=>m.side==='R' && m.id===m.mesh+'-r' && bodies.includes(m.body)),
      'Не совпадают сторона, единицы или версия.');
    require(ids.length===6 && edge.members.length===3 && edge.path.join('/')==='join/heel' &&
      edge.members.every(id=>JSON.stringify(layer.profiles[id].at(-1))===JSON.stringify(layer.profiles.achilles[0])),
      'Нарушена связь с общим ахилловым путём.');

    const meta = {
      soleus: {code:'SOL',title:'Камбаловидная',subtitle:'Глубже икроножной',color:'#ad365f',label:'Камбаловидная',
        form:'широкая условная оболочка по ориентирам обеих костей голени.',
        fix:'не проверены. p0–p3 — области поиска, p4/p5 не выделяют SOL.',
        link:'SOL + GM + GL → общий ахиллов путь', anchor:.64},
      gastroc_med: {code:'GM',title:'Медиальная головка',subtitle:'Икроножная',color:'#c54831',label:'Медиальная',
        form:'условный профиль от внутренней стороны бедренной кости вдоль голени.',
        fix:'не проверены. Верхний ориентир движется с бедром.',
        link:'GM → общий узел с GL и SOL → пятка', anchor:.4},
      gastroc_lat: {code:'GL',title:'Латеральная головка',subtitle:'Икроножная',color:'#c47724',label:'Латеральная',
        form:'условный профиль от наружной стороны бедренной кости вдоль голени.',
        fix:'не проверены. Движение через колено задано направляющими.',
        link:'GL → общий узел с GM и SOL → пятка', anchor:.34},
      tibialis_ant: {code:'TA',title:'Передняя большеберцовая',subtitle:'Передняя группа',color:'#087e83',label:'Передняя',
        form:'условная оболочка спереди и снаружи от большеберцовой кости.',
        fix:'не проверены. У стопы один ориентир на общем блоке forefoot.',
        link:'Отдельный путь · Без связи с Ахиллом', anchor:.32},
      tibialis_post: {code:'TP',title:'Задняя большеберцовая',subtitle:'Глубокая задняя группа',color:'#6653ac',label:'Задняя · глубоко',
        form:'условная глубокая оболочка с поворотом за внутренней лодыжкой.',
        fix:'не проверены. Показана одна ветвь к ладьевидной кости.',
        link:'Отдельный путь · Без связи с Ахиллом', anchor:.27},
      achilles: {code:'ACH',title:'Ахиллов путь',subtitle:'Общий для GM, GL, SOL',color:'#94703d',label:'Ахиллов путь',
        form:'один условный отрезок с объёмной оболочкой от узла до пятки.',
        fix:'не проверены. Полосы p4/p5 не подтверждают отдельное прикрепление SOL.',
        link:edge.members.map(k=>({gastroc_med:'GM',gastroc_lat:'GL',soleus:'SOL'})[k]).join(' + ')+' → join → heel · Доли не заданы',anchor:.5}
    };
    const order = Object.keys(meta);
    require(order.every(id=>layer.status[id].shape==='conditional_hull' &&
      layer.status[id].attachments==='synthetic' && layer.status[id].force==='none'),
      'Не подтверждён статус оболочек.');
    const viewport=$('view'), stage=$('stage');
    $('provenance').textContent='Правая сторона · 21 сетка · 309 ключей · 4,5 с. Скелет c06 '+data.base+
      '. Движение '+data.source+'. Объект кадров '+data.blob+'.';
    $('info').onclick=()=>$('about').showModal();
    $('close').onclick=()=>$('about').close();
    $('about').onclick=e=>{if (e.target===$('about') && e.clientX<$('about').getBoundingClientRect().left) $('about').close();};
    const scene=new T.Scene();
    const camera=new T.OrthographicCamera(-1,1,1,-1,.03,10);
    const renderer=new T.WebGLRenderer({antialias:true,alpha:true, powerPreference:'high-performance'});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
    renderer.setClearColor(0x000000,0);
    const canvas=renderer.domElement;
    canvas.setAttribute('aria-label','3D-модель правой голени. Перетащите для вращения.');
    canvas.addEventListener('webglcontextlost',e=>{
      e.preventDefault(); $('loading').hidden=false;
      ready('Браузер приостановил WebGL. Обновите страницу для повторной загрузки.');
    });
    stage.appendChild(canvas);
    const controls=new T.OrbitControls(camera,canvas);
    controls.enablePan=false;
    controls.rotateSpeed=.78;
    controls.zoomSpeed=.85;
    controls.minZoom=.48;
    controls.maxZoom=5;
    const v3=(...a)=>new T.Vector3(...a);
    const mat=()=>new T.Matrix4();
    const hemi = new T.HemisphereLight(0xfffcf5,0xc3d4e0,1.56);
    scene.add(hemi);
    function light(color,strength,x,y,z) {
      const l=new T.DirectionalLight(color,strength);
      l.position.set(x,y,z);
      camera.add(l);
    }
    light(0xfff6ec,2.08,-3,5,3);
    light(0xc7e6ff,.59,4,2,1);
    light(0xfff4e5,1.52,1,3,-3);
    scene.add(camera);
    const decode = base64 => {
      const s=atob(base64), u=new Uint8Array(s.length);
      for (let i=0; i<s.length; i++) u[i]=s.charCodeAt(i);
      return u.buffer;
    };
    const boneMaterial = new T.MeshStandardMaterial({color:0xe0d6c2,roughness:.78,metalness:0,side:T.DoubleSide});
    const bones=meshes.map(row=>{
      const geo=new T.BufferGeometry();
      const indices=row.width===2 ? new Uint16Array(decode(row.faces)) : new Uint32Array(decode(row.faces));
      require(indices.length===row.vertices,'Повреждены индексы кости.');
      geo.setAttribute('position',new T.BufferAttribute(new Float32Array(decode(row.xyz)),3));
      geo.setIndex(new T.BufferAttribute(indices,1));
      geo.computeVertexNormals();
      geo.computeBoundingSphere();
      const mesh=new T.Mesh(geo,boneMaterial);
      mesh.name=row.id;
      mesh.matrixAutoUpdate=false;
      scene.add(mesh);
      return mesh;
    });
    // Validate the actual indexed Three.js buffers in the original c06 triangle order.
    // The diagnostic returns only identifiers and hashes, never vertex arrays.
    window.getMuscle03BoneHashes = async () => {
      const hashes={};
      for (const bone of bones) {
        const positions=bone.geometry.attributes.position.array;
        const xyz=new Uint32Array(positions.buffer,positions.byteOffset,positions.length);
        const ix=bone.geometry.index.array;
        const restored=new Uint32Array(ix.length*3);
        for (let i=0; i<ix.length; i++) {
          const src=3*ix[i], dst=3*i;
          restored[dst]=xyz[src];
          restored[dst+1]=xyz[src+1];
          restored[dst+2]=xyz[src+2];
        }
        hashes[bone.name]=await digest(restored);
      }
      return hashes;
    };
    const hashes=await window.getMuscle03BoneHashes();
    require(meshes.every(m=>m.sha256===hashes[m.id]),'Не совпадает контрольная сумма кости.');
    const skin = {}, visible = new Set(ids);
    const materials = id => {
      const color=id==='achilles' ? 0xe5bf80 : meta[id].color;
      const m=new T.MeshPhongMaterial({color,shininess:27,specular:0x291b18});
      // Subtle longitudinal striation and pale ends are purely visual.
      m.onBeforeCompile = shader => {
        shader.vertexShader='attribute vec4 fibre; varying vec4 layerUV;\n'+shader.vertexShader.replace(
          '#include <begin_vertex>','#include <begin_vertex>\nlayerUV=fibre;');
        shader.fragmentShader='varying vec4 layerUV;\n'+shader.fragmentShader.replace(
          '#include <color_fragment>',`#include <color_fragment>
          float s=atan(layerUV.y,layerUV.x);
          float a=layerUV.z;
          float band=layerUV.w;
          float twist=s+0.13*sin(6.283*a+1.3*s)+0.06*sin(5.0*a-4.0*s);
          float attenuation=1.-smoothstep(.035,.12,fwidth(s));
          float grain=.09*sin(41.*twist+3.*a)+.038*sin(65.*twist+a)+.10*cos(12.*twist);
          diffuseColor.rgb *= 1.0+grain*attenuation;
          diffuseColor.rgb = mix(diffuseColor.rgb,vec3(.94,.75,.48)*(1.+.54*grain*attenuation),band*.68);
          `);
      };
      return m;
    };
    for (const id of ids) {
      const part=makeSkin(T,layer,id);
      const mesh=new T.Mesh(part.geometry,materials(id));
      mesh.name=id;
      scene.add(mesh);
      skin[id]={...part,mesh};
    }

    // A translucent floor cue anchored to a visual foot box, without any load model.
    const stamp=document.createElement('canvas');
    stamp.width=stamp.height=128;
    const ctx=stamp.getContext('2d'), fade=ctx.createRadialGradient(64,64,0,64,64,64);
    fade.addColorStop(0,'rgba(33,53,53,.23)');fade.addColorStop(.55,'rgba(33,53,53,.11)');fade.addColorStop(1,'rgba(33,53,53,0)');
    ctx.fillStyle=fade;ctx.fillRect(0,0,128,128);
    const shadow=new T.Mesh(new T.PlaneGeometry(.37,.18),new T.MeshBasicMaterial({
      map:new T.CanvasTexture(stamp),transparent:true,depthWrite:false,side:T.DoubleSide}));
    shadow.rotation.x=-Math.PI/2;
    scene.add(shadow);

    const matrices=Object.fromEntries(bodies.map(name=>[name,mat()]));
    const keys=frames.map(f=>f.matrices.map(raw=>{
      const matrix=mat().fromArray(raw), p=v3(), q=new T.Quaternion(), s=v3();
      matrix.decompose(p,q,s);
      return {matrix,p,q,s};
    }));
    const kneeLocal=v3(...data.knee0).applyMatrix4(keys[0][bodies.indexOf('tibia')].matrix.clone().invert());
    const p=v3(),q=new T.Quaternion(),s=v3(),knee=v3(),focus=v3(),foot=v3(),hip=v3(),offset=v3();
    const height=layer.scale*100, last=frames.length-1, end=frames[last].t;
    let time=0,index=0,alpha=0,playing=false,loop=false,speed=1,stamp0=0,startTime=0;
    let selected='soleus', full=false, showNames=true, ghost=false, currentView='overview', suspended=true;
    let W=0,H=0;
    const views={overview:[-1,.2,.68],back:[-1,0,0],front:[1,0,0],lateral:[0,0,1],medial:[0,0,-1]};
    const pressed=(b,on)=>b.setAttribute('aria-pressed',String(on));
    const setViewButtons=()=>document.querySelectorAll('[data-view]').forEach(b=>pressed(b,currentView===b.dataset.view));

    function pose(t) {
      time=clamp(t,0,end);
      let i=0;
      while(i<last && frames[i+1].t<=time) i++;
      const a=frames[i], j=Math.min(last,i+1), b=frames[j], start=a.holdUntil??a.t;
      alpha=(j===i || time<=start) ? 0 : (time-start)/(b.t-start);
      index=i;
      bodies.forEach((name,h)=>{
        const m=matrices[name], x=keys[i][h],y=keys[j][h];
        if (!alpha || x.matrix.equals(y.matrix)) m.copy(x.matrix);
        else m.compose(p.lerpVectors(x.p,y.p,alpha),q.slerpQuaternions(x.q,y.q,alpha),s.lerpVectors(x.s,y.s,alpha));
      });
      bones.forEach((mesh,k)=>{
        mesh.matrix.copy(matrices[meshes[k].body]);
        mesh.matrixWorldNeedsUpdate=true;
      });
      ids.forEach(id=>skin[id].update(matrices));
      knee.copy(kneeLocal).applyMatrix4(matrices.tibia);
      foot.copy(bones[3].geometry.boundingSphere.center).applyMatrix4(matrices.calcaneus)
          .lerp(v3().copy(bones[12].geometry.boundingSphere.center).applyMatrix4(matrices.forefoot),.6);
      shadow.position.copy(foot);
      shadow.position.y=data.floor;
      // Move the orbit target only, never the world matrices.
      focus.lerpVectors(knee,foot,.47);
      if (full) {
        hip.copy(bones[19].geometry.boundingSphere.center).applyMatrix4(matrices.femur);
        focus.lerp(hip,.54);
      } else {
        focus.x=.7*focus.x+.3*knee.x;
      }
      offset.subVectors(focus,controls.target);
      controls.target.copy(focus);camera.position.add(offset);
      $('seek').value=String(time);
      $('seek').parentElement.style.setProperty('--played',(100*time/end)+'%');
      $('time').value=fmt(time)+' с';
      $('frame').value='Ключ '+(index+1)+' / '+frames.length;
      $('knee').value=fmt(a.knee+(b.knee-a.knee)*alpha,1)+'°';
      $('phase').textContent=time===0||time===end ? 'Стойка' : time<2 ? 'Спуск' : time<=2.5 ? 'Удержание' : 'Подъём';
      $('prev').disabled=time===0;
      $('next').disabled=time===end;
      draw();
    }

    const ui={};
    for(const id of order) {
      const {title,subtitle,code,color,label}=meta[id];
      const row=document.createElement('div');
      row.dataset.layer=id; row.className='row'; row.style.setProperty('--color',color);
      row.innerHTML='<button class="eye" aria-label="Показать или скрыть — '+title+'"></button>'+
        '<button class="select" aria-label="Описание — '+title+'"><i class="swatch"></i><span><strong>'+title+'</strong><em>'+code+' · '+subtitle+'</em></span></button>'+
        '<button class="solo" aria-label="Только — '+title+'">Только</button>';
      $('layers').appendChild(row);
      const [eye,select,solo]=row.querySelectorAll('button');
      const tag=document.createElement('button');
      tag.className='label';tag.dataset.tag=id;tag.style.setProperty('--color',color);
      tag.innerHTML='<b>'+code+'</b><span>'+label+'</span>';
      tag.setAttribute('aria-label','Описание — '+title);
      tag.title=title;
      $('labels').appendChild(tag);
      const line=document.createElementNS('http://www.w3.org/2000/svg','g');
      line.innerHTML='<path stroke="'+color+'" opacity=".73"/><circle r="3.6" stroke="white" fill="'+color+'"/>';
      $('leaders').appendChild(line);
      if (id==='tibialis_post') line.firstChild.setAttribute('stroke-dasharray','4 3');
      ui[id]={row,eye,select,solo,tag,line};
      eye.onclick=()=>{
        if (visible.delete(id)) {
          if(selected===id) selected=order.find(k=>visible.has(k))||id;
        } else {visible.add(id);selected=id;}
        refresh();
      };
      select.onclick=tag.onclick=()=>{
        selected=id;
        visible.add(id);
        refresh();
        if (window.innerWidth<=880 && document.activeElement===tag) {
          $('inspector').scrollIntoView({block:'nearest',behavior:'smooth'});
        }
      };
      solo.onclick=()=>{
        const again=visible.size===1 && visible.has(id);
        selected=id;
        visible.clear();
        (again?ids:[id]).forEach(k=>visible.add(k));
        refresh();
      };
    }
    function translucency(material, opacity) {
      const transparent=opacity<1;
      if (material.transparent!==transparent) {
        material.transparent=transparent;
        material.depthWrite=!transparent;
        material.needsUpdate=true;
      }
      material.opacity=opacity;
    }
    function refresh() {
      if (!visible.size) ghost=false;
      $('ghost').disabled=!visible.size;
      pressed($('ghost'),ghost);
      translucency(boneMaterial,ghost ? .19 : 1);
      for (const id of ids) {
        const item=ui[id], on=visible.has(id), active=on && id===selected;
        const only=on && visible.size===1;
        skin[id].mesh.visible=on;
        translucency(skin[id].mesh.material,ghost && !active ? .13 : 1);
        item.row.classList.toggle('selected',active);
        item.row.classList.toggle('off',!on);
        item.eye.innerHTML=icon(on?'eye':'hide');
        pressed(item.eye,on);
        pressed(item.solo,only);
        item.solo.textContent=only?'Вернуть':'Только';
        item.solo.setAttribute('aria-label',only?'Вернуть все слои':'Только — '+meta[id].title);
        pressed(item.tag,active);
        item.tag.hidden=!showNames || !on;
        item.line.style.display=showNames && on ? '' : 'none';
      }
      pressed($('all'),visible.size===6);
      pressed($('bones'),!visible.size);
      pressed($('chain'),visible.size===chain.length && chain.every(id=>visible.has(id)));
      $('counter').textContent=visible.size+' из 6';
      const info=meta[selected];
      $('inspector').style.setProperty('--color',info.color);
      $('inspector').innerHTML=visible.size ?
        '<h3><b>'+info.code+'</b>'+info.title+'</h3>'+
        '<p><strong>Форма</strong> — '+info.form+'</p>'+
        '<p><strong>Крепления</strong> — условные, '+info.fix+'</p>'+
        '<p><strong>Сила</strong> — не рассчитана.</p>'+
        '<p class="relation">'+info.link+'</p>' :
        '<h3>Скелет правой ноги</h3><p>Показана 21 сетка c06. Положение костей и шкала времени сохранены.</p>'+
        '<p>Нажмите «Все» для совместного показа или «Только» для отдельного слоя.</p>';
      draw();
    }
    $('all').onclick=()=>{ghost=false;ids.forEach(id=>visible.add(id));refresh();};
    $('bones').onclick=()=>{visible.clear();refresh();};
    $('chain').onclick=()=>{
      ghost=false;
      selected='achilles';
      visible.clear();
      chain.forEach(id=>visible.add(id));
      refresh();
    };
    $('ghost').onclick=()=>{ghost=!ghost;refresh();};
    $('tags').onclick=()=>{showNames=!showNames;pressed($('tags'),showNames);refresh();};

    function annotate() {
      const endpoints=$('junction');
      endpoints.style.display=showNames && visible.has('achilles') && (!ghost || selected==='achilles') ? '' : 'none';
      if (!showNames) return;
      skin.achilles.controls.forEach((point,i)=>{
        const dot=endpoints.children[i], at=point.clone().project(camera);
        dot.setAttribute('cx',(1+at.x)*W/2);
        dot.setAttribute('cy',(1-at.y)*H/2);
      });
      const sides=[[],[]];
      const backBias=v3().subVectors(camera.position,controls.target).normalize();
      const nearSide=backBias.x<0 ? 1:0;
      const hand={soleus:1-nearSide,achilles:nearSide,gastroc_med:1-nearSide,gastroc_lat:nearSide,
                  tibialis_ant:nearSide,tibialis_post:1-nearSide};
      if (Math.abs(backBias.z)>.78) {
        const back=backBias.z>0 ? 0 : 1;
        Object.assign(hand, {gastroc_med:back,gastroc_lat:back,soleus:back,
                            achilles:back,tibialis_ant:1-back,tibialis_post:1-back});
      }
      for (const id of visible) {
        const part=skin[id], item=ui[id], g=meta[id], at=Math.round(g.anchor*part.count);
        const point=part.centers[at].clone().project(camera);
        const x=(1+point.x)*W/2,y=(1-point.y)*H/2;
        const inFrame=(!ghost || selected===id) && x>=0&&x<W&&y>0&&y<H;
        item.tag.hidden=!inFrame;
        item.line.style.display=inFrame?'':'none';
        if(!inFrame) continue;
        const side=hand[id];
        sides[side].push({item,x,y,side,id});
      }
      for(const list of sides) {
        list.sort((a,b)=>a.y-b.y);
        const top=W>640?90:100;
        let bottom=H-72;
        for(const row of [...list].reverse()) {
          row.y0=Math.min(bottom,row.y);
          bottom=row.y0-40;
        }
        let yMin=top;
        for(const row of list) {
          const {item,x,y,side}=row;
          const w=item.tag.offsetWidth,h=item.tag.offsetHeight;
          const space=(W<600 ? .32 : .24)*W;
          const rightLimit= W - (y>H-200 && W>600?65:18);
          const edge=side ? Math.min(rightLimit-w,W/2+space) : Math.max(18+w,W/2-space);
          const x0=side?edge:edge-w, y0=Math.max(row.y0,yMin);
          yMin=y0+40;
          item.tag.style.transform='translate('+Math.round(x0)+'px,'+Math.round(y0-h/2)+'px)';
          const dot=item.line.lastChild;
          dot.setAttribute('cx',x);
          dot.setAttribute('cy',y);
          item.line.firstChild.setAttribute('d','M'+x+' '+y+' L'+(edge+(side?-18:18))+' '+y0+' H'+edge);
        }
      }
    }
    function draw() {
      if(suspended||!W||!H) return;
      renderer.render(scene,camera);
      annotate();
    }
    function resize() {
      W=viewport.clientWidth; H=viewport.clientHeight;
      if(!W||!H) return;
      const span=height*(full?2.37:1.48)*Math.max(1,(full?1.12:.86)*H/W);
      camera.left=-(camera.right=span/2*W/H);
      camera.bottom=-(camera.top=span/2);
      camera.updateProjectionMatrix();
      renderer.setSize(W,H);
      draw();
    }
    function orient(which) {
      currentView=which;
      setViewButtons();
      camera.position.copy(focus).add(v3(...views[which]).normalize().multiplyScalar(2.4));
      controls.target.copy(focus);
      camera.up.set(0,1,0); camera.zoom=1;
      camera.updateProjectionMatrix();controls.update();draw();
    }
    function zoom(ratio) {
      camera.zoom=clamp(camera.zoom*ratio,controls.minZoom,controls.maxZoom);
      camera.updateProjectionMatrix();draw();
    }
    controls.addEventListener('change',draw);
    controls.addEventListener('start',()=>{currentView='';setViewButtons();});
    document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>orient(b.dataset.view));
    $('reset').onclick=()=>{orient('overview');};
    $('plus').onclick=()=>zoom(1.23);
    $('minus').onclick=()=>zoom(1/1.23);
    $('full').onclick=()=>{
      full=!full;pressed($('full'),full);
      camera.zoom=1;suspended=true;pose(time);suspended=false;resize();
    };
    new ResizeObserver(resize).observe(viewport);


    let ticker=0;
    function stop() {
      playing=false;
      cancelAnimationFrame(ticker);
      $('play').innerHTML=icon('play');
      $('play').setAttribute('aria-label','Воспроизвести');
    }
    function tick(ms) {
      if(!playing) return;
      const t=startTime+Math.max(0,ms-stamp0)*.001*speed;
      if (t>=end && !loop) {stop();pose(end);return;}
      pose(loop ? t%end : t);
      ticker=requestAnimationFrame(tick);
    }
    function toggle() {
      if (playing) {stop();return;}
      if (time===end) pose(0);
      startTime=time;stamp0=performance.now();playing=true;
      $('play').innerHTML=icon('pause');
      $('play').setAttribute('aria-label','Остановить');
      ticker=requestAnimationFrame(tick);
    }
    function seek(t) {stop();pose(t);}
    function step(dir) {
      const before=time>frames[index].t ? index : index-1;
      seek(frames[clamp(dir<0 ? before : index+1,0,last)].t);
    }
    $('play').onclick=toggle;
    $('seek').oninput=e=>seek(e.target.valueAsNumber);
    $('prev').onclick=()=>step(-1);
    $('next').onclick=()=>step(1);
    $('down').onclick=()=>seek(1);
    $('hold').onclick=()=>seek(2.25);
    $('up').onclick=()=>seek(3.5);
    $('loop').onclick=()=>{loop=!loop;pressed($('loop'),loop);};
    $('speed').onclick=()=>{
      speed=speed===1 ? .5 : speed===.5 ? .25 : 1;
      $('speed').textContent=fmt(speed,speed===1?0:speed===.5?1:2)+'×';
      if (playing) {startTime=time;stamp0=performance.now();}
    };
    document.addEventListener('keydown',e=>{
      if ($('about').open || e.altKey||e.metaKey||e.ctrlKey) return;
      if (e.code==='Space' && !e.repeat && (e.target.tagName!=='BUTTON'||e.target.id==='play')) {
        e.preventDefault(); toggle();
      } else if (e.key==='ArrowRight'||e.key==='ArrowLeft') {
        e.preventDefault(); step(e.key==='ArrowRight'?1:-1);
      } else if (e.key==='Home'||e.key==='End') {
        e.preventDefault();seek(e.key==='Home'?0:end);
      }
    });
    document.addEventListener('visibilitychange',()=>{if(document.hidden && playing)stop();});
    pose(0);orient('overview');refresh();suspended=false;resize();
    // Read-only, local inspection of the meshes actually drawn. No file or network export.
    window.getMuscle03State = (surface=false) => ({
      base:data.base, source:data.source, side:layer.side, time,index,alpha,playing,loop,speed,
      zoom:camera.zoom, camera:camera.position.toArray(),selected, showNames,full,ghost,shared:structuredClone(layer.shared),
      keyCount:frames.length, holdUntil:frames[index].holdUntil,
      matrices:bones.map(m=>m.matrixWorld.toArray()), meshIds:bones.map(m=>m.name),
      cameraTarget:controls.target.toArray(), triangles:renderer.info.render.triangles,
      layers:ids.map(id=>{
        const part=skin[id],g=part.geometry;
        return {id, status:{...layer.status[id]}, opacity:part.mesh.material.opacity, visible:part.mesh.visible, triangles:g.index.count/3,
                controls:part.controls.map(c=>c.toArray()),
                ...(surface ? {position:Array.from(g.attributes.position.array),index:Array.from(g.index.array)} : {})};
      })
    });
    $('loading').hidden=true;
  } catch (error) {
    ready('Модель не открылась. '+error.message+' Нужен браузер с WebGL 2. Подробности в START.txt.');
    console.error(error);
  }
})();
