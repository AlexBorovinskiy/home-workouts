/* Orthographic diagnostic only. Coordinates are projected to pixels with
 * +z toward the observer. Per-pixel smooth normals, one depth buffer. */
#include <math.h>
#include <stdint.h>

static double light(double x, double y, double z) {
    double inv = 1.0/sqrt(x*x+y*y+z*z+1e-30);
    x *= inv; y *= inv; z *= inv;
    double key = fmax(0., -.645*x-.485*y+.590*z);
    double fill = fmax(0., .62*x+.18*y+.76*z);
    double gleam = pow(fmax(0., -.358*x-.270*y+.894*z), 24.);
    return .39 + .50*key + .18*fill + .14*gleam;
}

void render(int w, int h, int count, const double *points, const double *normal,
            const int32_t *faces, const double *colour, double *depth, uint8_t *out) {
    for (int f=0; f<count; ++f) {
        int ia=3*faces[3*f], ib=3*faces[3*f+1], ic=3*faces[3*f+2];
        const double *a=points+ia, *b=points+ib, *c=points+ic;
        double u=b[0]-a[0], v=b[1]-a[1], l=c[0]-a[0], m=c[1]-a[1];
        double det = u*m-v*l;
        if (det == 0.) continue;
        int low = (int) fmax(0., ceil(fmin(a[1],fmin(b[1],c[1]))));
        int high = (int) fmin(h-1, floor(fmax(a[1],fmax(b[1],c[1]))));
        int left = (int) fmax(0., ceil(fmin(a[0],fmin(b[0],c[0]))));
        int right = (int) fmin(w-1, floor(fmax(a[0],fmax(b[0],c[0]))));
        for (int y=low; y<=high; ++y) {
            for (int x=left; x<=right; ++x) {
                double s=((x-a[0])*m-(y-a[1])*l)/det;
                double t=((y-a[1])*u-(x-a[0])*v)/det;
                double r=1.-s-t;
                if (s<0. || t<0. || r<0.) continue;
                int j=y*w+x;
                double z=r*a[2]+s*b[2]+t*c[2];
                if (z<=depth[j]) continue;
                depth[j]=z;
                double n[3];
                for (int k=0; k<3; ++k)
                    n[k]=r*normal[ia+k]+s*normal[ib+k]+t*normal[ic+k];
                double value=light(n[0], n[1], n[2]);
                for (int k=0;k<3;++k)
                    out[3*j+k]=(uint8_t)fmin(255., .5+colour[k]*value);
            }
        }
    }
}
