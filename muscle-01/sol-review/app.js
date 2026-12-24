import { Surface, colors } from './surface.js'
import { LabelTools, labelTitle, roleTitle, bit } from './labels.js'

const $ = id => document.getElementById(id)
const canvas=$('surface'), overlay=$('overlay'), main=document.querySelector('main')
const ctx=overlay.getContext('2d')
const names={
  tibia: ['posterior','posteromedial','exclude','uncertain'],
  fibula: ['head','posterior','exclude','uncertain'],
  calcaneus: ['middle','lower','exclude','uncertain']
}
const titles={
  posterior:'Задняя поверхность', posteromedial:'Заднемедиальная зона',
  head:'Область головки', middle:'Задняя · среднее окно', lower:'Задняя · нижнее окно',
  exclude:'Исключить из кандидатов', uncertain:'Требует уточнения'
}
const caution={
  tibia:'Проверьте камбаловидную линию и медиальный край. Уточните границу суставной поверхности.',
  fibula:'Проверьте головку и заднюю поверхность. Исключите суставные участки.',
  calcaneus:'Задняя зона общего ахиллова сухожилия. Отделите верхнюю зону и подошвенную опору. Разделение пучков неизвестно.'
}
const help={
  inspect:'Клик показывает ID видимой грани под указателем. Перетаскивание сдвигает вид.',
  add:'Переносит видимые грани в активную область, включая ранее исключённые.',
  erase:'Снимает только метку активной области. Прошлые правки можно отменить.',
  mark:'Введите название и нажмите на поверхность. Сохраняется точка внутри выбранной грани.'
}
const axisLetters=['A','S','L'], inverseLetters=['P','I','M']
const letter=v=>v.map((x,i)=>x===1?axisLetters[i]:x===-1?inverseLetters[i]:'').join('')
const views={posterior:'Сзади',medial:'Медиально',lateral:'Латерально',anterior:'Спереди',superior:'Сверху',inferior:'Снизу'}
const buffers={}, layers={}, histories={}
let doc, labels, bone, active=1, surface, view='posterior', mode='inspect', focus=-1
let drag=null, dirty=false, ratio=1
const keys=key=>names[key].map(label=>'R.'+key+'.'+label)
const noteKey=()=>labels ? labels.key : keys(bone)[active-1]
const channels=()=>labels ? labels.names : names[bone]
const title=code=>labels ? labelTitle[code] : titles[code]
const marks=()=>doc.landmarks[bone]
const history=()=>histories[bone]
const flags=()=>layers[bone]
const buttons=(data,value)=>document.querySelectorAll('[data-'+data+']').forEach(b=>
  b.setAttribute('aria-pressed',String(b.dataset[data]===value)))
