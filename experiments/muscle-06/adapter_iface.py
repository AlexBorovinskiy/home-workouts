"""MUSCLE-06 bone-binding interface (contract of Codex Lead #8149939879 / #8150082462).

Claude has no access to the private binding kit; this module implements the published
interface only and is tested on synthetic tracks. Real matrices stay private (Lead/Nord run them).

Track: float64 array (T, N, 4, 4) of matrixWorld, read from column-major Float64 LE (Three.js
order), metres, +X forward, +Y up, +Z right, no mirroring. T = 271 samples (k/60 s, k=0..270),
N = 160 bone slots. Rest = sample 0 = start of motion C (not an anatomical neutral).
  local(slot, p_world)      -> p_local = inv(M_slot(0)) @ p_world
  position(slot, p_local)   -> (T, 3) = M_slot(t) @ p_local
"""
import hashlib
import numpy as np

T_SAMPLES, N_SLOTS = 271, 160

def from_column_major(buf, t=T_SAMPLES, n=N_SLOTS):
    a = np.frombuffer(buf, dtype='<f8')
    if a.size != t * n * 16:
        raise ValueError(f'expected {t*n*16} float64, got {a.size}')
    return a.reshape(t, n, 4, 4).transpose(0, 1, 3, 2).copy()   # column-major -> row-major 4x4

def to_column_major(track):
    return np.ascontiguousarray(track.transpose(0, 1, 3, 2)).astype('<f8').tobytes()

def sha256_track(track, sample=None):
    tr = track if sample is None else track[sample:sample + 1]
    return hashlib.sha256(to_column_major(tr)).hexdigest()

def validate(track, t=T_SAMPLES, n=N_SLOTS, max_extent_m=5.0):
    """Reject the failure classes Lead/Nord listed (#8150394216): wrong shape/dtype, NaN, mm, mirror,
    transposed (translation in bottom row), frozen motion. Returns list of problems (empty = OK)."""
    p = []
    if track.dtype != np.float64: p.append('dtype is not float64')
    if track.shape != (t, n, 4, 4): p.append(f'shape {track.shape} != {(t, n, 4, 4)}')
    if p: return p
    if not np.isfinite(track).all(): p.append('non-finite values')
    if np.abs(track[:, :, 3, :3]).max() > 1e-9 or np.abs(track[:, :, 3, 3] - 1).max() > 1e-9:
        p.append('bottom row is not [0 0 0 1] (transposed or wrong layout)')
    det = np.linalg.det(track[:, :, :3, :3])
    if (det <= 0).any(): p.append('non-positive determinant (mirror)')
    if np.abs(track[:, :, :3, 3]).max() > max_extent_m: p.append('translation beyond metres range (mm instead of m?)')
    if np.allclose(track, track[:1]): p.append('frozen motion (all samples equal sample 0)')
    return p

def sha256_names(names):
    """Named slot order hash (Lead #8150944975): one name per line, UTF-8, '\n'-joined, no trailing newline."""
    return hashlib.sha256('\n'.join(names).encode('utf-8')).hexdigest()

class Binding:
    """Track hash alone is not enough: on C the pelvis halves 127/128 carry identical matrices, so a
    label swap leaves the track SHA unchanged. Binding therefore also pins the named slot order."""
    def __init__(self, track, slot_names, expected_names_sha=None, expected_track_sha=None, aliases=None, expected_index=None):
        """slot_names: the source names in bank order (e.g. from slots.json, unchanged). aliases: short name ->
        full source name (Lead #8154652940: QL code uses short names like 'hip_R', 'L3'). expected_index: short
        name -> index the alias must land on (slots_group1.SLOTS by default); a mismatch, e.g. a side swap in the
        alias table, raises instead of silently binding the wrong bone."""
        probs = validate(track)
        if probs: raise ValueError('; '.join(probs))
        if slot_names is None or len(slot_names) != track.shape[1] or len(set(slot_names)) != len(slot_names):
            raise ValueError('slot_names must be a list of unique names, one per slot')
        if expected_names_sha is not None and sha256_names(slot_names) != expected_names_sha:
            raise ValueError('named slot order hash mismatch (expected_names_sha is sha256 of the names joined by LF without a trailing LF, i.e. sha256_names(); it is NOT the sha256 of the slots.json bytes)')
        if expected_track_sha is not None and sha256_track(track) != expected_track_sha:
            raise ValueError('track hash mismatch')
        self.M = track
        self.inv0 = np.linalg.inv(track[0])
        self.names = list(slot_names)
        self.index = {n: i for i, n in enumerate(self.names)}
        self.aliases = {}
        if aliases:
            if expected_index is None:
                from slots_group1 import SLOTS as expected_index
            for short, full in aliases.items():
                if full not in self.index: raise KeyError(f'alias {short!r} -> {full!r}: full name not in slot names')
                if short in self.index and self.index[short] != self.index[full]:
                    raise ValueError(f'alias {short!r} collides with a different source name')
                i = self.index[full]
                if short in expected_index and expected_index[short] != i:
                    raise ValueError(f'alias {short!r} -> {full!r} lands on index {i}, expected {expected_index[short]}')
                self.aliases[short] = full

    def _slot(self, slot):
        if isinstance(slot, str):
            name = self.aliases.get(slot, slot)
            if name not in self.index:
                raise KeyError(f'unknown slot name {slot!r}' + ('' if slot in self.aliases else ' (no alias; pass aliases=short->full)'))
            return self.index[name]
        if isinstance(slot, (bool, np.bool_)) or not isinstance(slot, (int, np.integer)):
            raise TypeError('slot must be a name or a non-negative int')
        if not 0 <= slot < self.M.shape[1]:
            raise IndexError(f'slot {slot} out of range 0..{self.M.shape[1]-1} (negative indices are forbidden)')
        return int(slot)

    def local(self, slot, p_world):
        p = np.append(np.asarray(p_world, float), 1.0)
        return (self.inv0[self._slot(slot)] @ p)[:3]

    def position(self, slot, p_local):
        p = np.append(np.asarray(p_local, float), 1.0)
        return (self.M[:, self._slot(slot)] @ p)[:, :3]

    def roundtrip_error(self, slot, p_world):
        return float(np.abs(self.position(slot, self.local(slot, p_world))[0] - np.asarray(p_world)).max())

def synthetic_track(seed=0, t=T_SAMPLES, n=N_SLOTS, amp=0.6):
    """Rigid random motions in metres; for tests only."""
    rng = np.random.default_rng(seed)
    out = np.zeros((t, n, 4, 4))
    axes = rng.normal(size=(n, 3)); axes /= np.linalg.norm(axes, axis=1, keepdims=True)
    base = rng.uniform(-0.5, 0.5, size=(n, 3)) + np.array([0, 1.0, 0])
    for k in range(t):
        ang = amp * np.sin(2 * np.pi * k / (t - 1)) * (1 + np.arange(n) / n)
        for j in range(n):
            a, x = ang[j], axes[j]
            K = np.array([[0, -x[2], x[1]], [x[2], 0, -x[0]], [-x[1], x[0], 0]])
            R = np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K
            out[k, j, :3, :3] = R
            out[k, j, :3, 3] = base[j] + 0.05 * np.sin(2 * np.pi * k / (t - 1)) * x
            out[k, j, 3, 3] = 1
    return out
