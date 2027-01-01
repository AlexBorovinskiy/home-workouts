import os
import json, subprocess, os, sys
# MRI mean volumes, Holzbaur et al. 2007 J Biomech 40:742 (cm3): used to calibrate the belly thickness of these muscles
VREF = {'deltoid': 380.5, 'supraspinatus': 50.0, 'infraspinatus': 118.6, 'subscapularis': 164.5, 'teres_minor': 28.0, 'teres_major': 32.7,
        'pectoralis_major': 290.0, 'latissimus_dorsi': 262.3}
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import vol_muscles as VM
# cap: published US mean + 2 SD where available (VM.THICKNESS sources), else 1.5x the provisional value
CAP = {'pectoralis_major': 14.3, 'deltoid': 15.9, 'supraspinatus': 21.7, 'infraspinatus': 28.0, 'teres_minor': 19.8, 'subscapularis': 22.5, 'teres_major': 22.5, 'latissimus_dorsi': 12.0}
T = {}
for it in range(int(sys.argv[1])):
    json.dump(T, open(os.environ.get('OUT_DIR', '.') + '/tovr.json', 'w'))
    env = dict(os.environ, R_IC='0.02', TOVR=os.environ.get('OUT_DIR', '.') + '/tovr.json', OUT=os.environ.get('OUT_DIR', '.') + '/muscles_LR.pkl')
    subprocess.run(['python3', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run_volumetric.py'), 'LR'], env=env, check=True, stdout=open(os.environ.get('OUT_DIR', '.') + f'/cal_{it}.log', 'w'), stderr=subprocess.STDOUT)
    vol = json.load(open(os.environ.get('OUT_DIR', '.') + '/muscles_LR.pkl.vol.json')); rep = {}
    for side in 'LR':
        for m, vr in VREF.items():
            keys = [k for k in vol if k.startswith(f'{side}:{m}')]; v = sum(vol[k]['vol_cm3'] for k in keys)
            f = max(0.6, min(1.8, (vr / max(v, 1e-6)) ** 0.5)); rep[f'{side}:{m}'] = (round(v), round(f, 2))
            for k in keys: T[k] = min(CAP[m], (T.get(k) or vol[k]['T']) * f)
    print(it, rep, flush=True); json.dump(dict(rep=rep, T=T), open(os.environ.get('OUT_DIR', '.') + f'/cal_rep_{it}.json', 'w'))
json.dump(T, open(os.environ.get('OUT_DIR', '.') + '/tovr.json', 'w'))
