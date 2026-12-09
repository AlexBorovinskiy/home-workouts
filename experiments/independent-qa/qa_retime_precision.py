# Run: python qa_retime_precision.py /path/to/retime_frames.py
import runpy, sys, copy, numpy as np
m=runpy.run_path(sys.argv[1])
def frame(y, x):
    return dict(com=[0,y,0], pelvis=dict(trunk_pitch_deg=0), joints=dict.fromkeys(['knee_flex_deg','shank_inclination_deg','tibial_rotation_deg','subtalar_deg','heel_roll_deg','talocrural_rot_deg'],0), bones_right={'test':[1,0,0,x]})
F=[frame(0,0),frame(0.1,1),frame(0.1+1e-12,2)]
keep,t=m['path_times'](F,2)
print('ordinary',keep,t.tolist(), 'strict',bool(np.all(np.diff(t)>0)))
# Distinct matrix and tiny positive path after a large accumulated path.
F=[frame(0,0),frame(1,1),frame(1,2)]
F[-1]['joints']['knee_flex_deg']=1e-14
keep,t=m['path_times'](F,2)
print('precision',keep,t.tolist(),'strict',bool(np.all(np.diff(t)>0)))
assert keep==[0,1,2]
assert np.all(np.diff(t)>0), 'distinct poses have identical timestamps'
