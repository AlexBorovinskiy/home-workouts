// A shared, display-only camera target. The pose solver never sees the
// bounds, the camera or the other pane. Keep the ordinary views untouched.
import {Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';

export function closeup(camera,orbit) {
  const note=document.getElementById('kneeNote'), local=new Vector3(), position=new Vector3();
  const delta=new Vector3(), ndc=new Vector3(), up=new Vector3();
  const normalLimit=orbit.maxZoom;
  let span,slot=41;
  function focus(pair) {
    return position.copy(local).applyMatrix4(pair.right[slot].matrixWorld);
  }
  function select(view,pair) {
    const right=view==='rKnee';
    note.hidden=!right && view!=='knee';
    if (view!=='custom') orbit.maxZoom=normalLimit;
    if (note.hidden) return null;
    slot=right?20:41;
    note.querySelector('span').textContent=right?'Правое колено':'Левое колено';
    note.querySelector('em').textContent=right?'19 → 20':'40 → 41';
    const bounds=pair.right[slot].geometry.boundingBox;
    bounds.getCenter(local);
    span=bounds.getSize(new Vector3()).length();
    need(Number.isFinite(span) && span>0,'knee-bounds');
    orbit.maxZoom=24;
    document.getElementById('kneeName').textContent=
      pair.data.kind==='demo'?'Накладка робота':'Надколенник';
    return focus(pair);
  }
  function track(pair) {
    const center=focus(pair);
    // The full-body camera has an asymmetric top margin. In a close-up
    // its offset is magnified by zoom, especially in narrow panes.
    up.set(0,1,0).applyQuaternion(camera.quaternion);
    center.addScaledVector(up,-(camera.top+camera.bottom)/2);
    delta.copy(center).sub(orbit.target);
    camera.position.add(delta);
    orbit.target.copy(center);
  }
  function visible(pair) {
    return [pair.left,pair.right].every(side=>{
      ndc.copy(local).applyMatrix4(side[slot].matrixWorld).project(camera);
      return Math.abs(ndc.x)<1 && Math.abs(ndc.y)<1 && Math.abs(ndc.z)<1;
    });
  }
  function zoom() {
    const width=camera.right-camera.left, height=camera.top-camera.bottom;
    return Math.min(orbit.maxZoom,Math.max(1,Math.min(width,height)/(2.65*span)));
  }
  return {select,track,visible,zoom,clear(){note.hidden=true;orbit.maxZoom=normalLimit;}};
}
