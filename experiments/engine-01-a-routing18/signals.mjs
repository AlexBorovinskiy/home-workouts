// Test markers only. There is no input accepting matrices, a coupled payload
// or a source factor. Names are lab ports, not a serialized shoulder document.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {freeze,instant,need} from '../engine-01-a-par-body/contract.mjs';

const issued=new WeakSet();
const ports=['T','L1','L2','L3','L4','L5','L.C','L.S','L.H','L.radius','L.ulna','L.K',
  'R.C','R.S','R.H','R.radius','R.ulna','R.K'];
const identity=freeze(new T.Matrix4().toArray());

function marker(j,i) {
  // Deliberately discontinuous digital test pattern unrelated to anatomy.
  // Closure and palindromic return cannot reveal a wiring error on their own.
  const k=Math.min(i,570-i);
  if (j===0 || k===0) return identity;
  const sign=k%2===0 ? -1 : 1;
  const code=sign*(1+((k*7+j)%13)/17);
  const axis=new T.Vector3(1+j,(-1)**j*(21-j),1+j*j/19).normalize();
  const d=new T.Matrix4().makeRotationAxis(axis,code*(.11+j/90));
  return freeze(d.setPosition(code*j/500,sign*(23-j)/401,code*((j%5)-2)/83).toArray());
}

// A swap is a deliberate test fault on two wires *before* routing. Even a
// fault uses only internally generated markers and cannot supply a real delta.
export function synthetic(clock,only='all',swap=[]) {
  need(arguments.length<=3 && Array.isArray(clock) && clock.length===571 &&
    (only==='all' || ports.includes(only)),'test-clock-or-port');
  need(Array.isArray(swap) && (swap.length===0 || (swap.length===2 && swap[0]!==swap[1] &&
    swap.every(s=>ports.includes(s)))),'test-swap');
  const times=clock.map(f=>freeze(instant(f)));
  const wiring=ports.map((name,j)=>{
    const p=swap.indexOf(name);
    const w=p<0 ? j : ports.indexOf(swap[1-p]);
    return only==='all' || only===ports[w] ? w+1 : 0;
  });
  const signal=freeze({kind:'synthetic-routing-markers/1',only,at(i) {
    need(Number.isInteger(i) && i>=0 && i<571,'test-key');
    return freeze({time:times[i],ports:freeze(Object.fromEntries(
      ports.map((name,j)=>[name,marker(wiring[j],i)])))});
  }});
  issued.add(signal);
  return signal;
}

export function checkSignal(signal) {
  need(issued.has(signal),'synthetic-only');
}
