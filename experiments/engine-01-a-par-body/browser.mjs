import {need} from './contract.mjs';
import {openBank,seal} from './bank.mjs';
import {openPair,transport} from './pair.mjs';
import {stage} from './stage.mjs';

const el=id=>document.getElementById(id), app=el('app');
let stopped=false, animation=0;
const detail=text=>{el('detail').textContent=text;};
const nextPaint=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
function stop(code) {
  if (stopped) return;
  stopped=true;
  cancelAnimationFrame(animation);
  app.inert=true;
  app.dataset.state='blocked';
  el('loading').hidden=false;
  el('loading').classList.add('failed');
  const reason=/^[a-z0-9-]{1,60}$/.test(code)?code:'runtime';
  detail('Просмотр остановлен ('+reason+'). Проверьте комплект и поддержку WebGL 2.');
}
function on(element,event,fn) {
  element.addEventListener(event,e=>{
    if (!stopped) try {fn(e);} catch (err) {stop(err.message);}
  });
}

// Payloads are inert. The launcher offers exactly one in-memory document.
// This function never interprets the historical JS wrapper as executable code.
function unpack(id,size) {
  const box=el(id), result=new Uint8Array(size);
  let cursor=0;
  for (const span of box.content.children) {
    const chunk=atob(span.textContent);
    need(cursor+chunk.length<=size,'payload-size');
    for (let k=0;k<chunk.length;k++) result[cursor++]=chunk.charCodeAt(k);
  }
  box.remove();
  need(cursor===size,'payload-length');
  return result;
}

async function run() {
  app.inert=true;
  const bank=await openBank(unpack('keysData',seal.size));
  app.dataset.state='forecast-frozen';
  app.dataset.forecast=bank.receipt.forecastSha256;
  detail('Проверяю запись par A и геометрию…');
  await nextPaint();
  const pair=await openPair(bank,()=>unpack('parData',22173151),()=>unpack('meshData',50581610));
  const p=transport(pair);
  detail('Настраиваю общую камеру…');
  await nextPaint();
  const views=Array.from(document.querySelectorAll('[data-view]'));
  const mark=v=>views.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===v)));
  const scene=stage(pair,el('canvas'),mark,stop);
  const panels=Array.from(document.querySelectorAll('button[data-panel]'));
  const scrub=el('scrub'), play=el('play'), speed=el('speed');
  const frames=bank.frames;
  let origin=0, rate=1;
  const renderState=()=>{
    const {time:t,held,index,u}=pair.pose;
    const phase=t===0?'Старт':held?'Удержание':t<2?'Вниз':t===4.5?'Возврат':'Вверх';
    const active=p.playing;
    const value=t.toFixed(2).replace('.',',');
    el('time').textContent=value;
    el('phase').textContent=phase;
    el('key').textContent='Ключ '+(index+1)+' / 571';
    el('key').title=u?'Интерполяция от этого ключа':'Точная поза ключа';
    scrub.value=String(t);
    scrub.setAttribute('aria-valuetext',value+' с, '+phase);
    el('progress').style.width=100*t/4.5+'%';
    const action=active?'Пауза':'Воспроизвести';
    el('playIcon').setAttribute('href',active?'#i-pause':'#i-play');
    play.setAttribute('aria-label',action);
    play.title=action;
    el('prev').disabled=!t;
    el('next').disabled=t===4.5;
    Object.assign(app.dataset,{time:String(t),held:String(held),index:String(index),playing:String(active),
      fraction:String(u),speed:String(rate),recordedRight:String(bank.receipt.recordedRight)});
  };
  // A mark records submission only. The offline benchmark requires Chromium's
  // linked Presentation event before it counts a displayed animation time.
  const note=fields=>{
    const name='pa160|'+fields.join('|');
    performance.mark(name);
    performance.clearMarks(name);
  };
  function tick() {
    if (stopped || !p.playing) return;
    try {
      const startMs=performance.now();
      p.tick((startMs-origin)*rate);
      const poseMs=performance.now()-startMs;
      const frame=scene.draw();
      renderState();
      if (frame) note([frame.panel,pair.pose.time,rate,poseMs,frame.verifyMs,frame.submitMs,
        frame.calls,frame.triangles]);
      if (p.playing) animation=requestAnimationFrame(tick);
    } catch(e) {stop(e.message);}
  }
  function pause() {
    cancelAnimationFrame(animation);
    p.pause();
    scene.flush();
    renderState();
  }
  function start() {
    const atEnd=pair.pose.time===4.5;
    p.play(0);
    if (atEnd) scene.draw();
    renderState();
    origin=performance.now();
    note(['start',pair.pose.time,rate]);
    animation=requestAnimationFrame(tick);
  }
  function toggle(){if (p.playing) pause();else start();}
  function jump(t) {
    cancelAnimationFrame(animation);
    p.jump(t);
    renderState();
    scene.draw();
  }
  function step(n) {
    const {index,time}=pair.pose;
    const k=n<0 && time>frames[index].t?index:index+n;
    jump(frames[Math.max(0,Math.min(570,k))].t);
  }
  for (const button of panels) on(button,'click',()=>{
    const next=button.dataset.panel;
    const pose=pair.pose, moving=p.playing, epoch=origin, speedBefore=rate;
    scene.show(next,moving);
    need(pair.pose===pose && moving===p.playing && epoch===origin && rate===speedBefore,
      'panel-transport');
    el('compare').dataset.panel=next;
    el('stage').setAttribute('aria-label',{both:'Две трёхмерные сцены, одна камера',
      record:'Только запись par A',engine:'Только расчёт ENGINE par A'}[next]);
    panels.forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
  });
  for (const button of views) on(button,'click',()=>scene.select(button.dataset.view));
  for (const b of document.querySelectorAll('[data-at]')) on(b,'click',()=>jump(+b.dataset.at));
  for (const k of ['grid','tint']) on(el(k),'click',()=>{
    const value=el(k).getAttribute('aria-pressed')!=='true';
    scene[k](value);
    el(k).setAttribute('aria-pressed',String(value));
  });
  on(el('home'),'click',()=>scene.select('oblique'));
  on(el('out'),'click',()=>scene.zoom(.82));
  on(el('in'),'click',()=>scene.zoom(1/.82));
  on(play,'click',toggle);
  on(el('reset'),'click',()=>jump(0));
  on(el('prev'),'click',()=>step(-1));
  on(el('next'),'click',()=>step(1));
  on(scrub,'input',()=>jump(+scrub.value));
  on(speed,'change',()=>{
    const moving=p.playing;
    if (moving) pause();
    rate=+speed.value;
    need([.25,.5,1,2].includes(rate),'rate');
    if (moving) start();else renderState();
  });
  on(document,'keydown',e=>{
    if (e.repeat || e.altKey || e.ctrlKey || e.metaKey || el('info').open ||
      e.target.matches('input,select,button')) return;
    if (e.code==='Space') {e.preventDefault();toggle();}
    if (e.code==='Home') jump(0);
    if (e.code==='End') jump(4.5);
    if (e.code==='ArrowLeft' || e.code==='ArrowRight') step(e.code==='ArrowLeft'?-1:1);
  });
  on(document,'visibilitychange',()=>{if (document.hidden) pause();});
  on(el('about'),'click',()=>{pause();el('info').showModal();});
  renderState();
  if (!stopped) {
    el('loading').hidden=true;
    app.inert=false;
    app.setAttribute('aria-busy','false');
    app.dataset.state='ready';
  }
}

run().catch(err=>stop(err.message));
