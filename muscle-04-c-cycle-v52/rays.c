/* Same maximum projected depth as visibility51.nearest. The grid only culls disjoint boxes. */
#include <math.h>
#include <stdlib.h>
#include <stdint.h>
#define BIN 128
static int cell(double x, double low, double step) {
    int idx = (int)floor((x-low)*step);
    return idx >= BIN ? BIN-1 : idx < 0 ? 0 : idx;
}

int rays(int n, int m, const double *q, const double *t, double *top, int32_t *ids) {
    if (n < 1 || m < 1) return 1;
    int heads[BIN*BIN], *next = malloc((size_t)n*sizeof(int));
    if (!next) return 2;
    double x0=q[0], x1=x0, y0=q[1], y1=y0;
    for (int i=0; i<n; i++) {
        x0=fmin(x0,q[3*i]); x1=fmax(x1,q[3*i]);
        y0=fmin(y0,q[3*i+1]); y1=fmax(y1,q[3*i+1]);
        ids[i]=-1; top[i]=-INFINITY;
    }
    double sx = BIN/fmax(x1-x0,1.), sy = BIN/fmax(y1-y0,1.);
    for(int i=0; i<BIN*BIN; i++) heads[i]=-1;
    for(int i=0; i<n; i++) {
        int j = cell(q[3*i],x0,sx)+BIN*cell(q[3*i+1],y0,sy);
        next[i]=heads[j]; heads[j]=i;
    }
    for(int j=0; j<m; j++) {
        const double *a=t+9*j, *b=a+3, *c=b+3;
        double l=fmin(a[0],fmin(b[0],c[0])), r=fmax(a[0],fmax(b[0],c[0]));
        if (r<x0 || l>x1) continue;
        double d=fmin(a[1],fmin(b[1],c[1])), u=fmax(a[1],fmax(b[1],c[1]));
        if (u<y0 || d>y1) continue;
        double ax=b[0]-a[0], ay=b[1]-a[1], bx=c[0]-a[0], by=c[1]-a[1];
        double det=ax*by-ay*bx;
        if (!det) continue;
        int lo=cell(l,x0,sx), hi=cell(r,x0,sx), upper=cell(u,y0,sy);
        for(int y=cell(d,y0,sy); y<=upper; y++) {
            for(int x=lo; x<=hi; x++) {
                for(int i=heads[x+BIN*y]; i!=-1; i=next[i]) {
                    const double *p=q+3*i;
                    if (p[0]<l || p[0]>r || p[1]<d || p[1]>u) continue;
                    double vx=p[0]-a[0], vy=p[1]-a[1];
                    double s=(vx*by-vy*bx)/det, h=(ax*vy-ay*vx)/det;
                    if (s<0 || h<0 || s+h>1) continue;
                    double z=a[2]+s*(b[2]-a[2])+h*(c[2]-a[2]);
                    if (z>top[i]) { top[i]=z; ids[i]=j; }
                }
            }
        }
    }
    free(next);
    return 0;
}
