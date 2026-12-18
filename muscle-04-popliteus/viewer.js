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
    const extra=$('flexors');
    require(await digest(new TextEncoder().encode(extra.textContent))===extra.dataset.sha256,
      'Неверный хеш дополнительных оболочек.');
    const overlay=JSON.parse(extra.textContent);
    const {frames,bodies,meshes}=data;
    const fdl='flexor_digitorum_longus', fhl='flexor_hallucis_longus';
    const pop='popliteus', added=[pop], deep=['tibialis_post',fdl,fhl,pop];
    const originalIds=[...Object.keys(data.layer.profiles),fdl,fhl];
    require(overlay.schema==='muscle-04/flexors-1' && overlay.side==='R' && overlay.units==='m' &&
      Object.keys(overlay.profiles).join('/')===[fdl,fhl].join('/') && [fdl,fhl].every((id,i)=>
        !data.layer.profiles[id] && overlay.profiles[id].every(row=>row.body===['tibia','fibula'][i])),
      'Некорректный состав глубоких сгибателей.');
    const element=$(pop);
    require(await digest(new TextEncoder().encode(element.textContent))===element.dataset.sha256,
      'Не совпадает хеш POP.');
    const drawing=JSON.parse(element.textContent), status=drawing.status[pop];
    require(drawing.schema==='muscle-04/popliteus-belly-1' && drawing.side==='R' && drawing.units==='m' &&
      Object.keys(drawing.profiles).join('/')===pop && Object.keys(drawing.status).join('/')===pop &&
      !originalIds.includes(pop) && drawing.profiles[pop].length===81 &&
      drawing.profiles[pop].every(row=>row.body==='tibia' && row.tint===0) &&
      status.body==='tibia' && status.tendon===null && status.registration===null &&
      status.pathIds===null && status.activation===null, 'Неверный слой POP.');
    const layer={...data.layer,profiles:{...data.layer.profiles,...overlay.profiles,...drawing.profiles},
      status:{...data.layer.status,...overlay.status,...drawing.status},
      groups:{...data.layer.groups,posterior_deep:deep}};
    const allIds=Object.keys(layer.profiles);
    let ids=allIds, before=false, dividerOn=true;
    const edge=layer.shared.achilles;
    const chain=['achilles',...edge.members];
    require(layer.schema==='muscle-04/display-only-v1' && layer.side==='R' && layer.units==='m' &&
      frames.length===309 && frames[154].t===2 && frames[154].holdUntil===2.5 && frames.at(-1).t===4.5 &&
      meshes.length===21 && meshes.every(m=>m.side==='R' && m.id===m.mesh+'-r' && bodies.includes(m.body)),
      'Не совпадают сторона, единицы или версия.');
    require(ids.length===13 && originalIds.length===12 && edge.members.length===3 && edge.path.join('/')==='join/heel' &&
      edge.members.every(id=>JSON.stringify(layer.profiles[id].at(-1))===JSON.stringify(layer.profiles.achilles[0])),
      'Нарушена связь с общим ахилловым путём.');

    const meta = {
      popliteus: {code:'POP',title:'Подколенная мышца',subtitle:'Только брюшко · проксимально',color:'#eba81e',label:'Подколенная',
        form:'плоское брюшко под коленом. Идёт сверху и снаружи вниз и внутрь.',
        fix:'сухожилие к бедру и площадки прикрепления опущены.',
        link:'Жёстко следует за большеберцовой костью. Длина и натяжение не вычисляются.',anchor:.39},
      flexor_digitorum_longus: {code:'FDL',title:'Длинный сгибатель пальцев',subtitle:'Глубокий задний отдел',color:'#007653',label:'Сгибатель пальцев',
        form:'медиально и позади большеберцовой кости. Светлый дистальный участок обозначает сухожилие.',
        fix:'проксимальная площадка и продолжение к пальцам II–V не показаны.',
        link:'FDL · движется с большеберцовой костью',anchor:.32},
      flexor_hallucis_longus: {code:'FHL',title:'Длинный сгибатель большого пальца',subtitle:'Глубокий задний отдел',color:'#006da3',label:'Сгибатель I пальца',
        form:'у заднемедиальной стороны малоберцовой кости. Дистально брюшко переходит в светлое сухожилие.',
        fix:'проксимальная площадка и продолжение к большому пальцу не показаны.',
        link:'FHL · движется с малоберцовой костью',anchor:.59},
      fibularis_longus: {code:'PL',title:'Длинная малоберцовая',subtitle:'Латеральная · поверхностно',color:'#824394',label:'Длинная',
        form:'условный наружный контур вдоль малоберцовой кости, рядом с PB.',
        fix:'не проверены. Показан только участок голени.',
        link:'PL · за наружной лодыжкой · продолжение к стопе опущено',anchor:.34},
      fibularis_brevis: {code:'PB',title:'Короткая малоберцовая',subtitle:'Латеральная · глубже PL',color:'#d25991',label:'Короткая',
        form:'условный профиль ниже и глубже PL у малоберцовой кости.',
        fix:'не проверены. Дистальное продолжение на стопе не показано.',
        link:'PB · отдельное сухожилие рядом с PL',anchor:.53},
      extensor_digitorum_longus: {code:'EDL',title:'Длинный разгибатель пальцев',subtitle:'Передняя · снаружи от TA',color:'#3166bb',label:'Пальцы',
        form:'условный контур между передней большеберцовой и перегородкой.',
        fix:'не проверены. Дистальные ветви к пальцам не показаны.',
        link:'EDL · передний отдел · только голень',anchor:.33},
      extensor_hallucis_longus: {code:'EHL',title:'Длинный разгибатель большого пальца',subtitle:'Передняя · глубже EDL',color:'#71a347',label:'Большой палец',
        form:'узкий условный объём длинного разгибателя между TA и EDL.',
        fix:'не проверены. Дистальная ветвь к большому пальцу не показана.',
        link:'EHL · передний отдел · только голень',anchor:.56},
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
    const order=[pop,fdl,fhl,'tibialis_post',...layer.groups.posterior_superficial,...layer.groups.common,
      ...layer.groups.anterior,...layer.groups.lateral];
    require(new Set(order).size===13 && order.every(id=>allIds.includes(id)), 'Состав групп изменён.');
    require(order.every(id=>layer.status[id].shape==='conditional_hull' &&
      layer.status[id].attachments==='synthetic' && layer.status[id].force==='none'),
      'Не подтверждён статус оболочек.');
    const viewport=$('view'), stage=$('stage');
    $('provenance').textContent='Правая сторона · 21 сетка · 309 ключей · 4,5 с. Скелет c06 '+data.base+
      '. Движение '+data.source+'. Объект кадров '+data.blob+'.';
    $('info').onclick=()=>{stop();$('about').showModal();};
    let cutLevel=0;
    function setCut(level) {
      cutLevel=level;
      document.querySelectorAll('[data-cut]').forEach(b=>pressed(b,Number(b.dataset.cut)===level));
      document.querySelectorAll('[data-level]').forEach(b=>b.hidden=Number(b.dataset.level)!==level);
    }
    document.querySelectorAll('[data-cut]').forEach(b=>b.onclick=()=>setCut(Number(b.dataset.cut)));
    $('cuts').onclick=()=>{stop();setCut(cutLevel);$('sections').showModal();$('sections').scrollTop=0;};
    $('closeCut').onclick=()=>$('sections').close();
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
    window.getMuscle04BoneHashes = async () => {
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
    const hashes=await window.getMuscle04BoneHashes();
    require(meshes.every(m=>m.sha256===hashes[m.id]),'Не совпадает контрольная сумма кости.');
    // One instance of every shell. Switch visibility only. Keep the requested
    // filter, including isolated POP, across an excursion to the original B+.
    const skin={}, requested=new Set(deep), visible=new Set();
    function popMaterial(geometry) {
      // Low-contrast hatching fixed at rest, purely graphic. It denotes
      // neither measured fascicles nor strain. No tendon shader on POP.
      const rows=layer.profiles[pop];
      const stance=mat().fromArray(frames[0].matrices[bodies.indexOf('tibia')]);
      const corner=v3(...rows[0].local).applyMatrix4(stance), xy=[];
      for(const row of rows) for(const local of row.ring??[row.local]) {
        const v=v3(...local).applyMatrix4(stance);
        xy.push(2.7+(corner.z-v.z)/layer.scale,1.8+(corner.y-v.y)/layer.scale);
      }
      geometry.setAttribute('popInk',new T.Float32BufferAttribute(xy,2));
      const m=new T.MeshStandardMaterial({color:meta[pop].color,roughness:.69,
        emissive:0x4d2600,emissiveIntensity:.32});
      m.customProgramCacheKey=()=>'pop-ink';
      m.onBeforeCompile=shader=>{
        shader.vertexShader='attribute vec2 popInk; varying vec2 ink;\n'+shader.vertexShader.replace(
          '#include <begin_vertex>','#include <begin_vertex>\nink=popInk;');
        shader.fragmentShader='varying vec2 ink;\n'+shader.fragmentShader.replace(
          '#include <color_fragment>',`#include <color_fragment>
          float phi=atan(ink.y,ink.x);
          float curve=0.48*sin(ink.x*0.73+ink.y*0.25)+0.11*ink.y;
          float stroke=phi*169.0+curve;
          float fine=1.0-smoothstep(1.0,3.0,fwidth(stroke));
          float coarse=1.0-smoothstep(1.0,3.0,fwidth(phi)*37.0);
          float shade=0.088*sin(stroke)+0.049*sin(1.43*stroke-curve);
          diffuseColor.rgb*=1.0+fine*shade+coarse*0.056*cos(37.0*phi-curve);`);
      };
      return m;
    }
    const materials = id => {
      const color=id==='achilles' ? 0xe5bf80 : meta[id].color;
      const m=new T.MeshPhongMaterial({color,shininess:27,specular:0x291b18});
      // Three caches onBeforeCompile by source text. The closure contains
      // three variants, so do not let a first draw choose the shader for all.
      m.customProgramCacheKey=()=>!chain.includes(id) ? 'standard' :
        (id==='achilles' ? 'joint-distal' : 'joint-proximal');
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
        if(chain.includes(id)) {
          const blend = id==='achilles'?'1.0-smoothstep(.04,.21,a)':'smoothstep(.89,.98,a)';
          shader.fragmentShader=shader.fragmentShader.replace('#include <alphamap_fragment>',
            '#include <alphamap_fragment>\ndiffuseColor.rgb=mix(diffuseColor.rgb,vec3(.87,.65,.39),'+blend+');');
        }
      };
      return m;
    };
    for (const id of allIds) {
      // Always use B's finite junction and indexed loft, never the older point junction.
      const part=makeSkin(T,layer,id,false);
      const mesh=new T.Mesh(part.geometry,id===pop?popMaterial(part.geometry):materials(id));
      mesh.name=id;
      mesh.visible=false;
      scene.add(mesh);
      skin[id]={...part,mesh};
    }

    // Translucent marker of the interface, not a measured septum.
    const divider=new T.Group(), corners=[], faces=[];
    divider.matrixAutoUpdate=false;
    for(const [i,pair] of layer.septum.edges.entries()) {
      corners.push(...pair[0],...pair[1]);
      const k=i*2;
      if(i) faces.push(k-2,k-1,k, k,k-1,k+1);
    }
    const strip=new T.BufferGeometry();
    strip.setAttribute('position',new T.Float32BufferAttribute(corners,3));
    strip.setIndex(faces);
    const panel=new T.Mesh(strip,new T.MeshBasicMaterial({color:0x145956,
      transparent:true,opacity:.18,depthWrite:false,side:T.DoubleSide}));
    const seam=new T.Line(new T.BufferGeometry().setFromPoints(layer.septum.edges.map(
      ([,p])=>v3(...p))),new T.LineDashedMaterial({color:0x064844,dashSize:.006,gapSize:.003}));
    seam.computeLineDistances();
    divider.add(panel,seam);scene.add(divider);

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
    let selected=pop, full=false, showNames=true, ghost=false, currentView='overview', suspended=true;
    let W=0,H=0,nearJoin=false,nearKnee=false;
    const views={overview:[.49,.12,1],back:[-1,0,0],knee:[-1,.065,.13],front:[1,0,0],lateral:[0,0,1],medial:[0,0,-1],join:[-.64,.09,1]};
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
      allIds.forEach(id=>skin[id].update(matrices));
      divider.matrix.copy(matrices[layer.septum.body]);
      divider.matrixWorldNeedsUpdate=true;
      knee.copy(kneeLocal).applyMatrix4(matrices.tibia);
      foot.copy(bones[3].geometry.boundingSphere.center).applyMatrix4(matrices.calcaneus)
          .lerp(v3().copy(bones[12].geometry.boundingSphere.center).applyMatrix4(matrices.forefoot),.6);
      shadow.position.copy(foot);
      shadow.position.y=data.floor;
      // Move the orbit target only, never the world matrices.
      focus.lerpVectors(knee,foot,.47);
      if (nearKnee) {
        // Use the identical target even when POP is hidden on the B+ track.
        focus.copy(skin[pop].centers[32]);
      } else if (nearJoin) {
        focus.copy(skin.achilles.controls[0]);
      } else if (full) {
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
      if ([...deep,'extensor_hallucis_longus','fibularis_brevis'].includes(id)) line.firstChild.setAttribute('stroke-dasharray','4 3');
      ui[id]={row,eye,select,solo,tag,line};
      eye.onclick=()=>{
        if (requested.delete(id)) {
          if(selected===id) selected=order.find(k=>requested.has(k)&&ids.includes(k))||
            order.find(k=>requested.has(k))||id;
        } else {requested.add(id);selected=id;}
        refresh();
      };
      select.onclick=tag.onclick=()=>{
        selected=id;
        requested.add(id);
        refresh();
        if (window.innerWidth<=880) $('inspector').scrollIntoView({block:'nearest'});
      };
      solo.onclick=()=>{
        const again=visible.size===1 && visible.has(id);
        selected=id;
        requested.clear();
        (again?allIds:[id]).forEach(k=>requested.add(k));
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
      visible.clear();
      for(const id of ids) if(requested.has(id)) visible.add(id);
      if(!requested.size) ghost=false;
      $('ghost').disabled=!requested.size;
      pressed($('ghost'),ghost);
      translucency(boneMaterial,ghost ? .19 : 1);
      for (const id of allIds) {
        ui[id].row.hidden=!ids.includes(id);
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
      const matching=name=>ids.filter(id=>layer.groups[name].includes(id));
      for(const name of ['anterior','lateral','posterior_deep']) {
        const group=matching(name);
        $(name).disabled=!group.length;
        pressed($(name),!!group.length && group.length===visible.size && group.every(id=>visible.has(id)));
      }
      const withSol=[...matching('posterior_deep'),'soleus'];
      pressed($('withSol'),withSol.length===visible.size&&withSol.every(k=>visible.has(k)));
      $('posterior_deep').textContent=before?'Глубокие · 3 слоя':'Глубокие · 4 слоя';
      const adjacent=!ghost && ['lateral','anterior'].every(g=>matching(g).some(id=>visible.has(id)));
      divider.visible=adjacent && dividerOn;
      $('septum').disabled=!adjacent;
      pressed($('septum'),divider.visible);
      pressed($('all'),visible.size===ids.length);
      pressed($('bones'),!visible.size);
      pressed($('chain'),visible.size===chain.length && chain.every(id=>visible.has(id)));
      $('counter').textContent=visible.size+' из '+ids.length;
      const missing=before && requested.has(selected) && added.includes(selected);
      // On B+ keep the requested selection for the return trip. Describe an
      // actual shared layer if the POP drawing is temporarily absent.
      const focusId=missing && visible.size ? order.find(k=>visible.has(k)) : selected;
      const info=meta[focusId];
      $('comparisonNote').hidden=!(before && added.some(k=>requested.has(k)));
      $('comparisonNote').textContent=missing && !visible.size ?
        'В B+ нет POP. «После» вернёт отдельный показ.' :
        'В B+ нет POP. Выбор слоёв сохранён.';
      $('inspector').classList.toggle('pop',!missing && visible.has(pop) && selected===pop);
      $('inspector').style.setProperty('--color',info.color);
      $('inspector').innerHTML=missing && !visible.size ?
        '<h3>Исходная дорожка B+</h3><p>Подколенная мышца отсутствует. На дорожке «После» её брюшко появится в этой же позе.</p>'+
        '<p class="relation">Сейчас видны только кости.</p>' : visible.size ?
        '<h3><b>'+info.code+'</b>'+info.title+'</h3>'+
        '<p><strong>Форма</strong> — '+info.form+'</p>'+
        '<p><strong>Крепления</strong> — условные, '+info.fix+'</p>'+
        '<p><strong>Сила</strong> — не рассчитана.</p>'+
        '<p class="relation">'+info.link+'</p>'+
        (chain.includes(focusId)?'<p>Общий переход конечной ширины. '+
         'Изменение длины пути не измеряет растяжение сухожилия.</p>':'') :
        '<h3>Скелет правой ноги</h3><p>Показана 21 сетка c06. Положение костей и шкала времени сохранены.</p>'+
        '<p>Нажмите «Все» для совместного показа или «Только» для отдельного слоя.</p>';
      draw();
    }
    function version(old) {
      if(old===before) return;
      before=old;
      ids=before?originalIds:allIds;
      pressed($('before'),before);pressed($('after'),!before);
      refresh();
    }
    $('before').onclick=()=>version(true);
    $('after').onclick=()=>version(false);
    $('septum').onclick=()=>{dividerOn=!dividerOn;refresh();};
    function group(members,focusId) {
      ghost=false;
      requested.clear();
      members.forEach(id=>requested.add(id));
      selected=focusId;
      refresh();
    }
    for(const g of ['anterior','lateral','posterior_deep']) $(g).onclick=()=>{
      const list=layer.groups[g];
      group(list,g==='posterior_deep'&&!before?pop:list[0]);
    };
    $('withSol').onclick=()=>group([...deep,'soleus'],'soleus');
    $('all').onclick=()=>group(allIds,ids.includes(selected)?selected:'tibialis_post');
    $('bones').onclick=()=>group([],selected);
    $('chain').onclick=()=>group(chain,'achilles');
    $('ghost').onclick=()=>{ghost=!ghost;refresh();};
    $('tags').onclick=()=>{showNames=!showNames;pressed($('tags'),showNames);refresh();};

    function annotate() {
      const endpoints=$('junction');
      const joinLabels={gastroc_med:.945,gastroc_lat:.945,soleus:.935,achilles:.42};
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
                  tibialis_ant:nearSide,tibialis_post:1-nearSide,[pop]:nearSide,[fdl]:1-nearSide,[fhl]:nearSide};
      if (Math.abs(backBias.z)>.78) {
        const back=backBias.z>0 ? 0 : 1;
        Object.assign(hand, {gastroc_med:back,gastroc_lat:back,soleus:back,
                            achilles:back,tibialis_ant:1-back,tibialis_post:1-back});
      }
      Object.assign(hand, {fibularis_longus:nearSide,fibularis_brevis:1-nearSide,
                          extensor_digitorum_longus:nearSide,extensor_hallucis_longus:1-nearSide});
      if(Math.abs(backBias.z)>.55){
        const back=backBias.z>0?0:1;
        for(const id of order) hand[id]=chain.includes(id)||id===fdl||id===fhl?back:1-back;
      }
      for (const id of visible) {
        const part=skin[id], item=ui[id], g=meta[id], at=Math.round((nearJoin?(joinLabels[id]??g.anchor):g.anchor)*part.count);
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
        const meter=$('meter');
        const top=Math.max(H<=310?68:W>640?90:Math.min(106,.25*H),
          list[0]?.side && meter.offsetHeight ? meter.offsetTop+meter.offsetHeight+20 : 0);
        let bottom=H-68;
        const gap=Math.min(40,(bottom-top)/Math.max(1,list.length-1));
        for(const row of [...list].reverse()) {
          row.y0=Math.min(bottom,row.y);
          bottom=row.y0-gap;
        }
        let yMin=top;
        for(const row of list) {
          const {item,x,y,side}=row;
          const w=item.tag.offsetWidth,h=item.tag.offsetHeight;
          const space=(W<600 ? .32 : .24)*W;
          const rightLimit= W - (row.y0>H-200 && W>600?65:14);
          const edge=side ? Math.min(rightLimit-w,W/2+space) : Math.max(18+w,W/2-space);
          const x0=side?edge:edge-w, y0=Math.max(row.y0,yMin);
          yMin=y0+gap;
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
      // Reserve space for the two rows of camera tools in short viewports.
      const fit=nearJoin||nearKnee||full?1:Math.max(1,.84*H/Math.max(1,H-112));
      const span=height*(nearKnee?.39:nearJoin?.36:full?2.37:1.48)*
        Math.max(fit,(nearKnee?.77:nearJoin?.64:full?1.12:.86)*H/W);
      camera.left=-(camera.right=span/2*W/H);
      camera.bottom=-(camera.top=span/2);
      camera.updateProjectionMatrix();
      renderer.setSize(W,H);
      draw();
    }
    function orient(which) {
      const wasNear=nearJoin, wasKnee=nearKnee;
      nearJoin=which==='join';
      nearKnee=which==='knee';
      if(nearJoin || nearKnee) {
        full=false;
        pressed($('full'),false);
      }
      if(nearJoin!==wasNear || nearKnee!==wasKnee) {
        const saved=suspended;
        suspended=true;pose(time);resize();suspended=saved;
      }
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
      if(nearJoin || nearKnee) orient('overview');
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
      if ($('about').open || $('sections').open || e.altKey||e.metaKey||e.ctrlKey) return;
      if (e.code==='Space' && !e.repeat && (e.target.tagName!=='BUTTON'||e.target.id==='play')) {
        e.preventDefault(); toggle();
      } else if (e.key==='ArrowRight'||e.key==='ArrowLeft') {
        e.preventDefault(); step(e.key==='ArrowRight'?1:-1);
      } else if (e.key==='Home'||e.key==='End') {
        e.preventDefault();seek(e.key==='Home'?0:end);
      }
    });
    document.addEventListener('visibilitychange',()=>{if(document.hidden && playing)stop();});
    pose(0);orient('back');zoom(1.17);refresh();suspended=false;resize();
    // Read-only, local inspection of the meshes actually drawn. No file or network export.
    window.getMuscle04State = (surface=false) => ({
      nearJoin,nearKnee, version:before?'B+':'B+POP',septum:divider.visible,cutLevel,
      cameraQuaternion:camera.quaternion.toArray(),projection:camera.projectionMatrix.toArray(),
      base:data.base, source:data.source, side:layer.side, time,index,alpha,playing,loop,speed,
      zoom:camera.zoom, camera:camera.position.toArray(),selected, showNames,full,ghost,shared:structuredClone(layer.shared),
      keyCount:frames.length, holdUntil:frames[index].holdUntil,
      matrices:bones.map(m=>m.matrixWorld.toArray()), meshIds:bones.map(m=>m.name),
      cameraTarget:controls.target.toArray(), triangles:renderer.info.render.triangles,
      layers:ids.map(id=>{
        const part=skin[id],g=part.geometry;
        return {id, status:structuredClone(layer.status[id]), opacity:part.mesh.material.opacity, visible:part.mesh.visible, triangles:g.index.count/3,
                controls:part.controls.map(c=>c.toArray()),capIndex:part.capIndex??null,
                ...(surface ? {position:Array.from(g.attributes.position.array),index:Array.from(g.index.array)} : {})};
      })
    });
    $('loading').hidden=true;
  } catch (error) {
    ready('Модель не открылась. '+error.message+' Нужен браузер с WebGL 2. Подробности в START.txt.');
    console.error(error);
  }
})();
