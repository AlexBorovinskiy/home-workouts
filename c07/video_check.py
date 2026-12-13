"""Verify decoded content per camera and add this encode's digest to the manifest."""
import hashlib,json,subprocess,sys
from pathlib import Path
import numpy as np

movie,manifest=map(Path,sys.argv[1:])
metadata=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',movie]))['streams'][0]
assert metadata['r_frame_rate']=='20/1' and metadata['nb_frames']=='91'
raw=subprocess.check_output(['ffmpeg','-loglevel','error','-i',movie,'-vf','scale=952:308','-pix_fmt','gray','-f','rawvideo','-'])
frames=np.frombuffer(raw,np.uint8).reshape(91,308,4,238)[:,:280].astype(np.float32)
change=lambda a,b:abs(a-b).mean(axis=(0,2))
result=[]
for start,stop in [(0,40),(40,50),(50,90),(0,90)]:
    delta=change(frames[start],frames[stop])
    print(start,stop,delta)
    result.append(delta.tolist())
assert min(result[0]+result[2])>1 and max(result[1]+result[3])<1
data=json.loads(manifest.read_text())
data.update(movieSHA256=hashlib.sha256(movie.read_bytes()).hexdigest(),movieFrames=len(frames),
            meanAbsoluteLumaChange=dict(down=result[0],hold=result[1],up=result[2],returnPose=result[3]))
manifest.write_text(json.dumps(data,indent=2)+'\n')
