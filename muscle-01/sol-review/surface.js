// Orthographic, double-sided CPU rasterizer. The colour pass and the picker use
// the same nearest triangle at the pixel centre. Original indices never change.
const cross = (a,b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
export const colors = [[181,202,218],[44,219,182],[255,191,72],[246,109,111],[180,151,255]]

export class Surface {
  constructor(canvas, local, pose) {
    this.canvas=canvas
    this.ctx=canvas.getContext('2d')
    this.local=local
    this.world=new Float64Array(local.length)
    this.projected=new Float64Array(local.length)
    this.shade=new Float32Array(local.length/9)
    this.labels=new Uint8Array(local.length/9)
    for (let i=0;i<local.length;i+=3) {
      for (let j=0;j<3;j++) {
        this.world[i+j]=pose[j]*local[i]+pose[4+j]*local[i+1]+pose[8+j]*local[i+2]+pose[12+j]
      }
    }
  }
  orient([right,up]) {
    const eye=cross(right,up), w=this.world, p=this.projected
    let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity
    for (let i=0;i<w.length;i+=3) {
      const x=w[i], y=w[i+1], z=w[i+2]
      p[i]=x*right[0]+y*right[1]+z*right[2]
      p[i+1]=-(x*up[0]+y*up[1]+z*up[2])
      p[i+2]=x*eye[0]+y*eye[1]+z*eye[2]
      x0=Math.min(x0,p[i]); x1=Math.max(x1,p[i])
      y0=Math.min(y0,p[i+1]); y1=Math.max(y1,p[i+1])
    }
    this.box=[x0,y0,x1,y1]
    for(let i=0;i<p.length;i+=9) {
      const nx=(p[i+4]-p[i+1])*(p[i+8]-p[i+2])-(p[i+5]-p[i+2])*(p[i+7]-p[i+1])
      const ny=(p[i+5]-p[i+2])*(p[i+6]-p[i])-(p[i+3]-p[i])*(p[i+8]-p[i+2])
      const nz=(p[i+3]-p[i])*(p[i+7]-p[i+1])-(p[i+4]-p[i+1])*(p[i+6]-p[i])
      // Projection flips screen Y, hence -normal for lighting.
      this.shade[i/9]=.38+.62*Math.max(0,(.34*nx+.4*ny-.85*nz)/(Math.hypot(nx,ny,nz)||1))
    }
  }
  fit(ids=null) {
    let [x0,y0,x1,y1]=this.box
    if(ids?.length) {
      x0=y0=Infinity; x1=y1=-Infinity
      for(const f of ids) for(let i=9*f;i<9*f+9;i+=3) {
        x0=Math.min(x0,this.projected[i]); x1=Math.max(x1,this.projected[i])
        y0=Math.min(y0,this.projected[i+1]); y1=Math.max(y1,this.projected[i+1])
      }
    }
    this.cx=(x0+x1)/2; this.cy=(y0+y1)/2
    this.zoom=Math.min(45,(ids?.length ? .76 : .91)*Math.min(
      this.canvas.width/(x1-x0),this.canvas.height/(y1-y0))/this.baseScale())
  }
  baseScale() {
    const [x0,y0,x1,y1]=this.box
    return Math.min(this.canvas.width/(x1-x0),this.canvas.height/(y1-y0))
  }
  magnify(factor,x=this.canvas.width/2,y=this.canvas.height/2) {
    const next=Math.max(.6,Math.min(45,this.zoom*factor))
    const offset=(1/this.zoom-1/next)/this.baseScale()
    this.cx+=(x-this.canvas.width/2)*offset
    this.cy+=(y-this.canvas.height/2)*offset
    this.zoom=next
  }
  raster() {
    const {width:w,height:h}=this.canvas
    if(this.image?.width!==w || this.image?.height!==h) {
      this.image=this.ctx.createImageData(w,h)
      this.ids=new Int32Array(w*h)
      this.depth=new Float64Array(w*h)
    }
    const ids=this.ids, z=this.depth, p=this.projected
    ids.fill(-1); z.fill(-Infinity)
    const s=this.scale=this.zoom*this.baseScale()
    const tx=this.tx=w/2-this.cx*s, ty=this.ty=h/2-this.cy*s
    for(let i=0;i<p.length;i+=9) {
      const ax=p[i]*s+tx, ay=p[i+1]*s+ty, bx=p[i+3]*s+tx, by=p[i+4]*s+ty
      const cx=p[i+6]*s+tx, cy=p[i+7]*s+ty
      const x0=Math.max(0,Math.ceil(Math.min(ax,bx,cx)-.5))
      const x1=Math.min(w-1,Math.floor(Math.max(ax,bx,cx)-.5))
      const y0=Math.max(0,Math.ceil(Math.min(ay,by,cy)-.5))
      const y1=Math.min(h-1,Math.floor(Math.max(ay,by,cy)-.5))
      if(x1<x0 || y1<y0) continue
      const ux=bx-ax,uy=by-ay,vx=cx-ax,vy=cy-ay,det=ux*vy-vx*uy
      if(Math.abs(det)<1e-12) continue
      for(let y=y0;y<=y1;y++) for(let x=x0;x<=x1;x++) {
        const dx=x+.5-ax, dy=y+.5-ay
        const u=(dx*vy-dy*vx)/det, v=(dy*ux-dx*uy)/det
        if(u<0 || v<0 || u+v>1) continue
        const k=y*w+x, depth=p[i+2]+u*(p[i+5]-p[i+2])+v*(p[i+8]-p[i+2])
        if(depth>z[k]) {z[k]=depth; ids[k]=i/9}
      }
    }
  }
  color(show,focus=-1) {
    const out=this.image.data
    for(let k=0;k<this.ids.length;k++) {
      const f=this.ids[k]
      if(f<0) {out[k*4+3]=0; continue}
      const label=show ? this.labels[f] : 0
      const c=f===focus ? [255,255,255] : colors[label]
      const b=f===focus ? 1 : this.shade[f]*(label ? .72 : 1)+(label ? .28 : 0)
      out[k*4]=c[0]*b; out[k*4+1]=c[1]*b; out[k*4+2]=c[2]*b; out[k*4+3]=255
    }
    this.ctx.putImageData(this.image,0,0)
  }
  face(x,y) {
    const {width:w,height:h}=this.canvas
    return (x<0||y<0||x>=w||y>=h) ? -1 : this.ids[Math.floor(y)*w+Math.floor(x)]
  }
  hit(x,y) {
    const face=this.face(x,y)
    if(face<0) return null
    const i=face*9,p=this.projected
    const dx=Math.floor(x)+.5-(p[i]*this.scale+this.tx)
    const dy=Math.floor(y)+.5-(p[i+1]*this.scale+this.ty)
    const ux=(p[i+3]-p[i])*this.scale,uy=(p[i+4]-p[i+1])*this.scale
    const vx=(p[i+6]-p[i])*this.scale,vy=(p[i+7]-p[i+1])*this.scale
    const det=ux*vy-vx*uy
    const u=(dx*vy-dy*vx)/det, v=(dy*ux-dx*uy)/det
    const weights=[1-u-v,u,v].map(a=>Math.max(0,Math.min(1,a)))
    return {face,weights,localM:this.interpolate(this.local,face,weights)}
  }
  interpolate(buffer,face,weights) {
    return [0,1,2].map(k=>dot(weights,[buffer[9*face+k],buffer[9*face+3+k],buffer[9*face+6+k]]))
  }
  screen(mark) {
    const [x,y]=this.interpolate(this.projected,mark.face,mark.weights)
    return [x*this.scale+this.tx,y*this.scale+this.ty]
  }
}