function status(message,error=false){
  $('status').textContent=message
  $('status').classList.toggle('error',error)
}
// Check raw input before trim() can hide a tab, non-breaking space or BOM.
const textFields=[$('note'),$('label'),$('uncertaintyMethod')]
const spacing=/[\u00a0\u202f\t]/g
// Python check_text allows a space and LF but excludes other categories C and Z.
const nonPrintable=/(?![ \n])[\p{C}\p{Z}]/u
function checkText(field){
  const text=field.value, tooLong=[...text].length>field.maxLength
  const first=nonPrintable.exec(text)
  if(!first&&!tooLong&&!field.validity.customError) return true
  // Probe a copy. A mixed paste needs manual review first. Offsets stay unchanged.
  const other=nonPrintable.exec(text.replace(spacing,' '))
  const match=other||first, box=$(field.id+'Help')
  const name=field.getAttribute('aria-label')||field.labels[0].textContent
  let message=''
  if(tooLong) message=name+' · Допустимо до '+field.maxLength+' символов.'
  else if(match){
    const code='U+'+match[0].codePointAt(0).toString(16).toUpperCase().padStart(4,'0')
    message=name+' · '+code+' в позиции '+([...text.slice(0,match.index)].length+1)+'. '+
      (other?'Исправьте этот символ вручную.':'Заменить все неразрывные пробелы и табуляции в этом поле обычными пробелами?')
  }
  if(!message && field.validity.customError)
    status(field===$('note')?'Текст пометки исправлен':'Текст исправлен · Для сохранения ориентира укажите точку на поверхности')
  field.setCustomValidity(message)
  field.setAttribute('aria-invalid',String(!!message))
  box.hidden=!message
  box.querySelector('p').textContent=message
  box.querySelector('.replace').hidden=!!other||tooLong
  box.querySelector('.manual').onclick=()=>{
    field.focus()
    if(match) field.setSelectionRange(match.index,match.index+match[0].length)
  }
  return !message
}
for(const field of textFields){
  const box=$('textHelp').content.firstElementChild.cloneNode(true)
  box.id=field.id+'Help'
  field.after(box)
  field.setAttribute('aria-describedby',box.id)
  field.oninput=()=>checkText(field)
  box.querySelector('.replace').onclick=()=>{
    field.value=field.value.replace(spacing,' ')
    if(field===$('note')) commitNote()
    else {checkText(field);field.focus()}
  }
}
function textReady(){
  const bad=textFields.find(field=>!checkText(field))
  if(!bad) return true
  status('Правка не применена · '+bad.validationMessage,true)
  bad.focus()
  return false
}
async function request(url,body) {
  const init={headers:{'X-SOL':'1'}}
  if(body!==undefined) Object.assign(init,{method:'POST',body})
  const response=await fetch(url,init)
  if(!response.ok) throw Error(await response.text())
  return response
}
async function verify(name,meta){
  const buf=await (await request('/positions/'+name)).arrayBuffer()
  const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',buf))
  const hash=Array.from(digest,n=>n.toString(16).padStart(2,'0')).join('')
  if(hash!==meta.mesh_sha256 || buf.byteLength!==meta.faceCount*36) throw Error('SHA-256 / '+name)
  buffers[name]=new Float32Array(buf)
}
function session(value) {
  doc=value
  labels=doc.meta.schema==='SOL-independent/1' ? new LabelTools(doc) : null
  for(const b of Object.keys(names)){
    layers[b]=labels ? labels.layer(b) : new Uint8Array(doc.meta.bones[b].faceCount)
    if(!labels) keys(b).forEach((k,j)=>{ for(const f of doc.patches[b][k]) layers[b][f]=j+1 })
    histories[b]={past:[],future:[]}
  }
  dirty=false
  chooseBone(labels?'calcaneus':'tibia')
}
function serialize(){
  if(labels){ labels.store(layers); return JSON.stringify(doc) }
  for(const b of Object.keys(names)){
    const ids=keys(b)
    for(const k of ids) doc.patches[b][k]=[]
    layers[b].forEach((v,i)=>{ if(v) doc.patches[b][ids[v-1]].push(i) })
  }
  return JSON.stringify(doc)
}
async function transfer(action){
  main.inert=true
  $('save').disabled=$('open').disabled=true
  try {await action()}
  catch(e){status('Отказ · '+e.message,true)}
  finally {main.inert=false; $('save').disabled=$('open').disabled=false}
}
$('save').onclick=()=>{
  if(!textReady()) return
  if(($('label').value||$('uncertaintyMethod').value) &&
     !confirm('Ориентир ещё не поставлен. Скачать JSON без данных новой точки?')) return
  commitNote()
  transfer(save)
}
async function save(){
  const response=await request('/validate',serialize())
  const a=document.createElement('a')
  a.href=URL.createObjectURL(await response.blob())
  a.download=labels?'SOL-'+labels.owner+'.draft.json':'SOL-right.review.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  dirty=false
  status(labels?'Черновик '+labels.owner+' передан браузеру · Проверен формат · Регистрация UNKNOWN':
    'JSON проверен и передан браузеру для скачивания. Ориентиры храните локально.')
}
$('open').onclick=()=>{if(textReady()) $('file').click()}
$('file').onchange=()=>{
  const file=$('file').files[0]
  $('file').value=''
  if(!file||!textReady()) return
  transfer(async()=>{
    if(file.size>4194304) throw Error('Файл больше 4 МиБ')
    const next=await (await request('/validate',file)).json()
    if(dirty && !confirm('Заменить несохранённую разметку загруженным файлом?')) return
    session(next)
    status('Открыто · '+file.name+(labels?' · Только формат · UNKNOWN':' · Проверены все три кости'))
  })
}
window.addEventListener('beforeunload',e=>{
  if(dirty||textFields.some(f=>f.validity.customError)){e.preventDefault();e.returnValue=true}
})

