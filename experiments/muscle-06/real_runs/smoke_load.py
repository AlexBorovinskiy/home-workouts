import os, sys, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import real_bones as RB
for cls in (RB.Bones, RB.Bones2):
    B = cls(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST'])
    for b in ['C3', 'T7', 'L2', 'sacrum', 'sternum', 'skull', 'rib1_L', 'rib12_R', 'scapula_L', 'clavicle_R', 'humerus_L', 'hip_R', 'capitate_L', 'mc3_R']:
        RB._bone_tris(B, b)
print('smoke ok')
