"""Reconstruct metadata from Git objects in memory. Never export positions."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE/'right.json'
REF = dict(pilot='e31083e80772824b1b467d9bb3700a5b60445518',
           trajectory='30e58d4082af49b1647e159bde86184be10ba068',
           atlas='89238d8e1c87b0c94fe23db3c7b277b44e0b4265',
           buffers='b1b581763ff0e81d5fd57ceab7972d336b751d5d',
           knee='cb860438a6498595b1bd66e86429b87ef08df60e',
           plantar='98ad7a6740a0426716cf8b7e65f95a59229377c3')
ROOT = 'experiments/ankle-recalibration/'
NEED = {
    'femur': ['medial/lateral epicondyles','medial/lateral posterior condyles'],
    'tibia': ['plateau','tuberosity','soleal line','medial malleolus'],
    'fibula': ['head','lateral malleolus'],
    'calcaneus': ['posterior tuberosity','sustentaculum'],
    'navicular': ['tuberosity'],
    'medial_cuneiform': ['plantar-medial surface'],
    'metatarsal_1': ['base'],
}
FOOT = {'navicular','medial_cuneiform','metatarsal_1'}


def read(key, path):
    return subprocess.check_output(['git','show',REF[key]+':'+path])


def sha(b):
    return hashlib.sha256(b).hexdigest()


def member(b, name):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        return z.read(name)


def mat(values):
    return np.array(values).reshape(4,4).T


def cm(m):
    assert np.isfinite(m).all()
    np.testing.assert_allclose(m[3],[0,0,0,1],atol=1e-10)
    np.testing.assert_allclose(m[:3,:3].T@m[:3,:3],np.eye(3),atol=1e-7)
    assert abs(np.linalg.det(m[:3,:3])-1)<1e-7
    return m.T.ravel().tolist()


def inventory():
    pilot=json.loads(read('pilot','muscle-01/manifest.json'))
    pin=read('trajectory',ROOT+'fetch-inputs.sh').decode()
    for key in ('atlas','buffers','knee','plantar'):
        assert REF[key] in pin
    frames=json.loads(read('trajectory',ROOT+'results/squat_frames_tripod_sup.json'))
    assert len(frames['frames'])==309 and frames['frames'][0]['t']==0
    boundary=json.loads(read('trajectory',ROOT+'results/boundary_poses_tripod_sup.json'))
    assert boundary['meshes']==pilot['mesh_references_only']
    atlas=read('atlas','ct-ankle-atlas.zip')
    plantar=read('plantar','plantar-regions.json')
    assert sha(atlas) in pin and sha(plantar) in pin
    html=member(atlas,'ct-ankle-atlas.html').decode()
    meshes=json.loads(html.split('id="atlas-data">')[1].split('</script>')[0])['sides']['r']['meshes']
    knee=json.loads(member(read('knee','ct-knee.zip'),'ct-knee.json'))['sides']['r']['meshes']
    foot=json.loads(read('buffers','manifest.json'))
    world=json.loads(read('buffers','manifest-world.json'))
    assert foot['license']==world['license']=='CC BY 4.0'
    assert 'Creative Commons Attribution 4.0' in read('atlas','CT-SOURCE.txt').decode()
    foot=foot['sides']['r']
    fit=foot['fit']['CALCANEUS']
    G=np.array(world['donorToReference'])
    C=np.eye(4)
    C[:3,:3],C[:3,3]=fit['R'],fit['t']
    support=json.loads(plantar)
    dw=support['registration']['donorToReferenceM']
    check=mat(dw['axes'])
    check[:3,3]=dw['commonTranslationM']
    np.testing.assert_allclose(check,G,atol=1e-12)
    source={v['file']:v for v in support['registration']['bones']}
    fem=world['files']['FEMUR_RIGHT.STL']
    assert fem['rigLocalSha256Expected']==knee['femur']['positionsSha256']
    assert fem['rigLocalSha256Computed']!=fem['rigLocalSha256Expected']
    bodies={}
    bones={}
    for name,required in NEED.items():
        body='forefoot' if name in FOOT else name
        m=mat(frames['frames'][0]['bones_right'][body])
        bodies[body]=dict(localToStanding=cm(m),standingToLocal=cm(np.linalg.inv(m)))
        file=name.upper()+'_RIGHT.stl'
        if name=='femur' or name in FOOT:
            meta=fem if name=='femur' else foot['files'][name.upper()]
            path=meta['file']
            b=read('buffers',path)
            xyz=np.load(io.BytesIO(b),allow_pickle=False)
            assert len(xyz)==meta['vertices']
            if name in FOOT:
                assert sha(xyz.tobytes())==meta['positionsSha256']
            else:
                assert file==Path(fem['path']).name
            origin='buffers:'+path
            local='data/vhm/'+path if name=='femur' else 'data_sym/foot/'+path
        else:
            mesh=next(v for v in meshes if v['id']==file)
            raw=base64.b64decode(mesh['positionsF32LE'])
            assert sha(raw)==mesh['positionsSha256']
            xyz=np.frombuffer(raw,'<f4').reshape(-1,3)
            buf=io.BytesIO()
            np.save(buf,xyz)
            b=buf.getvalue()
            assert sha(b)==boundary['meshes'][name]['sha256']
            local=boundary['meshes'][name]['path']
            origin='atlas:ct-ankle-atlas.zip/ct-ankle-atlas.html#atlas-data/sides/r/meshes/'+file
        assert xyz.dtype==np.dtype('<f4') and xyz.shape[1:]==(3,) and np.isfinite(xyz).all()
        if name!='femur':
            assert len(xyz)==3*source[file]['triangles']
        if name in ('tibia','fibula'):
            assert sha(xyz.tobytes())==knee[name]['positionsSha256']
            ref=np.linalg.inv(mat(knee[name]['restToWorld']))
            method='inverse knee restToWorld, identical positions hash'
        elif name=='femur':
            ref=np.eye(4)
            method='VHM reference world buffer, not isolated knee local'
        else:
            ref=C@np.linalg.inv(G)
            method='calcaneus ordered vertex fit via donor, approximate'
        bones[name]=dict(mesh=file,side='R',body=body,rigBody=knee[name]['body'] if name=='femur' else source[file]['body'],
                         rigidProxy=name in FOOT,source=origin,local=local,vertices=len(xyz),
                         reportedStlSha256=(meta['stlSha256'] if name=='femur' or name in FOOT else None),
                         npySha256=sha(b),positionsF32LESha256=sha(xyz.tobytes()),
                         referenceToLocal=cm(ref),method=method,required=required,
                         landmarkIds=None,patchIds=None,localPointsM=None,correspondence=None,
                         fitRmsMm=None,heldOutMm=None,uncertaintyMm=None,reason='no reviewed homologous region set')
    cond=json.loads(read('trajectory',ROOT+'results/knee_axis_check.json'))['condyles']
    patches=[x['id'] for x in support['regions'] if x['id'] in ('r-heel','r-mt1')]
    assert sorted(patches)==['r-heel','r-mt1']
    return dict(contract='issue 3 #7678450841',refs=REF,credit='BoneHub Visible Human Male CC BY 4.0',
                units='m',frame=frames['schema']['frame'],layout='column-major 4x4, column vectors',
                reference='rig donor zero',standing='trajectory frame 0',donorMetresToReference=cm(G),
                bodies=bodies,bones=bones,
                calcaneusInSampleMm=dict(rms=fit['rmsResidualMm'],maximum=fit['maxResidualMm']),
                isolatedFemurLocalMismatch={k:v for k,v in fem.items() if k.startswith('rigLocal')},
                diagnosticsOnly=dict(plantarSupportIds=patches,
                    condyleSphereTrainingRmsMm={k:v['rms_mm'] for k,v in cond.items()}))


def validate(stored,result):
    for group in ('bones','bodies'):
        for name,item in result[group].items():
            for key,value in item.items():
                if key in ('referenceToLocal','localToStanding','standingToLocal'):
                    np.testing.assert_allclose(stored[group][name][key],value,atol=1e-12,rtol=0)
                    stored[group][name][key]=value
    assert stored==result


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    result=inventory()
    if sys.argv[1:]==['--write']:
        OUT.write_text(json.dumps(result,indent=2)+'\n')
    stored=json.loads(OUT.read_text())
    validate(stored,result)
    for field,bad in [('body','forefoot'),('positionsF32LESha256','0'*64),('referenceToLocal',[0]*16)]:
        altered=json.loads(OUT.read_text())
        altered['bones']['femur'][field]=bad
        try:
            validate(altered,result)
        except AssertionError:
            continue
        raise AssertionError('Accepted invalid '+field)
    print('Verified 7 right meshes, 5 bodies, 14 SHA-256 values and reference transforms. Rejected 3 mutations.')
