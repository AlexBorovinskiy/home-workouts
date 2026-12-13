"""Build synthetic test paths on immutable c06 right-side transforms."""
import csv
import json
import subprocess
from pathlib import Path
import numpy as np

BASE = '9936071bef94ae6cfff5a3120ed484ea755d8079'
SOURCE = '30e58d4082af49b1647e159bde86184be10ba068'
ROOT = 'experiments/ankle-recalibration/results/'
BONES = 'tibia fibula talus calcaneus forefoot femur patella'.split()
PATHS = {
    'gastroc_med': ['gm','join','heel'],
    'gastroc_lat': ['gl','join','heel'],
    'soleus': ['sol','join','heel'],
    'tibialis_ant': ['ta','front','foot1'],
    'tibialis_post': ['tp','back','foot2'],
}
# Unitless test grid around first knee, deliberately not anatomical landmarks.
GRID = {
    'gm': ('femur', -2, 1, -1), 'gl': ('femur', -2, 1, 1),
    'sol': ('fibula', -2,-4,1), 'join': ('tibia',-3,-14,0),
    'heel': ('calcaneus',-4,-19,0), 'ta': ('tibia',1,-3,1),
    'front': ('tibia',1,-16,1), 'foot1': ('forefoot',3,-19,-1),
    'tp': ('tibia',-1,-5,-1), 'back': ('tibia',-3,-17,-1),
    'foot2': ('forefoot',2,-19,-2)
}


def git(*args):
    return subprocess.check_output(['git', *args])


def save(name, data):
    Path(name+'.json').write_text(json.dumps(data, indent=2, allow_nan=False)+'\n')


def inputs():
    files = {}
    def read(commit, path):
        ref = commit+':'+path
        files[ref] = git('rev-parse', ref).decode().strip()
        return json.loads(git('show', ref))
    base = read(BASE,'knee-fix-c06/manifest.json')
    assert base['trajectoryCommit'] == SOURCE
    data = read(SOURCE, ROOT+'squat_frames_tripod_sup.json')
    assert list(files.values())[-1] == '32fddda70e3eb37564056fca8379eb5fd3e0b125'
    boundary = read(SOURCE, ROOT+'boundary_poses_tripod_sup.json')
    frames = data['frames']
    assert len(frames) == base['frameCount'] == 309
    assert np.all(np.diff([f['t'] for f in frames]) > 0)
    assert abs(max(f['pelvis_drop_mm'] for f in frames)-base['holdDepth']) < 1e-6
    matrices = {b: np.array([f['bones_right'][b] for f in frames]).reshape(-1,4,4).transpose(0,2,1) for b in BONES}
    for m in matrices.values():
        np.testing.assert_allclose(m[:,3], np.tile([0,0,0,1],(309,1)))
        r = m[:,:3,:3]
        assert np.max(abs(r.transpose(0,2,1)@r-np.eye(3))) < 1e-6
        assert np.min(np.linalg.det(r)) > .999999
    save('manifest', dict(inputs=files, mesh_references_only=boundary['meshes'],
                          frame=data['schema']['frame'], matrices=data['schema']['matrices'],
                          audits_at=SOURCE,
                          READY_MODELS_AUDIT='836c51b788e244d8da1fa65f4ff75cab5ec4dc06',
                          ANATOMICAL_REFERENCE_AUDIT='cfd8540443bd5a1d05891a23a2520189c991d04f'))
    return frames, matrices, data['floor']['y_m']


def fixture(knee, floor, matrices):
    step = (knee[1]-floor)/20
    points = {}
    for key,(body,*offset) in GRID.items():
        target = knee+step*np.array(offset)
        local = np.linalg.solve(matrices[body][0], np.r_[target,1])
        points[key] = dict(body=body, xyz=local[:3].tolist(), grid=offset)
    return dict(status='SYNTHETIC ONLY', side='R', units='m', frame='data_sym local',
                source='build.py GRID + manifest.json frame 0', license='project fixture, no external geometry',
                registration='inverse first transform of knee + grid * step_m', step_m=step,
                uncertainty='anatomical error unknown', points=points,
                achilles=dict(path=['join','heel'], members=list(PATHS)[:3]),
                muscles={name:dict(path=path, donor_registration=None, wrap=None, Fmax=None,
                                   optimal_fiber_length=None, tendon_slack_length=None,
                                   pennation=None, activation_dynamics=None,
                                   fiber_length=None, tendon_length=None) for name,path in PATHS.items()})


def evaluate(reg, matrices):
    points = {k:(matrices[p['body']] @ np.r_[p['xyz'],1])[:,:3] for k,p in reg['points'].items()}
    lengths = {}
    for name, unit in reg['muscles'].items():
        xyz = np.stack([points[k] for k in unit['path']],axis=1)
        lengths[name] = np.linalg.norm(np.diff(xyz,axis=1),axis=2).sum(axis=1)
    return points, lengths


def sweep(matrices, moving):
    # Remove world motion. Freeze complementary chain relative to tibia.
    inv = np.linalg.inv(matrices['tibia'])
    return {b: inv@m if b in moving else np.broadcast_to(inv[0]@m[0], m.shape)
            for b,m in matrices.items()}


def main():
    frames, matrices, floor = inputs()
    knee = np.array(frames[0]['knee_centre_right'])
    reg = fixture(knee, floor, matrices)
    save('registry.synthetic', reg)
    runs = {'c06': matrices, 'knee': sweep(matrices, {'femur','patella'}),
            'ankle_complex': sweep(matrices, {'talus','calcaneus','forefoot'})}
    report = {}
    with open('synthetic.csv','w',newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['fixture','run','frame','source_s','source_knee_deg','source_TC_deg',
                         *PATHS, *['delta_'+k for k in PATHS]])
        for label, transforms in runs.items():
            points, lengths = evaluate(reg, transforms)
            values = np.stack(list(lengths.values()),axis=1)
            assert np.isfinite(values).all() and values.min()>0
            np.testing.assert_allclose(values[0],values[-1],atol=1e-10,rtol=0)
            for key, xyz in points.items():
                p = reg['points'][key]
                m = transforms[p['body']]
                recovered = np.einsum('nji,nj->ni',m[:,:3,:3],xyz-m[:,:3,3])
                assert np.max(abs(recovered-p['xyz'])) < 1e-7
                assert np.max(abs(xyz[0]-xyz[-1])) < 1e-8
            ranges = np.ptp(values,axis=0)
            if label=='knee':
                assert ranges[:2].min()>1e-5 and ranges[2:].max()<1e-10
            if label=='ankle_complex':
                assert ranges.min()>1e-5
            report[label] = dict(samples=len(frames), range_m=dict(zip(PATHS,ranges.tolist())),
                max_step_m=dict(zip(PATHS,np.max(abs(np.diff(values,axis=0)),axis=0).tolist())),
                max_point_step_m=max(float(np.linalg.norm(np.diff(x,axis=0),axis=1).max()) for x in points.values()))
            for i,f in enumerate(frames):
                writer.writerow(['synthetic',label,i,f['t'],f['joints']['knee_flex_deg'],
                                 f['joints']['talocrural_clinical_deg'],*values[i],*(values[i]-values[0])])
            if label=='c06':
                payload = dict(t=[f['t'] for f in frames], reg=reg,
                    points={k:v.round(8).tolist() for k,v in points.items()}, L=values.tolist())
                html = Path('viewer.in').read_text().replace('__DATA__',json.dumps(payload,separators=(',',':')))
                Path('index.html').write_text(html)
    save('synthetic-results',report)


if __name__=='__main__':
    main()
