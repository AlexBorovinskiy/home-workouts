import csv,json
from pathlib import Path
rows=list(csv.DictReader(open('times.csv')))
assert len(rows)==64
for phase,k in [('down',132),('up',196)]:
    group=[r for r in rows if r['phase']==phase]
    offsets={float(r['offset_ms']) for r in group}
    assert len(group)==32 and set(range(-60,61,5))<=offsets
    assert {str(i) for i in (k-1,k,k+1)} <= {r['key0'] for r in group}
    assert all(float(a['actual_s'])<float(b['actual_s']) for a,b in zip(group,group[1:]))
    assert all(abs(float(r['target_s'])-float(r['actual_s']))<1e-14 for r in group)
timeline=[[r[k] for k in ('phase','seq','key0','actual_s','offset_ms','depth_mm','png')] for r in rows]
Path('index.html').write_text('''<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>c07 · Переходы</title>
<style>
body{background:#0e0e0e;color:#eef3f4;font:16px system-ui;margin:auto;max-width:1080px;padding:12px}
nav,header{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
button,a{background:#25313b;color:white;padding:.55em;border:0;border-radius:5px;font:inherit;cursor:pointer}
button:focus,button:hover{background:#305568}
strong{color:#94eed8}input,img{width:100%;accent-color:#94eed8}
p{font:16px monospace}header>*{flex:1;text-align:center}img{display:block;max-height:68vh;object-fit:contain}
</style>
<nav><strong>c07 · B</strong><button onclick="go(15)">Спуск</button><button onclick="go(48)">Подъём</button>
<button onclick="step(-1,true)">‹ ключ</button><button onclick="step(-1)">←</button>
<button onclick="step(1)">→</button><button onclick="step(1,true)">ключ ›</button>
<a href="times.csv">CSV</a><a id="link">PNG</a></nav>
<p id="label"></p><input type="range" min="0" max="31" aria-label="Проба" oninput="go(base+Number(this.value))">
<header><span>Сбоку · +Z</span><span>45° · +X, +Z</span></header>
<img alt="Синхронная пара ракурсов">
<small>Шаг сетки 5 мс. Дополнительные ключи расположены неравномерно. Номер ключа начинается с нуля.</small>
<script>
const rows='''+json.dumps(timeline,separators=(',',':'))+''';
let pos,base;
function go(i){
 pos=i; base=i<32?0:32;
 const [phase,seq,key,t,ms,depth,file]=rows[i];
 document.querySelector('input').value=seq;
 document.querySelector('img').src=file;
 document.querySelector('#link').href=file;
 document.querySelector('#label').textContent=(base?'Подъём':'Спуск')+' · '+(Number(seq)+1)+'/32 · '+Number(t).toFixed(9)+' с · '+Number(ms).toFixed(6)+' мс · '+Number(depth).toFixed(4)+' мм'+(key?' · ключ '+key:'');
}
function step(d,key=false){
 for(let i=pos+d;i>=base&&i<base+32;i+=d)if(!key||rows[i][2]){go(i);break}
}
document.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();step(e.key==='ArrowRight'?1:-1,e.shiftKey)}};
go(15)
</script></html>''')
