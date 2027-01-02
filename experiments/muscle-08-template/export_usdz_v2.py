"""USDZ export v2: donor bones from the BoneHub STL triangles (smooth, not voxel), smooth vertex normals for all meshes,
no decimation of muscle meshes unless a cell size is given. PRIVATE output."""
import os, sys, pickle, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-06')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07'))
from export_usdz import cluster, to_usd, material, write_usdz
import real_bones as RB, vol_muscles as VM
def mesh_usda(name, v, f, mat):
    n = VM.vertex_normals(v, f); pts = ', '.join(f'({a:.5f}, {b:.5f}, {c:.5f})' for a, b, c in v); idx = ', '.join(str(i) for i in f.ravel())
    nr = ', '.join(f'({a:.4f}, {b:.4f}, {c:.4f})' for a, b, c in n)
    return (f'    def Mesh "{name}" (prepend apiSchemas = ["MaterialBindingAPI"])\n    {{\n        uniform bool doubleSided = 1\n'
            f'        int[] faceVertexCounts = [{", ".join(["3"] * len(f))}]\n        int[] faceVertexIndices = [{idx}]\n        point3f[] points = [{pts}]\n'
            f'        normal3f[] normals = [{nr}] (\n            interpolation = "vertex"\n        )\n'
            f'        uniform token subdivisionScheme = "none"\n        rel material:binding = </Root/Materials/{mat}>\n    }}\n')
def weld(T):
    V = T.reshape(-1, 3); q = np.round(V / 1e-7).astype(np.int64); u, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    F = inv.reshape(-1, 3); F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]; return V[first], F
if __name__ == '__main__':
    d = pickle.load(open(sys.argv[1], 'rb')); cell = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07', 'run_volumetric.py')).read(); exec(src[src.index('BONES ='):src.index('tris = lambda')])
    B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); bones = []
    for b in BONES:
        v, f = weld(RB._bone_tris(B, b)[0]); v, f = cluster(v, f, float(__import__('os').environ.get('BCELL', 0.0025))); bones.append((b, v, f))
    allv = np.concatenate([v for _, v, _ in bones]); ctr = allv.mean(0); ctr[1] = allv[:, 1].min()
    GROUP = lambda k: ('MuscleSpine' if any(x in k for x in ('multifidus', 'longissimus', 'iliocostalis', 'spinalis', 'semispinalis', 'paravertebral')) else
                       'MuscleDeep' if any(x in k for x in ('subscap', 'supraspin', 'infraspin', 'teres', 'serratus', 'rhomboid', 'levator', 'scalen', 'splenius', 'pectoralis_minor', 'intercost', 'subclav', 'coracobrach', 'brachialis')) else 'Muscle')
    out = ['#usda 1.0\n(\n    defaultPrim = "Root"\n    metersPerUnit = 1\n    upAxis = "Y"\n)\n\ndef Xform "Root"\n{\n    def Scope "Materials"\n    {\n',
           material('Bone', (0.89, 0.85, 0.74), 0.7), material('Muscle', (0.70, 0.16, 0.14), 0.45), material('MuscleDeep', (0.60, 0.13, 0.12), 0.45), material('MuscleSpine', (0.64, 0.15, 0.13), 0.45), '    }\n']
    nf = 0
    for b, v, f in bones: out.append(mesh_usda('Bone_' + b, to_usd(v - ctr), f, 'Bone')); nf += len(f)
    for k, m in d['res'].items():
        if not len(m['f']) or m.get('hidden'): continue
        v, f = (cluster(m['v'].astype(float), m['f'], cell) if cell > 0 else (m['v'].astype(float), m['f']))
        if len(f) == 0: continue
        nm = ''.join(ch if ch.isalnum() else '_' for ch in k); out.append(mesh_usda(nm, to_usd(v - ctr), f, GROUP(k))); nf += len(f)
    out.append('}\n'); txt = ''.join(out); write_usdz(sys.argv[2], txt); print('faces', nf, 'usda MB %.1f' % (len(txt) / 1e6))
