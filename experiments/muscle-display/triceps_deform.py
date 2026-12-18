"""MUSCLE-04 (#7839862365, spec #7840868720): reference DISPLAY deformation for the triceps surae + shared Achilles on the
c06-R309 cycle. Visual deformation only - not a physical model, no forces, no activation (force=none stays).

Rules (explicit assumptions):
  1. Tendon of constant length (rigid-tendon display assumption, as mtu.MTUState.rigid_tendon_split): the visible Achilles keeps
     its standing length L_T from `heel`; the muscle-tendon junction `join` SLIDES along the direction from heel towards the mean
     of the three penultimate belly guides. All MTU length change goes into the bellies.
  1b. Uniform belly stretch: each belly's sections keep their standing ARC-LENGTH FRACTION along the belly polyline (proximal
      guide .. join), so the length change is spread along the whole belly instead of the tapered last segment.
  2. Isochoric bellies: each belly's cross-sections are scaled uniformly by s(t) = sqrt(V0 / V_raw(t)), so the belly volume
     (elliptic frustum sum over the guides) equals its standing volume at every key.
Input: the display profiles of a MUSCLE-03/04 build (private; read from its index.html) and the pinned motion
(squat_frames_tripod_sup.json @ 30e58d40, blob 32fddda7...). Output: private per-key sections (OUT) + public summary (stdout).
Usage: python3 triceps_deform.py <unpacked index.html> <frames.json> [OUT.json]"""
import sys, json, hashlib
import numpy as np
TRICEPS = ('gastroc_med', 'gastroc_lat', 'soleus')

def load(index_html, frames):
    s = open(index_html).read(); j = s.rfind('{"schema":"muscle-0', 0, s.find('"profiles"')); d, _ = json.JSONDecoder().raw_decode(s, j)
    return d['profiles'], json.load(open(frames))['frames']

def frustum_volume(pts, radii):
    V = 0.0
    for (p, q), (ra, rb) in zip(zip(pts, pts[1:]), zip(radii, radii[1:])):
        h = np.linalg.norm(q - p); A1, A2 = ra[0] * ra[1], rb[0] * rb[1]; V += np.pi * h / 3 * (A1 + np.sqrt(A1 * A2) + A2)
    return V

def main(index_html, frames_path, out=None):
    P, F = load(index_html, frames_path)
    M = lambda f, b: np.reshape(f['bones_right'][b], (4, 4), order='F')
    W = lambda f, g: (M(f, g['body']) @ np.r_[g['local'], 1])[:3]
    for k in TRICEPS: assert P[k][-1] == P['achilles'][0], 'contract: belly end == achilles start'
    heel_g = P['achilles'][-1]; join_g = P['achilles'][0]
    f0 = F[0]; LT = float(np.linalg.norm(W(f0, heel_g) - W(f0, join_g)))
    V0 = {k: frustum_volume([W(f0, g) for g in P[k]], [g['radii'] for g in P[k]]) for k in TRICEPS}
    def fractions(pts):
        c = np.r_[0, np.cumsum([np.linalg.norm(b - a) for a, b in zip(pts, pts[1:])])]; return c / c[-1]
    def along(line, u):
        c = np.r_[0, np.cumsum([np.linalg.norm(b - a) for a, b in zip(line, line[1:])])]; s_ = u * c[-1]; out = []
        for x in s_:
            i = min(int(np.searchsorted(c, x, side='right')) - 1, len(line) - 2); w = (x - c[i]) / (c[i + 1] - c[i]) if c[i + 1] > c[i] else 0.0
            out.append(line[i] + w * (line[i + 1] - line[i]))
        return out
    U = {k: fractions([W(f0, g) for g in P[k]]) for k in TRICEPS}
    rows, stats = [], {k: dict(V=[], Lraw=[], L=[], s=[]) for k in TRICEPS}; stats['achilles'] = dict(L=[], Lraw=[])
    for f in F:
        heel = W(f, heel_g); prevs = np.array([W(f, P[k][-2]) for k in TRICEPS]); d = prevs.mean(0) - heel; d /= np.linalg.norm(d)
        join = heel + LT * d; join_raw = W(f, join_g)
        stats['achilles']['L'].append(float(np.linalg.norm(join - heel))); stats['achilles']['Lraw'].append(float(np.linalg.norm(join_raw - heel)))
        row = dict(t=f['t'], join=join.tolist(), heel=heel.tolist(), bellies={})
        for k in TRICEPS:
            line = [W(f, g) for g in P[k][:-1]] + [join]; rad = [g['radii'] for g in P[k]]
            pts = along(line, U[k])
            Vr = frustum_volume(pts, rad); s = float(np.sqrt(V0[k] / Vr)) if Vr > 0 else float('nan')
            radS = [[r[0] * s, r[1] * s] for r in rad]
            st = stats[k]; st['V'].append(frustum_volume(pts, radS)); st['s'].append(s)
            st['L'].append(float(sum(np.linalg.norm(b - a) for a, b in zip(pts, pts[1:]))))
            st['Lraw'].append(float(sum(np.linalg.norm(W(f, b) - W(f, a)) for a, b in zip(P[k], P[k][1:]))))
            row['bellies'][k] = dict(points=[p.tolist() for p in pts], radii=radS, scale=s)
        rows.append(row)
    summ = dict(tendon_length_mm=dict(display=[1000 * min(stats['achilles']['L']), 1000 * max(stats['achilles']['L'])],
                                      raw=[1000 * min(stats['achilles']['Lraw']), 1000 * max(stats['achilles']['Lraw'])]))
    for k in TRICEPS:
        st = stats[k]; L0 = st['L'][0]
        summ[k] = dict(V0_cm3=V0[k] * 1e6, max_abs_V_rel=float(max(abs(v / V0[k] - 1) for v in st['V'])),
                       belly_length_change_pct=[100 * (min(st['L']) / L0 - 1), 100 * (max(st['L']) / L0 - 1)],
                       raw_guide_length_change_pct=[100 * (min(st['Lraw']) / st['Lraw'][0] - 1), 100 * (max(st['Lraw']) / st['Lraw'][0] - 1)],
                       section_scale=[min(st['s']), max(st['s'])], return_equals_stance=bool(abs(st['L'][-1] - L0) < 1e-12))
    js = [np.array(r['join']) for r in rows]; summ['join_max_step_mm'] = float(max(np.linalg.norm(b - a) for a, b in zip(js, js[1:])) * 1000)
    if out:
        b = json.dumps(dict(schema='muscle-04/triceps-display-deform-v1', assumptions=__doc__.split('Rules (explicit assumptions):')[1].split('Input:')[0].strip(),
                            rows=rows), separators=(',', ':')).encode(); open(out, 'wb').write(b); summ['private_sha256'] = hashlib.sha256(b).hexdigest()
    return summ

if __name__ == '__main__':
    print(json.dumps(main(*sys.argv[1:]), indent=1))
