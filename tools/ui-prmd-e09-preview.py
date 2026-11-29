"""Render the measured UI-PRMD e09 surface markers, not a reconstructed skeleton."""
import hashlib, csv, io, json, math, zipfile, sys
from pathlib import Path
p=Path(sys.argv[1])
assert hashlib.md5(p.read_bytes()).hexdigest()=="7626dfdd0ceb3a7cebf9e1e0d0cb173f"
name="Segmented Movements/Vicon/Positions/m01_s02_e09_positions.txt"
with zipfile.ZipFile(p) as z: raw=z.read(name)
assert hashlib.sha256(raw).hexdigest()=="cd0eea1102bf245dc9070102696be11c1c1de769bb7e40ea28d0bf5f942cfbf4"
names="LFHD RFHD LBHD RBHD C7 T10 CLAV STRN RBAK LSHO LUPA LELB LFRM LWRA LWRB LFIN RSHO RUPA RELB RFRM RWRA RWRB RFIN LASI RASI LPSI RPSI LTHI LKNE LTIB LANK LHEE LTOE RTHI RKNE RTIB RANK RHEE RTOE".split()
frames=[]
for row in csv.reader(io.StringIO(raw.decode("utf-8-sig"))):
    if len(row)==118 and not row[-1].strip(): row.pop()
    assert len(row)==117
    vals=list(map(float,row)); assert all(map(math.isfinite,vals))
    frames.append([vals[i:i+3] for i in range(0,117,3)])
assert len(frames)==233
def avg(f, ns): return [sum(f[names.index(n)][i] for n in ns)/len(ns) for i in range(3)]
def sub(a,b): return [x-y for x,y in zip(a,b)]
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def unit(a):
    d=math.sqrt(dot(a,a)); assert d>0
    return [x/d for x in a]
base=frames[0]
origin=avg(base,["LHEE","LTOE","RHEE","RTOE"])
up=[0,0,1] # candidate, not verified lab calibration
r=sub(avg(base,["RASI","RPSI"]),avg(base,["LASI","LPSI"])); r=unit([r[0],r[1],0])
f=sub(avg(base,["LTOE","RTOE"]),avg(base,["LHEE","RHEE"])); f=unit([f[0]-dot(f,r)*r[0],f[1]-dot(f,r)*r[1],0])
display=[[[round(dot(sub(p,origin),a),3) for a in (r,f,up)] for p in frame] for frame in frames]
out=Path("qa-results/e09-preview");out.mkdir(parents=True,exist_ok=True)
(out/"m01_s02_e09_positions.txt").write_bytes(raw)
(out/"display-metadata.json").write_text(json.dumps({"trial":name,"rawSHA256":hashlib.sha256(raw).hexdigest(),"samplingHz":100,"frames":233,"displayBasis":[r,f,up],"originMM":origin,"note":"Inferred display axes only; surface markers, not joint centres. No CT retargeting."},indent=2))
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>UI-PRMD e09 — measured markers</title><style>body{background:#101820;color:#e5edf4;font:16px system-ui;margin:16px auto;max-width:900px;padding:0 12px}canvas{width:100%;height:auto;background:#14232e;border-radius:10px}button,input{font:inherit}button{padding:10px 18px}input{width:100%}small{color:#bac7cf}</style><h2>Реальное приседание — UI-PRMD, запись e09</h2><p>233 кадра · 100 Гц · 2,32 с · 39 поверхностных маркеров</p><canvas id="c" width="900" height="570"></canvas><p><button id="play">▶ Воспроизвести</button> <button id="bottom">Нижняя точка</button> <span id="time"></span></p><input id="slider" type="range" min="0" max="232" value="0"><p><small>Виды спереди и сбоку. Оси отображения приближённо определены по начальной позе; Z вверх — гипотеза. Линии лишь соединяют поверхностные маркеры для удобства просмотра. Это не костный скелет, не центры суставов и не результат Codex. Источник: <a style="color:#9cddff" href="https://doi.org/10.5281/zenodo.23104965">UI-PRMD v1.0</a>.</small></p><script>
const D=DATA, N=NAMES, C=document.getElementById('c'),ctx=C.getContext('2d'),slider=document.getElementById('slider'),label=document.getElementById('time'),play=document.getElementById('play');let frame=0, running=false,start=0;
const edges=['LFHD RFHD','LFHD LBHD','RFHD RBHD','LBHD RBHD','C7 T10','CLAV STRN','T10 STRN','C7 LSHO','C7 RSHO','LSHO LUPA','LUPA LELB','LELB LFRM','LFRM LWRA','LWRA LWRB','LWRB LFIN','RSHO RUPA','RUPA RELB','RELB RFRM','RFRM RWRA','RWRA RWRB','RWRB RFIN','LASI RASI','LPSI RPSI','LASI LPSI','RASI RPSI','T10 LPSI','T10 RPSI','LASI LTHI','LTHI LKNE','LKNE LTIB','LTIB LANK','LANK LHEE','LHEE LTOE','LANK LTOE','RASI RTHI','RTHI RKNE','RKNE RTIB','RTIB RANK','RANK RHEE','RHEE RTOE','RANK RTOE'].map(e=>e.split(' ').map(n=>N.indexOf(n)));
const scale=.25;
function draw(i){frame=i;slider.value=i;label.textContent=(i/100).toFixed(2)+' с • кадр '+(i+1)+'/233';ctx.clearRect(0,0,900,570);ctx.font='18px system-ui';for(let v=0;v<2;v++){let cx=225+450*v;ctx.fillStyle='#dceaf5';ctx.textAlign='center';ctx.fillText(v?'Сбоку':'Спереди',cx,32);const xy=p=>[cx+p[v]*scale,520-p[2]*scale];ctx.strokeStyle='#425968';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(cx-200,520);ctx.lineTo(cx+200,520);ctx.stroke();const pts=D[i].map(xy);ctx.strokeStyle='#778b9c';ctx.lineWidth=1.7;for(const [a,b] of edges){ctx.beginPath();ctx.moveTo(...pts[a]);ctx.lineTo(...pts[b]);ctx.stroke()}pts.forEach((p,k)=>{ctx.fillStyle=N[k][0]==='L'?'#55c6ff':N[k][0]==='R'?'#ffb36b':'#e6edf3';ctx.beginPath();ctx.arc(...p,3.8,0,Math.PI*2);ctx.fill()})}}
slider.oninput=()=>{running=false;play.textContent='▶ Воспроизвести';draw(+slider.value)};document.getElementById('bottom').onclick=()=>{running=false;play.textContent='▶ Воспроизвести';draw(116)};
play.onclick=()=>{running=!running;play.textContent=running?'❚❚ Пауза':'▶ Воспроизвести';if(running){start=performance.now()-frame*10;requestAnimationFrame(tick)}};
function tick(now){if(!running)return;let i=Math.floor((now-start)/10)%233;draw(i);requestAnimationFrame(tick)}draw(0);
</script></html>""".replace("DATA",json.dumps(display,separators=(",",":"))).replace("NAMES",json.dumps(names))
(out/"e09-preview.html").write_text(html)
print("E09 verified raw SHA; 233 frames; HTML generated. Display only, no anatomical acceptance.")
