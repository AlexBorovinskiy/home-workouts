import gzip, hashlib, json, sys, zlib
from pathlib import Path
def audit(raw):
    data=gzip.decompress(raw)
    obj=json.loads(data[data.index(b'{'):data.rindex(b'}')+1])
    ids=[m['id'] for m in obj['meshes']]
    return dict(sha256=hashlib.sha256(data).hexdigest(), crc32=zlib.crc32(data), bytes=len(data), meshes=len(ids), unique=len(set(ids)), patellae=[i for i in ids if 'patell' in i.lower()], frames=len(obj['frames']), source=obj['sourceCommit'])
if __name__=='__main__':
    raw=Path(sys.argv[1]).read_bytes()
    print(json.dumps(audit(raw),indent=2))
    bad=bytearray(raw); bad[-8]^=1
    try: audit(bad)
    except gzip.BadGzipFile: print('CRC negative control rejected')
    else: raise SystemExit('CRC negative control FAILED')
