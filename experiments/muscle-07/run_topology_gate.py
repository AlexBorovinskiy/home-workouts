import sys, os, pickle, json, time, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import topology_gate as TG
D = pickle.load(open(sys.argv[1], 'rb'))['res']; keys = open(sys.argv[2]).read().split(','); out = {}; t0 = time.time()
for k in keys:
    m = D[k]; r = TG.gate(m['v'].astype(float), m['f']); out[k] = r
    print(k, r['verdict'], r['failing'], r['components'], r.get('T5_self_strict'), r.get('T5_self_boundary'), '%.0fs' % (time.time() - t0), flush=True)
json.dump(out, open(sys.argv[3], 'w'), indent=1)