function chooseBone(name,part){
  bone=name
  const b=doc.meta.bones[bone]
  surface=new Surface(canvas,buffers[bone],b.localToStanding)
  if(!labels) surface.labels=flags()
  buttons('bone',bone)
  $('total').textContent=b.faceCount.toLocaleString('ru')+' граней'
  $('source').textContent=b.mesh+' · '+b.body+' / '+b.rigBody+' · м · кадр 0'
  $('hash').textContent='SHA-256 · '+b.mesh_sha256
  $('transform').textContent=(b.approximateReference ?
    'Приближённый перенос по вершинам пяточной кости.' :
    'Обращена исходная матрица покоя коленного отчёта.')+' Независимая ошибка и неопределённость неизвестны.'
  if(labels) labels.choose(bone,part)
  else $('description').textContent=caution[bone]
  $('face').max=b.faceCount-1
  $('face').value=$('label').value=''
  focus=-1
  $('groups').replaceChildren()
  channels().forEach((code,i)=>{
    const button=document.createElement('button')
    const dot=document.createElement('span')
    dot.className='dot'
    const color=labels?(code.startsWith('exclude_')?3:1):i+1
    dot.style.backgroundColor='rgb('+colors[color].join(',')+')'
    button.dataset.label=code
    button.append(dot,document.createTextNode(title(code)),document.createElement('span'))
    button.onclick=()=>{if(textReady()){selectGroup(i+1);updatePanel();recolor()}}
    $('groups').append(button)
  })
  selectGroup(1)
  setMode('inspect')
  updatePanel()
  resize(false)
  setView('posterior',true)
  $('readout').textContent='Наведите на поверхность · локальные координаты в метрах'
}
function selectGroup(label){
  active=label
  Array.from($('groups').children).forEach((b,i)=>b.setAttribute('aria-pressed',String(i+1===label)))
  $('note').value=doc.notes[noteKey()]
}
function resize(draw=true){
  if(!surface) return
  ratio=Math.min(window.devicePixelRatio||1,1.5)
  const {width,height}=canvas.getBoundingClientRect()
  canvas.width=overlay.width=Math.max(1,Math.round(width*ratio))
  canvas.height=overlay.height=Math.max(1,Math.round(height*ratio))
  if(draw) project()
}
function setView(id,initial=false){
  view=id
  buttons('view',id)
  const axes=doc.meta.views[id]
  $('axisTop').textContent=letter(axes[1])+' ↑'
  $('axisLeft').textContent='← '+letter(axes[0].map(v=>-v))
  $('axisRight').textContent=letter(axes[0])+' →'
  $('orientation').textContent='R · '+views[id]
  surface.orient(axes)
  const selected=labels ? labels.part.faces : initial && bone!=='calcaneus' ? indices(v=>v===1||v===2) : null
  surface.fit(selected)
  project()
}
function project(){
  surface.raster()
  recolor()
  const mm=[.1,.2,.5,1,2,5,10,20,50,100].filter(v=>surface.scale*v/1000/ratio<120).pop()||.1
  $('scale').style.width=surface.scale*mm/1000/ratio+'px'
  $('scale').textContent=mm+' мм'
}
function recolor(){
  if(labels) labels.paint(surface.labels,flags(),active)
  surface.color($('colors').checked,focus)
  overlayMarks()
}
function overlayMarks(cursor){
  ctx.clearRect(0,0,overlay.width,overlay.height)
  ctx.save()
  ctx.scale(ratio,ratio)
  ctx.font='bold 12px system-ui'
  for(const [i,m] of marks().entries()){
    if(labels && m.component!==labels.key) continue
    const [x,y]=surface.screen(m)
    if(surface.face(x,y)!==m.face) continue
    ctx.fillStyle='#0c1823'; ctx.strokeStyle='white'; ctx.lineWidth=1.5
    ctx.beginPath();ctx.arc(x/ratio,y/ratio,10,0,7);ctx.fill();ctx.stroke()
    ctx.fillStyle='white';ctx.textAlign='center';ctx.fillText(i+1,x/ratio,y/ratio+4)
  }
  if(cursor && (mode==='add'||mode==='erase')){
    ctx.strokeStyle='white';ctx.lineWidth=1.5
    ctx.beginPath();ctx.arc(cursor[0]/ratio,cursor[1]/ratio,Math.max(2,+$('radius').value),0,7);ctx.stroke()
  }
  ctx.restore()
}
function indices(test){
  const ids=[]
  flags().forEach((v,i)=>{if(test(v)) ids.push(i)})
  return ids
}
function setMode(next){
  mode=next
  buttons('mode',mode)
  canvas.style.cursor=mode==='inspect'?'grab':'crosshair'
  $('help').textContent=labels && mode==='add' ?
    'Только выбранный компонент. Снимите несовместимую подпись перед заменой.' : help[mode]
  if(mode==='add'||mode==='erase') {
    $('colors').checked=true
    focus=-1
    recolor()
  }
}
function updatePanel(){
  const counts=labels ? labels.counts(flags()) : [0,0,0,0,0]
  if(!labels) for(const v of flags()) counts[v]++
  Array.from($('groups').children).forEach((el,i)=>el.lastChild.textContent=counts[i+1])
  $('clear').disabled=!counts[active]
  $('focus').disabled=!labels && !counts[active]
  $('undo').disabled=!history().past.length
  $('redo').disabled=!history().future.length
  $('marks').replaceChildren()
  marks().forEach((m,i)=>{
    if(labels && m.component!==labels.key) return
    const li=document.createElement('li'), show=document.createElement('button'), del=document.createElement('button')
    show.textContent=(i+1)+'. '+m.label+' · #'+m.face+(labels?' · '+(labelTitle[m.category]||roleTitle[m.role]):'')
    show.onclick=()=>{
      setView(m.view);locate(m.face)
      if(labels) status($('status').textContent+' · Неопределённость '+
        (m.uncertaintyM===null?'UNKNOWN':m.uncertaintyM+' м · '+m.uncertaintyMethod))
    }
    del.textContent='×'
    del.setAttribute('aria-label','Снять ориентир '+m.label)
    del.onclick=()=>{if(textReady()) commit({marks:[marks(),marks().filter((_,j)=>i!==j)]})}
    li.append(show,del)
    $('marks').append(li)
  })
}
function apply(change,which){
  if(labels && change.part!==labels.key) chooseBone(bone,change.part)
  if(labels && change.active!==active) selectGroup(change.active)
  if(change.faces) for(const row of change.faces) flags()[row[0]]=row[1+which]
  if(change.marks) doc.landmarks[bone]=change.marks[which]
  if(change.note){
    doc.notes[change.key]=change.note[which]
    $('note').value=doc.notes[noteKey()]
  }
  dirty=true
  focus=-1
  updatePanel()
  recolor()
  status('Есть правки · Скачайте JSON перед закрытием')
}
function commit(change){
  if(labels) Object.assign(change,{part:labels.key,active})
  const h=history()
  h.past.push(change)
  if(h.past.length>50) h.past.shift()
  h.future=[]
  apply(change,1)
}
function modify(ids,next){
  if(!textReady()) return
  $('colors').checked=true
  const changes=[]
  for(const i of ids){
    const old=flags()[i]
    const value=labels ? labels.next(i,old,active,!!next) : (next||old===active?next:old)
    if(value<0) return status('Вне компонента или конфликт подписей',true)
    if(value!==old) changes.push([i,old,value])
  }
  if(changes.length) commit({faces:changes})
  else status('Нет изменений в активной области')
}
function step(back){
  if(!textReady()) return
  const h=history(), from=back?h.past:h.future, to=back?h.future:h.past
  if(!from.length) return
  const change=from.pop()
  to.push(change)
  apply(change,back?0:1)
}
function locate(id){
  $('face').value=id
  focus=id
  surface.fit([id])
  project()
  status(surface.ids.includes(id)?'Белым выделена грань #'+id:'Грань #'+id+' скрыта. Смените вид и повторите поиск.')
}
function byId(action){
  const id=$('face').valueAsNumber
  if(!Number.isInteger(id)||id<0||id>=flags().length) return status('Неверный индекс · 0…'+(flags().length-1),true)
  action(id)
}
$('locate').onclick=()=>byId(locate)
$('assign').onclick=()=>byId(id=>modify([id],active))
$('remove').onclick=()=>byId(id=>modify([id],0))
$('undo').onclick=()=>step(true)
$('redo').onclick=()=>step(false)
$('clear').onclick=()=>modify(labels ? labels.part.faces.filter(f=>flags()[f]&bit(active)) : indices(v=>v===active),0)
$('component').onchange=()=>{
  if(textReady()) chooseBone(bone,$('component').value)
  else $('component').value=labels.key
}
function commitNote(){
  if(!checkText($('note'))) return
  const key=noteKey(),before=doc.notes[key],after=$('note').value
  if(before!==after) commit({key,note:[before,after]})
}
$('note').onchange=commitNote
$('radius').oninput=()=>$('size').value=+$('radius').value ? $('radius').value+' px' : 'Одна грань'
$('radius').oninput()
$('all').onclick=()=>{surface.fit();focus=-1;project()}
$('focus').onclick=()=>{surface.fit(labels?labels.part.faces:indices(v=>v===active));focus=-1;project()}
$('plus').onclick=()=>{surface.magnify(1.5);project()}
$('minus').onclick=()=>{surface.magnify(1/1.5);project()}
$('colors').onchange=()=>{
  focus=-1
  if(!$('colors').checked) setMode('inspect')
  recolor()
}
for(const btn of document.querySelectorAll('[data-view]')) btn.onclick=()=>setView(btn.dataset.view)
for(const btn of document.querySelectorAll('[data-mode]')) btn.onclick=()=>setMode(btn.dataset.mode)
for(const btn of document.querySelectorAll('[data-bone]')) btn.onclick=()=>{
  if(textReady()) chooseBone(btn.dataset.bone)
}

