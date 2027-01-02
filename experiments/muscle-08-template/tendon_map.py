"""Tendon / aponeurosis map for display: a vertex is tendinous where the muscle solid is locally thin. Solid by
scanline parity (1 mm), local half-thickness = grey dilation (4 mm) of the EDT sampled at the vertex; tendinous if
< thr. Display material only (no anatomical claim about the tendon boundary)."""
import numpy as np
from scipy import ndimage as ndi
from solid_remesh import solid_voxels


def tendon_vertices(v, f, h=0.001, thr=0.0016, reach=4):
    M, lo = solid_voxels(np.asarray(v, float), np.asarray(f, np.int64), h); E = ndi.distance_transform_edt(M) * h
    Ed = ndi.grey_dilation(E, size=(2 * reach + 1,) * 3); I = np.clip(np.round((np.asarray(v) - lo) / h).astype(int), 0, np.array(M.shape) - 1)
    ht = Ed[tuple(I.T)]; return ht < thr, ht
