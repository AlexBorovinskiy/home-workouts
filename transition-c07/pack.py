import csv,sys
from pathlib import Path
from PIL import Image
Path('frames').mkdir(exist_ok=True)
for row in csv.DictReader(open('times.csv')):
    raw=sys.stdin.buffer.read(1080*624*3)
    im=Image.frombytes('RGB',(1080,624),raw).getchannel('R')
    im.save(row['png'],compress_level=6)
    assert Image.open(row['png']).tobytes()==raw[::3]
assert not sys.stdin.buffer.read(1)
