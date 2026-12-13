// Fixed orthographic cameras. Rasterize actual triangle soup with a z buffer.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>
using namespace std;
struct V {float x,y,z;};
struct RGB {unsigned char r,g,b;};
constexpr int W=680,H=880;
float depth[4][H][W];
RGB image[H][4*W];
vector<V> meshes[160];
void draw(int view,V a,V b,V c){
 int x0=ceilf(min({a.x,b.x,c.x})), x1=floorf(max({a.x,b.x,c.x}));
 if(x0>x1)return; if(x0<=0 || x1>=W-1)abort();
 int y0=ceilf(min({a.y,b.y,c.y})), y1=floorf(max({a.y,b.y,c.y}));
 if(y0>y1)return;
 float u=b.x-a.x,v=b.y-a.y,w=b.z-a.z,p=c.x-a.x,q=c.y-a.y,r=c.z-a.z;
 float nz=u*q-v*p,nx=v*r-w*q,ny=w*p-u*r;
 if(nz==0)return;
 for(int y=max(0,y0);y<=min(H-1,y1);y++)for(int x=max(0,x0);x<=min(W-1,x1);x++){
  float s=((x-a.x)*q-(y-a.y)*p)/nz,t=((y-a.y)*u-(x-a.x)*v)/nz;
  if(s<0||t<0||s+t>1)continue;
  float z=a.z+s*w+t*r;
  if(z<=depth[view][y][x])continue;
  depth[view][y][x]=z;
  float light=.38f+.6f*fabsf((-.32f*nx-.46f*ny+.82f*nz)/sqrtf(nx*nx+ny*ny+nz*nz));
  image[y][view*W+x]={(unsigned char)(246*light),(unsigned char)(236*light),(unsigned char)(211*light)};
 }
}
int main(){
 for(auto &mesh:meshes){
  int n;if(!fread(&n,4,1,stdin))return 1;
  mesh.resize(n);if(fread(mesh.data(),12,n,stdin)!=size_t(n))return 1;
 }
 float m[160][16];
 for(int frame=0;fread(m,sizeof m,1,stdin);frame++){
  if(frame<=40||frame>50){
  #pragma omp parallel for num_threads(2)
  for(int h=0;h<4;h++){
   for(int y=0;y<H;y++)for(int x=0;x<W;x++){
    depth[h][y][x]=-1e6;
    image[y][h*W+x]=(y==806||x==0)?RGB{59,99,111}:RGB{14,26,39};
   }
   float theta=h*0.7853981634f,co=cosf(theta),si=sinf(theta);
   for(int i=0;i<160;i++){
    auto &mesh=meshes[i];auto a=m[i];
    auto project=[&](V v){
     float x=a[0]*v.x+a[4]*v.y+a[8]*v.z+a[12]-.20f;
     float y=a[1]*v.x+a[5]*v.y+a[9]*v.z+a[13];
     float z=a[2]*v.x+a[6]*v.y+a[10]*v.z+a[14];
     return V{340+380*(si*x-co*z),806-380*(y+.96380108855f),380*(co*x+si*z)};
    };
    for(size_t j=0;j<mesh.size();j+=3)draw(h,project(mesh[j]),project(mesh[j+1]),project(mesh[j+2]));
   }
  }}
  fwrite(image,sizeof image,1,stdout);
 }
}
