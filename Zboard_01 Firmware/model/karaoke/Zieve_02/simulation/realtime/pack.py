"""Run from the simulation directory. Input is the original Wide 2 W8 export."""
from pathlib import Path
import hashlib, json, sys
import numpy as np

base=Path(sys.argv[1])
original=(base/'w8.bin').read_bytes()
if hashlib.sha256(original).hexdigest()!='cbc9fda0cce2e45723115367b462157084c739dd14081891824d47ab7c855ee1':
    raise ValueError('Expected the Zieve_02 Wide 2 INT8 export matching offsets.h')
weights=bytearray(original)
widths={16,32,64,96}
end=0
for info in json.loads((base/'w8.json').read_text())['layers'].values():
    co,ci,t,k=info['shape']
    width=ci*k
    start,stop=info['weight'],info['scale']
    assert start==end and start%16==width%16==0 and info['bias']==stop+4*co
    end=info['bias']+4*co
    widths.add(width)
    src=np.frombuffer(weights,np.int8,stop-start,start).reshape(t,width,co)
    rows=src.transpose(0,2,1).copy()
    weights[start:stop]=rows.tobytes()
    assert rows.transpose(0,2,1).tobytes()==original[start:stop]
assert end==len(weights)
if hashlib.sha256(weights).hexdigest()!='612e8d9513dfbfe9cd1ae7d9323f69c84503523e2e0be09ef06f76b24d637549':
    raise ValueError('Unexpected layer layout for this kernel')
Path('main/w8v.bin').write_bytes(weights)

print(len(weights),sorted(widths))
