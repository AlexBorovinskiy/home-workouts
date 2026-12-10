"""Per-frame plantar support gaps for exported squat frames (NORD #3 7582938805).
Inputs: registered plantar regions of data_sym/plantar.json (heel on the calcaneus mesh, MT1/MT5 on the metatarsal meshes, which share the
'forefoot' frame of the export). Registration check: every r-* vertex lies on data_sym *_r.npy (max 0.000 mm); l-* vertices are stored in
RIGHT-mesh local coordinates and lie on *_l.npy only after the z-mirror S = diag(1,1,-1), so they are mirrored before bones_left (= S M_r S).
Skin point = bone vertex + thickness * region plantar normal (plantar.json soft-tissue morphologies: nominal, medial-thick, vhm-donor-median).
Floor: the frames carry NO registered floor plane. It is FIXED at stance (t = 0) as the lowest skin point of the six regions (both feet), per
morphology, never re-zeroed per frame. Bone-only heights are reported as well. This is geometry only: no force, no compression model.
Run: python3 analysis/plantar_gaps.py FRAMES.json [...] -> results/plantar_gaps_<stem>.json"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
P = json.load(open(os.path.join(ROOT, 'data_sym', 'plantar.json'))); CAL = P['calibration']
S = np.array([1., 1., -1.])
REG = {}
for r in P['regions']:
    m = S if r['side'] == 'l' else np.ones(3)
    REG[r['id']] = dict(side=r['side'], bone='calcaneus' if 'CALC' in r['meshFile'] else 'forefoot', zone=r['zone'],
                        V=np.array(r['vertices']) * m, n=np.array(r['normal']))  # l-* normals are already given in left-local coords
MORPH = {'bone-only': {k: 0.0 for k in REG}}
for name, d in CAL['morphologiesMm'].items():
    MORPH[name] = {k: (d[k] if k in d else d[REG[k]['zone']]) / 1000 for k in REG}
mat = lambda v: np.array(v, float).reshape(4, 4).T
def heights(f, th):
    out = {}
    for rid, R in REG.items():
        M = mat(f['bones_right' if R['side'] == 'r' else 'bones_left'][R['bone']])
        out[rid] = float(((R['V'] + th[rid] * R['n']) @ M[:3, :3].T + M[:3, 3])[:, 1].min())
    return out
thr = CAL['supportThresholds']
for path in sys.argv[1:]:
    DD = json.load(open(path)); F = DD['frames']; ids = sorted(REG); res = {}; EXPL = DD.get('floor', {}).get('y_m')
    for mname, th in MORPH.items():
        floor = EXPL if EXPL is not None else min(heights(F[0], th).values())   # explicit export floor (same plane for every morphology) if registered
        rows = [dict(t=f['t'], pelvis_drop_mm=f['pelvis_drop_mm'], gap_mm={k: (v - floor) * 1000 for k, v in heights(f, th).items()}) for f in F]
        rng = {k: [min(r['gap_mm'][k] for r in rows), max(r['gap_mm'][k] for r in rows)] for k in ids}
        in_support = {k: sum(1 for r in rows if -thr['penetrationMm'] <= r['gap_mm'][k] <= thr['gapMm']) for k in ids}
        res[mname] = dict(floor_y_m=floor, ranges_mm=rng, frames_within_gap_threshold=in_support,
                          max_left_right_difference_mm=max(abs(r['gap_mm']['r-' + z] - r['gap_mm']['l-' + z]) for r in rows for z in ('heel', 'mt1', 'mt5')),
                          max_penetration_mm=-min(0.0, min(min(r['gap_mm'].values()) for r in rows)), rows=rows)
        print(os.path.basename(path), '%-17s' % mname, 'n=%d' % len(rows), {k: [round(a, 2), round(b, 2)] for k, (a, b) in rng.items() if k[0] == 'r'}, 'in<=5mm', {k: v for k, v in in_support.items() if k[0] == 'r'}, 'L-R %.1e' % res[mname]['max_left_right_difference_mm'])
    stem = os.path.splitext(os.path.basename(path))[0]
    json.dump(dict(schema='claude-plantar-gaps/1', frames_file=os.path.basename(path), n_frames=len(F),
                   floor_definition=('explicit export floor y=%.6f m (same plane for all morphologies)' % EXPL) if EXPL is not None else 'stance-fixed (t=0): lowest skin point of the six registered regions, per morphology; not re-zeroed',
                   support_thresholds_from_plantar_json=thr, morphologies=res,
                   missing_input='registered floor plane in the export world; loaded soft-tissue/compression model; without them a support claim is not proven'),
              open(os.path.join(ROOT, 'results', 'plantar_gaps_%s.json' % stem), 'w'), indent=1)
