"""Independent tempo boundary regression. Run python qa_retime_tempo.py [retime_frames.py]."""
import sys, runpy
import numpy as np
T=np.arange(1,1001)/100
end=T*np.arccos(-1.)/np.pi
bad=T[end!=T]
print("endpoint arithmetic false rejects",len(bad),bad[:8])
assert 0.17 in bad
assert 2.0 not in bad
if len(sys.argv)>1:
    m=runpy.run_path(sys.argv[1])
    def frame(y):
        return dict(com=[0,y,0],pelvis=dict(trunk_pitch_deg=0),joints=dict.fromkeys(['knee_flex_deg','shank_inclination_deg','tibial_rotation_deg','subtalar_deg','heel_roll_deg','talocrural_rot_deg'],0),bones_right={'test':[1,0,0,y]})
    for duration in [2.,0.17,0.19,0.34]:
        try:
            k,t=m['path_times']([frame(0),frame(0.1)],duration)
            print(duration,'accepted',t.tolist())
        except ValueError as e:
            print(duration,'rejected',str(e))
