"""LIMITATION (SHOULDER-01, #7783914032/#7783950753): the "shoulder" here is a model proxy point SH_LEN above the hip line on the trunk axis, NOT the anatomical glenohumeral centre; the arm is a rigid 0.62 m rod and the shoulder girdle does not move relative to the thorax. Arm schedules are valid for whole-body balance (arm mass 0.10 BW) but NOT for judging shoulder technique or for rotating arm meshes about this point.

MVP-02: trunk/pelvis contract and arms-forward balance for frames r4.
Legs/pelvis kinematics are taken as given (results/squat_frames_v5d_r4.json). The HAT segment of the leg solve
(0.678 BW, COM 0.34 m above the hip line along the trunk) is split into head+trunk (0.578 BW) and arms (0.10 BW,
Winter/Dempster), with the shoulder line SH_LEN above the hip line along the trunk and the whole-arm COM ARM_COM from
the shoulder. Arms hanging reproduces the original HAT COM exactly (head+trunk COM at 0.361 m). For a shoulder-flexion
schedule (0 -> 90 deg, arms forward horizontal at depth) the trunk pitch is re-solved per frame so that the whole-body
COM x equals that of the frame (same support point). Outputs trunk pitch, pelvis/lumbar split and shoulder/hand paths.
Writes results/trunk_arms_r4.json."""
import os,sys,json
import numpy as np
from scipy.optimize import brentq
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.join(HERE,'..')
FR_IN=os.environ.get('FRAMES','squat_frames_v5d_r4.json'); F=json.load(open(os.path.join(ROOT,'results',FR_IN)))
M=dict(hat=0.678,thigh=0.100,shank=0.0465,arms=0.10); M['ht']=M['hat']-M['arms']
SH_LEN=0.52; ARM_COM=0.32; ARM_LEN=0.62; HAT_COM=0.34
# MVP-12: constant forward offset (mm) of the visual shoulder line from the trunk line at standing (player +X forward);
# the head+trunk COM and the shoulder move with it (rigid upper-spine lean about the hip line).
SH_DX=float(os.environ.get('SH_DX_MM','0'))/1000.0
X_HT=(M['hat']*HAT_COM-M['arms']*(SH_LEN-ARM_COM))/M['ht']      # head+trunk COM above the hip line (arms hanging gives HAT_COM)
LEAN=np.degrees(np.arctan2(SH_DX,SH_LEN))
def unit_trunk(th): t=np.radians(th+LEAN); return np.array([np.sin(t),np.cos(t),0.0])
def com_x(f,th,flex):
    H=np.array([f['pelvis']['hip_centre_right'][0],f['pelvis']['hip_centre_right'][1],0.0])
    legs_x=f['com'][0]*(M['hat']+M['thigh']+M['shank'])-M['hat']*(H[0]+HAT_COM*np.sin(np.radians(f['pelvis']['trunk_pitch_deg'])))
    u=unit_trunk(th); sh=H+SH_LEN*u
    if flex is None: armdir=-u                                                   # arms along the trunk (the leg solve's HAT)
    else: a=np.radians(flex); armdir=np.array([np.sin(a)*1.0,-np.cos(a),0.0])   # world-referenced arm angle from vertical-down (+ forward); NOT trunk-relative: shoulder_flexion_deg is this world angle (legacy name), shoulder_flexion_rel_trunk_deg = world + trunk pitch (TRAINER #7746196136)
    arm=sh+ARM_COM*armdir; ht=H+X_HT*u
    return (legs_x+M['ht']*ht[0]+M['arms']*arm[0])/(M['hat']+M['thigh']+M['shank']), sh, sh+ARM_LEN*armdir
fr=F['frames']; D=max(f['pelvis_drop_mm'] for f in fr)   # all 337 rows (descent, bottom with hold_until, ascent)
rows=[]
for f in fr:
    th0=f['pelvis']['trunk_pitch_deg']; target=f['com'][0]
    for sched,flex in (('arms_along_trunk',None),('arms_hanging',0.0),('arms_forward_ramp',90.0*f['pelvis_drop_mm']/D),('arms_forward_full',90.0)):
        g=lambda th: com_x(f,th,flex)[0]-target
        try: th=brentq(g,-30,80)
        except ValueError: th=float('nan')
        _,sh,hand=com_x(f,th,flex) if th==th else (0,np.zeros(3),np.zeros(3))
        rows.append(dict(t=f['t'],direction=f['direction'],hold_until=f.get('hold_until'),drop_mm=f['pelvis_drop_mm'],schedule=sched,shoulder_flexion_deg=flex if flex is not None else 'along_trunk',arm_world_angle_deg=(flex if flex is not None else -th),shoulder_flexion_rel_trunk_deg=((flex + th) if flex is not None else 0.0),trunk_pitch_deg=th,trunk_pitch_legs_deg=th0,
                         shoulder=sh.tolist(),hand=hand.tolist()))
def last(s): return max([r for r in rows if r['schedule']==s],key=lambda r:r['drop_mm'])
summ={s:dict(bottom_trunk_pitch_deg=last(s)['trunk_pitch_deg'],legs_solve_trunk_deg=last(s)['trunk_pitch_legs_deg'],shoulder_bottom=last(s)['shoulder'],hand_bottom=last(s)['hand']) for s in ('arms_hanging','arms_forward_ramp','arms_forward_full')}
check=max(abs(r['trunk_pitch_deg']-r['trunk_pitch_legs_deg']) for r in rows if r['schedule']=='arms_along_trunk')
out=dict(revision=3,shoulder_offset_mm=SH_DX*1000,equiv_lean_deg=float(LEAN),changes_r2=['all 337 r4 rows per schedule incl. ascent (QA MVP-06)'],source='results/'+FR_IN,masses=M,lengths=dict(shoulder_above_hip_m=SH_LEN,arm_com_from_shoulder_m=ARM_COM,arm_length_m=ARM_LEN,head_trunk_com_m=X_HT),
         arms_hanging_reproduces_leg_solve_deg=check,summary=summ,rows=rows)
json.dump(out,open(os.path.join(ROOT,'results',os.environ.get('OUT','trunk_arms_r4.json')),'w'),indent=1)
print('arms along trunk vs leg solve max diff %.2e deg'%check); print('rows per schedule',len([r for r in rows if r['schedule']=='arms_forward_ramp']))
for s,v in summ.items(): print(s,'bottom trunk %.1f deg (leg solve %.1f)'%(v['bottom_trunk_pitch_deg'],v['legs_solve_trunk_deg']),'shoulder',np.round(v['shoulder_bottom'],3),'hand',np.round(v['hand_bottom'],3))
mid=[r for r in rows if r['schedule']=='arms_forward_ramp' and r['direction']=='descent']; i=len(mid)//2; print('ramp mid: t %.2f drop %.0f flex %.0f trunk %.1f (legs %.1f)'%(mid[i]['t'],mid[i]['drop_mm'],mid[i]['shoulder_flexion_deg'],mid[i]['trunk_pitch_deg'],mid[i]['trunk_pitch_legs_deg']))
