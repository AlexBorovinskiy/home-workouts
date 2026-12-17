"""Hip pre-rig overlap (-0.67 mm, raw VHM femur/pelvis pair, right): is its size within the resolution of the surfaces?
Compares the 38 known raw crossing triangles (hip_raw_vs_rig_glideBs3.json) with (a) mesh edge length, (b) each surface's own
deviation from its least-squares sphere (head; acetabulum), (c) the joint-space distribution between them. A resolution
argument, not a proof of cause: the donor's true cartilage space and the segmentation pipeline are not available.
VHM Male CT: axial images at 1 mm intervals, 512 x 512 (NLM). Output: summary only (no coordinates)."""
import os, json, numpy as np
from scipy.optimize import least_squares
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
d = json.load(open(os.path.join(ROOT, 'results', 'hip_raw_vs_rig_glideBs3.json')))
FR = np.load(os.path.join(ROOT, 'data', 'vhm', 'femur_right_world.npy')).astype(float).reshape(-1, 3, 3)
PL = np.load(os.path.join(ROOT, 'data', 'vhm', 'hip_right_world.npy')).astype(float).reshape(-1, 3, 3)
c0 = np.array(d['raw_contact_sphere_centre']); R0 = d['raw_sphere_R_mm'] / 1000
fi = np.array(d['raw_crossing_region']['femur_triangle_ids']); pi = np.array(d['raw_crossing_region']['pelvis_triangle_ids'])
edges = lambda T: np.linalg.norm(T[:, [1, 2, 0]] - T, axis=2).ravel()
fit = lambda P, x0: least_squares(lambda x: np.linalg.norm(P - x[:3], axis=1) - x[3], x0).x
def sphere(V, x0, band0, band):
    P = V[np.abs(np.linalg.norm(V - x0[:3], axis=1) - x0[3]) < band0]; x = fit(P, x0)
    for _ in range(3): P = V[np.abs(np.linalg.norm(V - x[:3], axis=1) - x[3]) < band]; x = fit(P, x)
    return x, np.linalg.norm(P - x[:3], axis=1) - x[3], P
V = np.unique(FR.reshape(-1, 3), axis=0); W = np.unique(PL.reshape(-1, 3), axis=0)
xh, rh, _ = sphere(V, np.r_[c0, R0], 0.004, 0.003); xa, ra, A = sphere(W, np.r_[xh[:3], xh[3] + 0.002], 0.006, 0.003)
cf = np.unique(FR[fi].reshape(-1, 3), axis=0); cp = np.unique(PL[pi].reshape(-1, 3), axis=0)
rcf = np.linalg.norm(cf - xh[:3], axis=1) - xh[3]; rcp = np.linalg.norm(cp - xa[:3], axis=1) - xa[3]
gap = (np.linalg.norm(A - xh[:3], axis=1) - xh[3]) * 1000
u = cf.mean(0) - xh[:3]; u /= np.linalg.norm(u)
out = dict(note=__doc__, overlap_mm=-0.67, ct_slice_interval_mm=1.0,
           mesh_edge_mm=dict(crossing_median=float(np.median(edges(FR[fi])) * 1000), head_median=float(np.median(edges(FR[np.linalg.norm(FR.mean(1) - c0, axis=1) < 0.03])) * 1000)),
           head_sphere=dict(R_mm=float(xh[3] * 1000), residual_sd_mm=float(rh.std() * 1000), residual_p95_mm=float(np.percentile(rh, 95) * 1000),
                            crossing_vertices_residual_mean_mm=float(rcf.mean() * 1000), crossing_vertices_residual_max_mm=float(rcf.max() * 1000)),
           acetabulum_sphere=dict(R_mm=float(xa[3] * 1000), residual_sd_mm=float(ra.std() * 1000), residual_p5_mm=float(np.percentile(ra, 5) * 1000),
                                  crossing_vertices_residual_mean_mm=float(rcp.mean() * 1000), crossing_vertices_residual_min_mm=float(rcp.min() * 1000)),
           centre_offset_head_acetabulum_mm=float(np.linalg.norm(xh[:3] - xa[:3]) * 1000),
           joint_space_vs_head_sphere_mm=dict(p5=float(np.percentile(gap, 5)), median=float(np.median(gap)), p95=float(np.percentile(gap, 95)), min=float(gap.min()), n=len(gap)),
           crossing_direction_world=dict(anterior=float(u[0]), superior=float(u[1]), lateral=float(u[2])))
json.dump(out, open(os.path.join(ROOT, 'results', 'hip_raw_noise.json'), 'w'), indent=1); print(json.dumps({k: v for k, v in out.items() if k != 'note'}, indent=1))
