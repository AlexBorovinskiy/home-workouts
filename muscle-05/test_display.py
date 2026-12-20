"""Drawing components only. Three abstract strips, no skeleton or replay."""
from pathlib import Path
import unittest

from playwright.sync_api import sync_playwright

from seek2 import sha, PINS


HERE=Path(__file__).resolve().parent

DRAW=r"""()=>{
  const scene=new THREE.Scene();
  const camera=new THREE.PerspectiveCamera(36,1,.01,30);
  camera.position.set(.9,.2,.3);
  camera.lookAt(0,.15,0);
  const renderer=new THREE.WebGLRenderer({antialias:true});
  renderer.setSize(300,300);
  const gl=renderer.getContext();
  const ext=gl.getExtension('WEBGL_debug_renderer_info');
  const graphics=gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
  scene.add(new THREE.HemisphereLight(0xffffff,0x778899,2));
  const f=new Float64Array(new THREE.Matrix4().elements);
  const g=f.slice();
  g[12]=.05; g[13]=.07;
  const names=['A','B','C'];
  const heads=names.map((id,i)=>({id,color:['#e47a41','#e04674','#8ccfa8'][i]}));
  const fit={frame:Array.from(f),height:.36,
    envelope:{center:[0,.035,0],start:0,step:.01,radii:Array(401).fill(.034)},
    members:names.map((id,i)=>{
      const z=(i-1)*.045;
      return {id,cap:[.005,.004,z],body:[
        [[.06,.25,z],[0,0,-.013],[.009,0,0],.25,0],
        [[.06,.13,z],[0,0,-.012],[.008,0,0],.25,.25]
      ]};
    })};
  const draw=createM05Display(scene,fit,heads);
  const cameraState=()=>JSON.stringify([camera.position,camera.quaternion,camera.projectionMatrix]);
  const before=cameraState();
  const read=(shown,detail=false)=>{
    const view=draw(camera,{shown,detail},f,g);
    if((view===camera)===detail) throw Error('view identity');
    renderer.render(scene,view);
    const pixels=new Uint8Array(300*300*4);
    gl.readPixels(0,0,300,300,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    if(gl.getError()!==gl.NO_ERROR || gl.isContextLost()) throw Error('WebGL');
    const on=pixels.reduce((n,x,i)=>n+(i%4!==3 && x>0?1:0),0);
    const focus=new THREE.Vector3(0,.43*fit.height,0).project(view);
    if(detail && Math.hypot(focus.x,focus.y)>1e-10) throw Error('detail focus');
    if(before!==cameraState()) throw Error('input camera was changed');
    const count=scene.children.filter(s=>s.isMesh && s.visible).length;
    if(count!==shown.length) throw Error('selection');
    return {on,pixels};
  };
  const same=(a,b)=>a.pixels.every((x,i)=>x===b.pixels[i]);
  const off=read([]);
  const all=read(names);
  const solo=names.map(k=>read([k]));
  const detail=read(names,true);
  const colors=scene.children.filter(x=>x.isMesh).map(o=>o.geometry.attributes.color.array.slice());
  const repeat=same(all,read(names));
  g[12]=.01; g[13]=-.018;
  const motion=read(names);
  const fixed=scene.children.filter(x=>x.isMesh).every((o,i)=>
    o.geometry.attributes.color.array.every((x,j)=>x===colors[i][j]));
  g[12]=.05; g[13]=.07;
  const returned=same(all,read(names));
  const offAfter=read([]);
  const result={graphics,off:off.on,all:all.on,detail:detail.on,solo:solo.map(s=>s.on),
    distinct:solo.every((s,i)=>!same(s,solo[(i+1)%3])), repeat,
    moved:!same(motion,all),fixed,returned,hidden:same(off,offAfter)};
  renderer.dispose();
  return result;
}"""


class Display(unittest.TestCase):
    def test_isolated_software_render(self):
        # Use the repository's byte-identical public Three.js dependency only.
        library=HERE.parent/"phone"/"three-offline.js"
        self.assertEqual(sha(library.read_bytes()),PINS["three-offline.js"])
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path="/usr/bin/chromium",
                args=["--use-angle=swiftshader","--enable-unsafe-swiftshader",
                      "--disable-background-networking"])
            try:
                page=b.new_page()
                page.route("**/*",lambda r:r.abort())
                page.set_content("<!doctype html><meta charset=utf-8>")
                for script in (library,HERE/"section.js",HERE/"path.js",HERE/"mount.js"):
                    page.add_script_tag(path=script)
                result=page.evaluate(DRAW)
                self.assertIn("swiftshader",result["graphics"].lower())
                self.assertEqual(result["off"],0)
                for solo in result["solo"]:
                    self.assertGreater(solo,0)
                    self.assertLess(solo,result["all"])
                self.assertGreater(result["detail"],result["all"])
                for flag in ("repeat","distinct","moved","fixed","returned","hidden"):
                    self.assertTrue(result[flag],flag)
            finally:
                b.close()


if __name__=="__main__":
    unittest.main()
