import os
import sys, pickle, zipfile, numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import vol_muscles as VM
def cluster(v, f, cell):
    q = np.floor(v / cell).astype(np.int64); _, inv, cnt = np.unique(q, axis=0, return_inverse=True, return_counts=True); inv = inv.ravel()
    nv = np.zeros((cnt.size, 3)); np.add.at(nv, inv, v); nv /= cnt[:, None]; nf = inv[f]
    ok = (nf[:, 0] != nf[:, 1]) & (nf[:, 1] != nf[:, 2]) & (nf[:, 0] != nf[:, 2]); nf = nf[ok]
    used = np.unique(nf); remap = -np.ones(len(nv), int); remap[used] = np.arange(len(used)); return nv[used], remap[nf]
def to_usd(v): return np.stack([-v[:, 2], v[:, 1], v[:, 0]], 1)        # +x anterior,+y up,+z right -> USD Y-up, front = +Z
def mesh_usda(name, v, f, mat):
    pts = ', '.join(f'({a:.5f}, {b:.5f}, {c:.5f})' for a, b, c in v); idx = ', '.join(str(i) for i in f.ravel())
    return (f'    def Mesh "{name}" (prepend apiSchemas = ["MaterialBindingAPI"])\n    {{\n        uniform bool doubleSided = 1\n'
            f'        int[] faceVertexCounts = [{", ".join(["3"] * len(f))}]\n        int[] faceVertexIndices = [{idx}]\n        point3f[] points = [{pts}]\n'
            f'        uniform token subdivisionScheme = "none"\n        rel material:binding = </Root/Materials/{mat}>\n    }}\n')
def material(name, rgb, rough=0.6):
    return (f'        def Material "{name}"\n        {{\n            token outputs:surface.connect = </Root/Materials/{name}/S.outputs:surface>\n'
            f'            def Shader "S"\n            {{\n                uniform token info:id = "UsdPreviewSurface"\n                color3f inputs:diffuseColor = ({rgb[0]}, {rgb[1]}, {rgb[2]})\n'
            f'                float inputs:roughness = {rough}\n                float inputs:metallic = 0\n                token outputs:surface\n            }}\n        }}\n')
def write_usdz(path, usda_text, name='model.usda'):
    data = usda_text.encode()
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_STORED) as z:
        zi = zipfile.ZipInfo(name, date_time=(2027, 1, 1, 0, 0, 0)); zi.compress_type = zipfile.ZIP_STORED
        hdr = 30 + len(name.encode()); pad = (64 - hdr % 64) % 64
        if pad and pad < 4: pad += 64
        zi.extra = (b'\x34\x12' + (pad - 4).to_bytes(2, 'little') + b'\x00' * (pad - 4)) if pad else b''
        z.writestr(zi, data)
    with open(path, 'rb') as fh: b = fh.read()
    off = 30 + len(name) + len(zi.extra); assert off % 64 == 0, off
if __name__ == '__main__':
    d = pickle.load(open(sys.argv[1], 'rb')); lo, shape, h = d['G']; occ = np.load(os.environ.get('OUT_DIR', '.') + '/bone_occ.npy')
    from skimage.measure import marching_cubes
    bv, bf, _, _ = marching_cubes(ndi.gaussian_filter(occ.astype(np.float32), 0.8), 0.5); bv = lo + bv * h; bv = VM.taubin(bv, bf, 10)
    bv, bf = cluster(bv, bf, 0.003)
    allv = np.concatenate([bv] + [m['v'] for m in d['res'].values() if len(m['v'])]); ctr = allv.mean(0); ctr[1] = allv[:, 1].min()
    GROUP = lambda k: ('MuscleSpine' if any(x in k for x in ('multifidus', 'longissimus', 'iliocostalis', 'spinalis', 'paravertebral')) else
                       'MuscleDeep' if any(x in k for x in ('subscap', 'supraspin', 'infraspin', 'teres', 'serratus', 'rhomboid', 'levator', 'scalen', 'splenius', 'pectoralis_minor', 'intercost')) else 'Muscle')
    out = ['#usda 1.0\n(\n    defaultPrim = "Root"\n    metersPerUnit = 1\n    upAxis = "Y"\n)\n\ndef Xform "Root"\n{\n    def Scope "Materials"\n    {\n',
           material('Bone', (0.89, 0.85, 0.74), 0.7), material('Muscle', (0.70, 0.16, 0.14), 0.5), material('MuscleDeep', (0.58, 0.12, 0.11), 0.5), material('MuscleSpine', (0.62, 0.15, 0.13), 0.5), '    }\n']
    out.append(mesh_usda('Bones', to_usd(bv - ctr), bf, 'Bone')); nf = len(bf)
    for k, m in d['res'].items():
        if not len(m['f']) or m.get('hidden'): continue
        v, f = cluster(m['v'].astype(float), m['f'], float(sys.argv[3]) if len(sys.argv) > 3 else 0.0025)
        if len(f) == 0: continue
        nm = ''.join(ch if ch.isalnum() else '_' for ch in k); out.append(mesh_usda(nm, to_usd(v - ctr), f, GROUP(k))); nf += len(f)
    out.append('}\n'); txt = ''.join(out); write_usdz(sys.argv[2], txt)
    print('faces', nf, 'usda MB %.1f' % (len(txt) / 1e6))
