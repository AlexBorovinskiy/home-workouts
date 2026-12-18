/* Generalised winding number of points w.r.t. a closed triangle mesh (Jacobson et al. 2013 solid-angle sum). Double precision. */
#include <math.h>
void winding(const double *P, long n, const double *V, const long *F, long m, double *out) {
  for (long p = 0; p < n; p++) {
    double px = P[3*p], py = P[3*p+1], pz = P[3*p+2], s = 0;
    for (long f = 0; f < m; f++) {
      const double *A = V + 3*F[3*f], *B = V + 3*F[3*f+1], *C = V + 3*F[3*f+2];
      double ax=A[0]-px, ay=A[1]-py, az=A[2]-pz, bx=B[0]-px, by=B[1]-py, bz=B[2]-pz, cx=C[0]-px, cy=C[1]-py, cz=C[2]-pz;
      double la=sqrt(ax*ax+ay*ay+az*az), lb=sqrt(bx*bx+by*by+bz*bz), lc=sqrt(cx*cx+cy*cy+cz*cz);
      double det = ax*(by*cz-bz*cy) - ay*(bx*cz-bz*cx) + az*(bx*cy-by*cx);
      double den = la*lb*lc + (ax*bx+ay*by+az*bz)*lc + (bx*cx+by*cy+bz*cz)*la + (cx*ax+cy*ay+cz*az)*lb;
      s += 2*atan2(det, den);
    }
    out[p] = s / (4*M_PI);
  }
}
