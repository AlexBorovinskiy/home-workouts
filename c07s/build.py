"""B-s3 candidate. Reuse the c07 ZIP shell, original c05 registrations and c07 pose_change."""
from pathlib import Path
import hashlib, json, sys, zipfile, subprocess
import numpy as np
import importlib.util
spec=importlib.util.spec_from_file_location("baseline",Path(__file__).resolve().parents[1]/"c07/build.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

PIN="37f43f8822f8504c379a03f24c4a7acb0d34f2b9"
PARENT="30aaeb8ba7ce7d840b0dad693869e99fc9aeda10"
BLOBS=dict(squat_frames="af2ecb306e64e439389fb40684bd9c12d6551e62",
           trunk_arms="d5c28d59b0721ae26d10e26864ff89c01281a6d7",
           lumbopelvic="927a26701a0df3745af8883f4e6c0c3f0e82038f")
LEVELS=['L5-S1','L4-L5','L3-L4','L2-L3','L1-L2']
def source(name):
    raw=base.blob(PIN,base.PREFIX+name+'_glideBs3.json')
    assert hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()==BLOBS[name]
    return json.loads(raw)

def chain(lp,geometry):
    start=np.r_[lp['S1'],0.]
    theta=np.arctan2(*geometry['lumbar_dir0'])+np.radians(lp['pelvis_pitch_deg'])
    links=[]
    for key in LEVELS:
        theta+=np.radians(lp['lumbar_levels_deg'][key])
        end=start+geometry['lumbar_len_m']/5*np.array([np.sin(theta),np.cos(theta),0])
        links.append((start,end,np.degrees(theta)))
        start=end
    assert np.linalg.norm(start[:2]-lp['L1'])<1e-12
    return links

def payload(z):
    b=z.read('replay-data.js')
    return json.loads(b[b.index(b'{'):b.rindex(b'}')+1])

def build(output):
    import io
    legs=source('squat_frames')
    arms=[r for r in source('trunk_arms')['rows'] if r['schedule']=='arms_forward_ramp']
    lpdata=source('lumbopelvic')
    lumbar=lpdata['rows']['candidate']
    geom=lpdata['params']['geometry']
    archive=zipfile.ZipFile(io.BytesIO(base.blob(base.BASE,'frontal-chain-c05/squat-r5-frontal-c05.zip')))
    data=payload(archive)
    # Register once in the same c05 standing coordinates as the c07 pipeline.
    ref=base.source('lumbopelvic_r5')['rows']['control_95_5'][0]
    links0=chain(ref,geom)
    hip0=base.midhip(base.source('squat_frames_v5d_r5')['frames'][0])
    old=np.array(data['frames'][0]['matrices']).reshape(-1,4,4).transpose(0,2,1)
    assert len(arms)==len(lumbar)==len(legs['frames'])==481
    assert legs['floor']['y_m']==-0.9638010885490839
    frames=[]
    for row,arm,lp in zip(legs['frames'],arms,lumbar,strict=True):
        t=row['t']
        assert t==arm['t']==lp['t'] and (not frames or frames[-1]['t']<t)
        assert row['pelvis_drop_mm']==lp['drop_mm']==arm['drop_mm']
        assert row.get('hold_until')==lp.get('hold_until')==arm.get('hold_until')
        links=chain(lp,geom)
        angle=arm['shoulder_flexion_deg']
        theta=np.radians(angle)
        assert np.linalg.norm(np.array(lp['shoulder'])+.62*np.array([np.sin(theta),-np.cos(theta)])-lp['hand'])<1e-8
        matrices=[]
        for i,m in enumerate(data['meshes']):
            if i<42:
                bones=row['bones_left' if m['mirrorZ'] else 'bones_right']
                matrices.append(bones.get(m['geometry'],bones['forefoot']))
                continue
            body=json.loads(m['id'])[2]
            if m['group'] in ('arm','hand'):
                args=np.r_[ref['shoulder'],0.],np.r_[lp['shoulder'],0.],angle
            elif body.startswith('lumbar'):
                j=5-int(body[-1])
                args=links0[j][0],links[j][0],links0[j][2]-links[j][2]
            elif m['group']=='pelvis' or body=='sacrum':
                args=hip0,base.midhip(row),ref['pelvis_pitch_deg']-lp['pelvis_pitch_deg']
            else:
                args=np.r_[ref['L1'],0.],np.r_[lp['L1'],0.],ref['trunk_up_deg']-lp['trunk_up_deg']
            matrices.append(base.pose_change(old[i],*args).T.ravel().tolist())
        f=dict(t=t,phase=row['direction'],matrices=matrices,pelvisDropMm=lp['drop_mm'],kneeFlexDeg=row['joints']['knee_flex_deg'],patellaFlexDeg=row['joints']['patellar_flexion_deg'],trunkDeg=lp['trunk_up_deg'],lumbarFlexDeg=lp['lumbar_flex_deg'],pelvisPitchDeg=lp['pelvis_pitch_deg'])
        if row.get('hold_until'):f['holdUntil']=row['hold_until']
        frames.append(f)
    data.update(frames=frames,sourceCommit=PIN,floorY=legs['floor']['y_m'])
    report=dict(build='c07s diagnostic',source=PIN,blobs=BLOBS,parent=PARENT,base=base.BASE,registration=base.SOURCE,frames=len(frames),meshCount=len(old),floorY=data['floorY'],depthMm=max(x['pelvisDropMm'] for x in frames),arm='arms_forward_ramp',lumbar='candidate',hip='Known pre-rig overlap; cause unknown. No release acceptance.')
    with zipfile.ZipFile(output,'w') as z:
        for info in archive.infolist():
            b=archive.read(info)
            if info.filename=='replay-data.js': b=('window.CT_REPLAY = '+json.dumps(data,separators=(',',':'),allow_nan=False)+';\n').encode()
            if info.filename=='index.html': b=b.replace(b'v5d r5','c07s · B-s3 · 425.945 мм · diagnostic'.encode())
            if info.filename=='mvp-report.json': b=json.dumps(report,indent=2).encode()
            z.writestr(info,b)
    print(hashlib.sha256(Path(output).read_bytes()).hexdigest())
if __name__=='__main__':build(sys.argv[1])
