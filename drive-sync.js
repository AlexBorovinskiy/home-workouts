/* Browser-only Drive synchronization; no credentials persisted. */
(function(){
'use strict';
const CLIENT_KEY='my-home-workouts-google-client-v1';
const META_KEY='my-home-workouts-google-meta-v1';
const BACKUP_KEY='my-home-workouts-google-recovery-v2';
const FILE_NAME='Мои тренировки — журнал.json';
const DRIVE_SCOPE='https://www.googleapis.com/auth/drive.file';
let clientId='',meta={},token='',tokenExpires=0,busy=false,pending=false,blocked=false,debounce=null,applying=false,retries=0,epoch=0;
try{clientId=localStorage.getItem(CLIENT_KEY)||'';meta=JSON.parse(localStorage.getItem(META_KEY)||'{}')||{};}catch(e){meta={}}
let status=clientId?'Журнал сохранён локально. Подключи Google для отправки.':'Журнал сохранён локально. Google Drive не настроен.';
const clone=x=>JSON.parse(JSON.stringify(x));
function canon(x){if(Array.isArray(x))return x.map(canon);if(x&&typeof x==='object')return Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])]));return x}
function same(a,b){return JSON.stringify(canon(a))===JSON.stringify(canon(b))}
function data(x){return {schemaVersion:x.schemaVersion,prefs:x.prefs,sessions:[...x.sessions].sort((a,b)=>a.id.localeCompare(b.id)),measurements:[...x.measurements].sort((a,b)=>a.id.localeCompare(b.id))}}
function snapshot(x){return JSON.stringify(canon(data(x)))}
function pack(x){return JSON.stringify({application:'Мои тренировки',exportedAt:new Date().toISOString(),...x},null,2)}
function fail(message,retry=false){const e=Error(message);e.retry=retry;return e}
function unique(xs){const m=new Map();for(const x of xs){if(m.has(x.id))throw fail('Повторяющийся ID в журнале. Автоматическая запись остановлена.');m.set(x.id,x)}return m}
function choose(l,r,b,known){
 if(same(l,r))return l;
 if(known&&same(l,b))return r;
 if(known&&same(r,b))return l;
 if(!known&&(l===undefined||r===undefined))return l===undefined?r:l;
 throw fail('Одна и та же запись изменена по-разному. Обе версии сохранены, требуется сверка.');
}
function mergeRecords(l,r,b,known){
 const lm=unique(l),rm=unique(r),bm=unique(b||[]),out=[];
 for(const id of new Set([...lm.keys(),...rm.keys(),...bm.keys()])){
   const v=choose(lm.get(id),rm.get(id),bm.get(id),known);
   if(v!==undefined)out.push(v)
 }
 return out.sort((a,b)=>String(a.date).localeCompare(String(b.date))||a.id.localeCompare(b.id))
}
function mergeData(local,remote,base){
 validImport(local);validImport(remote);
 const known=!!base;const prefs={...remote.prefs,...local.prefs};
 if(known){
   for(const k of new Set([...Object.keys(local.prefs),...Object.keys(remote.prefs),...Object.keys(base.prefs)])){
     const v=choose(local.prefs[k],remote.prefs[k],base.prefs[k],true);
     if(v===undefined)delete prefs[k];else prefs[k]=v
   }
 }else{
   const starts=[local.prefs.started,remote.prefs.started].filter(x=>typeof x==='string'&&/^\d{4}-\d\d-\d\d$/.test(x)).sort();
   if(starts.length)prefs.started=starts[0];
   if(!local.prefs.planOverrides&&remote.prefs.planOverrides)prefs.planOverrides=remote.prefs.planOverrides;
 }
 const result={...local,schemaVersion:VERSION,prefs,
   sessions:mergeRecords(local.sessions,remote.sessions,base?.sessions,known),
   measurements:mergeRecords(local.measurements,remote.measurements,base?.measurements,known),
   lastBackupAt:[local.lastBackupAt,remote.lastBackupAt].filter(Boolean).sort().pop()||null};
 validImport(result);return result
}
function baseline(id){if(meta.fileId!==id||!meta.fingerprint)return null;try{const b=JSON.parse(meta.fingerprint);validImport(b);unique(b.sessions);unique(b.measurements);return b}catch(e){return null}}
function storeMeta(){localStorage.setItem(META_KEY,JSON.stringify(meta))}
function backup(local,remote){
 // Fail closed on storage quota; never replace the only local copy.
 localStorage.setItem(BACKUP_KEY,JSON.stringify({at:new Date().toISOString(),local,remote}))
}
function validToken(){return !!token&&Date.now()<tokenExpires-30000}
function dirty(){try{return !meta.fingerprint||snapshot(db)!==snapshot(JSON.parse(meta.fingerprint))}catch(e){return true}}
function statusLabel(){return busy?'Отправка…':blocked?'Нужна сверка':dirty()?(validToken()?'Ожидает отправки':'Локально · нужен вход'):meta.at?'Синхронизировано':'Локально'}
function indicator(){
 const p=document.getElementById('cloud-mini');if(p){p.textContent='☁ '+statusLabel();p.title=status}
}
function note(s){status=s;indicator();if(tab==='data')view()}
function guard(run){if(run!==epoch||!validToken())throw fail('Подключение изменилось. Локальные данные сохранены.')}
function apiUrl(path){return 'https://www.googleapis.com/drive/v3/'+path}
async function api(stage,url,options={},run=epoch){
 guard(run);
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),25000);
 try{
   let response;
   try{response=await fetch(url,{...options,cache:'no-store',signal:controller.signal,headers:{...(options.headers||{}),Authorization:'Bearer '+token}})}
   catch(e){throw fail(stage+': сеть недоступна или запрос прерван. Повторим автоматически.',true)}
   guard(run);
   if(!response.ok){
     const n=response.status;
     if(n===401){token='';tokenExpires=0;throw fail('Google: срок авторизации истёк. Подключи Google снова.')}
     const e=fail(stage+': HTTP '+n,n===408||n===429||n>=500||n===412);e.http=n;throw e
   }
   if(response.status===204)return {value:null,etag:null};
   try{return {value:await response.json(),etag:response.headers.get('etag')}}catch(e){throw fail(stage+': некорректный ответ Google. Ничего не удалено.')}
 }finally{clearTimeout(timer)}
}
async function findFile(run){
 // Existing binding is used directly. Never silently create a replacement
 // when the original file is not visible to the granted drive.file scope.
 if(meta.fileId){
   const {value}=await api('Поиск привязанного файла',apiUrl('files/'+encodeURIComponent(meta.fileId)+'?fields=id,name,trashed'),{},run);
   if(value.trashed||value.name!==FILE_NAME)throw fail('Привязанный журнал перемещён в корзину или переименован.');
   return value
 }
 const q="name = '"+FILE_NAME+"' and trashed = false";
 let all=[],page='';
 do{
   const {value}=await api('Поиск журнала',apiUrl('files?q='+encodeURIComponent(q)+'&fields=nextPageToken,files(id,name)&page_size=100'+(page?'&pageToken='+encodeURIComponent(page):'')),{},run);
   all.push(...(value.files||[]));page=value.nextPageToken||'';
   if(all.length>1)throw fail('Найдено несколько журналов. Ничего не перезаписано.')
 }while(page);
 return all[0]||null
}
async function getRemote(id,run){
 const r=await api('Чтение журнала',apiUrl('files/'+encodeURIComponent(id)+'?alt=media'),{},run);
 validImport(r.value);unique(r.value.sessions);unique(r.value.measurements);return r
}
async function createRemote(run){
 // Persist a generated ID before sending bytes, so an ambiguous create
 // can be resumed safely without creating duplicate files.
 if(!meta.createId){
   const {value}=await api('Подготовка нового файла',apiUrl('files/generateIds?count=1&space=drive'),{},run);
   if(!value.ids?.[0])throw fail('Google не вернул ID.');
   meta.createId=value.ids[0];storeMeta()
 }
 const id=meta.createId,local=clone(db),boundary='workout'+Math.random().toString(36).slice(2);
 const body='--'+boundary+'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+JSON.stringify({id,name:FILE_NAME,mimeType:'application/json'})+
 '\r\n--'+boundary+'\r\nContent-Type: application/json\r\n\r\n'+pack(local)+'\r\n--'+boundary+'--\r\n';
 try{await api('Создание журнала','https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id',{method:'POST',headers:{'Content-Type':'multipart/related; boundary='+boundary},body},run)}
 catch(e){if(e.http!==409)throw e}
 const {value}=await getRemote(id,run);
 if(!same(data(local),data(value)))throw fail('Новый файл уже содержит другую историю. Повторная сверка необходима.');
 meta.fileId=id;delete meta.createId;finishSync(local);if(snapshot(db)!==snapshot(local))pending=true
}
function finishSync(value){
 meta.fingerprint=snapshot(value);meta.at=new Date().toISOString();storeMeta();retries=0;blocked=false;indicator()
}
function applyLocal(next){
 const prior=db;
 applying=true;
 try{db=next;if(!save()){db=prior;throw fail('Не удалось сохранить объединённую историю на iPhone.')}}finally{applying=false}
 // Keep the existing unsaved form, even if it is not marked started.
 if(tab==='history'||tab==='progress'||tab==='data')view()
}
async function synchronize(allowCreate=false){
 if(busy){pending=true;return}
 if(!validToken()){note('Локальные данные сохранены. Подключи Google для отправки.');return}
 if(activeWorkout()||editId){pending=true;queue(15000);return}
 if(navigator.onLine===false){note('Нет интернета. Записи сохранены локально.');return}
 const run=epoch;busy=true;pending=false;blocked=false;clearTimeout(debounce);note('Сверяю журнал с Google Диском…');
 let retryDelay=0;
 try{
   const found=await findFile(run);
   if(!found){
     if(!allowCreate&&!meta.createId){note('Журнал не найден в доступных файлах. Проверь аккаунт. Создание нового файла — только по кнопке.');blocked=true;return}
     await createRemote(run);note('Журнал создан и проверен.');return
   }
   const id=found.id;
   const remote=await getRemote(id,run);
   const local=clone(db),before=snapshot(local);
   const base=baseline(id);
   if(!same(data(local),data(remote.value)))backup(local,remote.value);
   const next=mergeData(local,remote.value,base);
   if(snapshot(next)!==snapshot(remote.value)){
     // Re-read before upload to detect concurrent edits; use ETag if exposed.
     const check=await getRemote(id,run);
     if(snapshot(check.value)!==snapshot(remote.value))throw fail('Облачный журнал изменился во время сверки. Повторим.',true);
     if(snapshot(db)!==before||activeWorkout()||editId){pending=true;return}
     const headers={'Content-Type':'application/json; charset=UTF-8'};
     if(check.etag)headers['If-Match']=check.etag;
     await api('Запись журнала','https://www.googleapis.com/upload/drive/v3/files/'+encodeURIComponent(id)+'?uploadType=media',{method:'PATCH',headers,body:pack(next)},run);
     const verified=await getRemote(id,run);
     if(snapshot(verified.value)!==snapshot(next))throw fail('Проверка записи не совпала. Обе копии сохранены, повторим сверку.',true)
   }
   guard(run);
   if(snapshot(db)===before&&!activeWorkout()&&!editId){
     if(snapshot(next)!==before)applyLocal(next)
   }else{
     // Do not advance the common ancestor until this device also has the
     // reconciled state; otherwise remote additions may look like deletions.
     meta.fileId=id;delete meta.createId;storeMeta();pending=true;
     note('Облачная копия проверена. На телефоне появились новые изменения — повторим сверку.');return
   }
   meta.fileId=id;delete meta.createId;finishSync(next);
   note('Синхронизировано: '+next.sessions.length+' тренировок. '+(base?'':'Первая сверка без удаления записей.'))
 }catch(e){
   if(run!==epoch)return;
   if(e.retry){retryDelay=Math.min(300000,5000*2**Math.min(retries++,6));note(e.message+' Локальные данные сохранены.')}
   else{blocked=validToken();note(e.message+' Локальные данные сохранены.')}
 }finally{
   busy=false;indicator();
   if(validToken()&&!blocked&&(retryDelay||pending))queue(retryDelay||3000);
 }
}
function queue(ms=1500){clearTimeout(debounce);if(validToken()&&!blocked)debounce=setTimeout(()=>synchronize(),ms);else indicator()}
function saveClient(){
 const id=(document.getElementById('cloud-client')?.value||clientId).trim();
 if(!/^[0-9]+-[a-zA-Z0-9_-]+\.apps\.googleusercontent\.com$/.test(id)){note('Нужен OAuth Client ID типа Web application.');return false}
 if(id!==clientId){epoch++;token='';tokenExpires=0;meta={};storeMeta()}
 clientId=id;localStorage.setItem(CLIENT_KEY,id);note('Client ID сохранён. Подключи Google.');return true
}
function connect(){
 const id=(document.getElementById('cloud-client')?.value||clientId).trim();
 if((!clientId||id!==clientId)&&!saveClient())return;
 if(!window.google?.accounts?.oauth2)return note('Вход Google не загрузился. Открой приложение в Safari с интернетом.');
 const run=++epoch;
 google.accounts.oauth2.initTokenClient({client_id:clientId,scope:DRIVE_SCOPE,
   callback:r=>{if(run!==epoch)return;if(r.error||!r.access_token)return note('Вход Google не завершён: '+(r.error||'нет токена'));
     token=r.access_token;tokenExpires=Date.now()+(Number(r.expires_in)||3500)*1000;blocked=false;retries=0;synchronize()},
   error_callback:()=>{if(run===epoch)note('Окно входа Google не открылось. Попробуй Safari.')}
 }).requestAccessToken({prompt:''})
}
function disconnect(){epoch++;clearTimeout(debounce);token='';tokenExpires=0;blocked=false;note('Отключено. Локальные данные и облачный файл сохранены.')}
function cloudPanel(){
 return '<div class="card"><h3>☁ Синхронизация с Google Диском</h3>'+
 '<p class="small muted">Журнал сохраняется на устройстве сразу. При действующем доступе Google отправка и сверка выполняются автоматически.</p>'+
 '<div class="field"><label for="cloud-client" class="field-label">OAuth Client ID (Web application)</label><input id="cloud-client" type="text" autocomplete="off" spellcheck="false" value="'+escapeHTML(clientId)+'"></div>'+
 '<div class="button-row"><button class="btn secondary" type="button" data-cloud-action="save-id">Сохранить ID</button><button class="btn" type="button" data-cloud-action="connect">Подключить Google</button></div>'+
 '<div class="button-row"><button class="btn secondary" type="button" data-cloud-action="sync">↻ Повторить сверку</button>'+
 (!meta.fileId&&validToken()?'<button class="btn secondary" type="button" data-cloud-action="create">Создать новый журнал</button>':'')+
 (validToken()?'<button class="btn secondary" type="button" data-cloud-action="disconnect">Отключить</button>':'')+
 '<button class="btn secondary" type="button" data-cloud-action="backup">Копия до сверки</button></div>'+
 '<p class="tiny"><strong>'+escapeHTML(statusLabel())+':</strong> '+escapeHTML(status)+'</p>'+
 (meta.at?'<p class="tiny">Последняя проверенная синхронизация: '+escapeHTML(new Date(meta.at).toLocaleString('ru-RU'))+'</p>':'')+
 '<p class="tiny">Вход может потребоваться снова после закрытия приложения или истечения срока доступа. Client Secret вводить нельзя. Журнал не публикуется на GitHub.</p></div>'
}
const originalRenderData=renderData;
renderData=function(){return originalRenderData().replace('<div class="card soft">',cloudPanel()+'<div class="card soft">')};
const originalSave=save;
save=function(){const ok=originalSave();if(ok&&!applying){pending=true;indicator();queue()}return ok};
const mini=document.createElement('button');mini.id='cloud-mini';mini.type='button';mini.style.cssText='display:block;background:transparent;border:0;padding:2px 0;color:inherit;font:inherit;font-size:11px;text-align:left;cursor:pointer';
mini.addEventListener('click',()=>{tab='data';view()});
document.querySelector('.header-copy')?.appendChild(mini);
document.getElementById('main').addEventListener('click',e=>{
 const button=e.target.closest('[data-cloud-action]');if(!button)return;
 const a=button.dataset.cloudAction;
 if(a==='save-id')saveClient();
 if(a==='connect')connect();
 if(a==='disconnect')disconnect();
 if(a==='sync'){blocked=false;synchronize()}
 if(a==='create'&&confirm('Создать журнал, только если существующий файл не найден?')){blocked=false;synchronize(true)}
 if(a==='backup'){const raw=localStorage.getItem(BACKUP_KEY);if(raw)download('moi-trenirovki-recovery-'+today()+'.json',raw,'application/json');else note('Резервная копия до сверки ещё не создана.')}
});
window.addEventListener('online',()=>{if(validToken()&&!blocked)queue(1000)});
window.addEventListener('focus',()=>{indicator();if(validToken()&&!blocked)queue(1000)});
document.addEventListener('visibilitychange',()=>{if(!document.hidden){indicator();if(validToken()&&!blocked)queue(1000)}});
indicator();if(tab==='data')view();
})();