function mouse(e){
  const r=canvas.getBoundingClientRect()
  return [(e.clientX-r.left)*canvas.width/r.width,(e.clientY-r.top)*canvas.height/r.height]
}
function inspect(x,y){
  const h=surface.hit(x,y)
  if(!h) {
    $('readout').textContent='За пределами поверхности'
    return
  }
  const channel=flags()[h.face]
  const name=labels ? (labels.selected.has(h.face) ?
     labels.key+' '+labels.names.filter((_,i)=>channel&bit(i+1)).map(title).join(', ') : 'Вне компонента') :
     channel ? titles[names[bone][channel-1]] : 'Без метки'
  $('readout').textContent='#'+h.face+' · '+name+' · XYZ, м  '+h.localM.map(x=>x.toFixed(6)).join('  ')
}
function dab(x,y) {
  const r=+$('radius').value*ratio
  const touch=id=>{
    if(id<0 || drag.changed.has(id)) return
    const old=flags()[id]
    const next=labels ? labels.next(id,old,active,mode==='add') : mode==='erase'?0:active
    if(next<0){drag.skipped=true;return}
    if(old===next || (!labels && !next && old!==active)) return
    drag.changed.set(id,[id,old,next])
    flags()[id]=next
  }
  if(!r) return touch(surface.face(x,y))
  for(let j=Math.floor(y-r);j<=y+r;j++) for(let i=Math.floor(x-r);i<=x+r;i++){
    if((i+.5-x)**2+(j+.5-y)**2<=r*r) touch(surface.face(i,j))
  }
}
function pin(x,y){
  const hit=surface.hit(x,y), label=$('label').value.trim()
  if(!hit) return status('Укажите видимую грань',true)
  if(!label||marks().some(m=>m.label===label)||marks().length>=100)
    return status('Нужно уникальное название. Лимит 100 ориентиров на кость.',true)
  let extra={}
  try {if(labels) extra=labels.point(hit,active)}
  catch(e){return status(e.message,true)}
  commit({marks:[marks(),[...marks(),{...hit,label,view,...extra}]]})
  if(labels) labels.clearFields()
  $('label').value=''
}
canvas.onpointerdown=e=>{
  if(drag||!e.isPrimary||e.button!==0) return
  if(!textReady()){e.preventDefault();return}
  const [x,y]=mouse(e)
  if(!e.shiftKey && mode==='mark') return pin(x,y)
  canvas.setPointerCapture(e.pointerId)
  drag={x,y,lastX:x,lastY:y,cx:surface.cx,cy:surface.cy,pan:e.shiftKey||mode==='inspect',changed:new Map()}
  if(!drag.pan){dab(x,y);recolor()}
}
canvas.onpointermove=e=>{
  if(!e.isPrimary) return
  const [x,y]=mouse(e)
  if(drag){
    if(drag.pan){
      surface.cx=drag.cx-(x-drag.x)/surface.scale
      surface.cy=drag.cy-(y-drag.y)/surface.scale
      project()
    }else{
      const dx=x-drag.lastX,dy=y-drag.lastY
      const steps=Math.ceil(Math.hypot(dx,dy)/Math.max(1,+$('radius').value*ratio/2))
      for(let k=1;k<=steps;k++) dab(drag.lastX+dx*k/steps,drag.lastY+dy*k/steps)
      drag.lastX=x;drag.lastY=y
      recolor()
    }
  }
  inspect(x,y)
  overlayMarks([x,y])
}
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=e=>{
  if(!drag || !e.isPrimary) return
  const [x,y]=mouse(e)
  const old=drag
  drag=null
  if(old.changed.size) commit({faces:[...old.changed.values()]})
  if(old.skipped) status('Пропущены грани вне компонента или с конфликтом подписей',true)
  if(old.pan && Math.hypot(old.x-x,old.y-y)<3 && e.type==='pointerup'){
    focus=surface.face(x,y)
    $('face').value=focus>=0?focus:''
    inspect(x,y)
    recolor()
  }
}
canvas.onpointerleave=()=>overlayMarks()
canvas.addEventListener('wheel',e=>{
  e.preventDefault()
  if(drag) return
  surface.magnify(e.deltaY<0?1.2:1/1.2,...mouse(e))
  project()
},{passive:false})
window.addEventListener('resize',()=>resize())
window.addEventListener('keydown',e=>{
  if(main.inert || drag || e.target.matches('input,textarea,select')) return
  if((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==='z'){
    e.preventDefault()
    step(!e.shiftKey)
  }
})
async function start(){
  $('save').disabled=$('open').disabled=true
  if(new Uint8Array(new Uint32Array([1]).buffer)[0]!==1) throw Error('Требуется little-endian')
  const initial=await (await request('/session')).json()
  for(const name of Object.keys(names)) await verify(name,initial.meta.bones[name])
  session(initial)
  main.inert=false
  $('save').disabled=$('open').disabled=false
  status(labels?'3 буфера проверены · 6 масок · 9 компонентов · Черновик '+labels.owner+' · UNKNOWN':
    '3 буфера проверены · Показаны исходные подсказки для разметки')
}
start().catch(e=>status('Вход заблокирован · '+e.message,true))
