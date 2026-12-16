// Read-only source membership. Manual overlays may share a face across different axes.
const $ = id => document.getElementById(id)
export const labelTitle = {
  superior:'Верхняя', middle:'Средняя', inferior:'Нижняя', medial:'Медиальная',
  lateral:'Латеральная', exclude_bursal:'Искл. зону сумки', exclude_plantar:'Искл. подошву',
  common_achilles:'Общий ахилл', sol_specific:'SOL отдельно',
  soleal_line:'Линия SOL', medial_border:'Медиальный край',
  fibular_head:'Головка', fibular_neck:'Шейка', exclude_articular:'Искл. сустава'
}
const hint = {
  calcaneus:'p4 и p5 — полосы поиска. Подпишите грани, стороны и исключения раздельно. Участок SOL нельзя вывести из высоты или общей области ахиллова сухожилия.',
  tibia:'Проверьте каждый компонент отдельно, включая малые островки. Отделите камбаловидную линию, медиальный край и суставную поверхность.',
  fibula:'Различайте головку и шейку. Отдельно укажите исключённую суставную поверхность проксимального сочленения.'
}
export const roleTitle = {boundary:'граница', fit:'подгонка', heldOut:'контроль'}
export const bit = i => 1 << (i-1)

export class LabelTools {
  constructor(doc) {
    this.doc=doc
    this.codes=doc.meta.labels
    this.owner=doc.meta.reviewer
    document.body.classList.add('independent')
    const test=doc.meta.fixture?doc.meta.fixture+' · ':''
    $('reviewBadge').textContent=test+'Черновик '+this.owner+' · UNKNOWN · Только поиск'
    $('schema').textContent=doc.meta.schema
    $('searchTools').hidden=$('pointTools').hidden=false
    $('focus').textContent='К компоненту'
    $('clear').textContent='Очистить подпись в этом компоненте'
    document.querySelector('label[for=note]').textContent='Пометка к компоненту'
  }
  parts(bone) {
    return Object.keys(this.doc.search).filter(c=>this.doc.search[c].bone===bone).sort()
  }
  layer(bone) {
    const flags=new Uint16Array(this.doc.meta.bones[bone].faceCount)
    for(const c of this.parts(bone)) this.codes[bone].forEach((code,i)=>{
      for(const f of this.doc.labels[c][code]) flags[f]|=bit(i+1)
    })
    return flags
  }
  store(layers){
    for(const [c,p] of Object.entries(this.doc.search)) this.codes[p.bone].forEach((code,i)=>{
      this.doc.labels[c][code]=p.faces.filter(f=>layers[p.bone][f]&bit(i+1))
    })
  }
  choose(bone,part) {
    const parts=this.parts(bone)
    this.key=part||parts[0]
    this.part=this.doc.search[this.key]
    this.selected=new Set(this.part.faces)
    this.names=this.codes[bone]
    this.excluded=this.names.reduce((m,k,i)=>k.startsWith('exclude_')?m|bit(i+1):m,0)
    this.conflicts=this.names.map(k=>this.doc.meta.conflicts.filter(a=>a.includes(k)).flat()
      .filter(other=>other!==k && this.names.includes(other))
      .reduce((m,other)=>m|bit(this.names.indexOf(other)+1),0))
    $('component').replaceChildren(...parts.map(c=>
      new Option(c+' · '+this.doc.search[c].faces.length.toLocaleString('ru')+' граней',c)))
    $('component').value=this.key
    $('description').textContent=hint[bone]
    $('role').value='boundary'
    this.clearFields()
  }
  clearFields(){ $('uncertainty').value=$('uncertaintyMethod').value='' }
  paint(target,flags,active) {
    target.fill(0)
    for(const f of this.part.faces) {
      const v=flags[f]
      target[f]=v&bit(active)?(bit(active)&this.excluded?3:1):v&this.excluded?3:v?2:4
    }
  }
  counts(flags) {
    const counts=[0,...this.names.map((_,i)=>this.part.faces.reduce((n,f)=>n+!!(flags[f]&bit(i+1)),0))]
    const held=this.doc.landmarks[this.part.bone].filter(m=>m.role==='heldOut').length
    $('progress').textContent='Подписей '+counts.filter(Boolean).length+' из '+this.names.length+
        ' · Контроль на кости '+held+' · Регистрация UNKNOWN'
    return counts
  }
  next(face,old,active,add) {
    if(!this.selected.has(face) || (add && old&this.conflicts[active-1])) return -1
    return add ? old|bit(active) : old&~bit(active)
  }
  point(hit,active) {
    if(!this.selected.has(hit.face)) throw Error('Грань вне выбранного компонента')
    const role=$('role').value
    const num=$('uncertainty'), uncertaintyM=num.value===''?null:num.valueAsNumber
    const uncertaintyMethod=$('uncertaintyMethod').value.trim()||null
    if(!num.validity.valid || (uncertaintyM!==null && !Number.isFinite(uncertaintyM)) ||
       (uncertaintyM===null)!==(uncertaintyMethod===null))
      throw Error('Укажите неопределённость в метрах с методом или оставьте оба поля пустыми')
    const {bone,mask,mesh_sha256}=this.part
    if(role!=='boundary' && this.doc.landmarks[bone].some(m=>m.role!=='boundary' &&
       (m.face===hit.face || Math.hypot(...m.localM.map((x,i)=>x-hit.localM[i]))<=1e-10)))
      throw Error('Для контроля и подгонки нужны разные ориентиры')
    return {bone,mask,mesh_sha256,component:this.key,role,uncertaintyM,uncertaintyMethod,
            category:role==='boundary'?this.names[active-1]:null,heldOutResidualM:null}
  }
}
