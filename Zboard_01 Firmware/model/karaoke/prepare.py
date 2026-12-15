"""Prepare uncompressed stereo vocal/accompaniment pairs from the frozen HTDemucs ledger."""
import numpy as np, csv, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from scipy.signal import resample_poly
lib,root,code,out=map(Path,sys.argv[1:])
songs=list(csv.DictReader((lib/'automation/final/accepted.csv').read_text(encoding='utf-8-sig').splitlines()))
assert len(songs)==1394
def extract(r):
    rng=np.random.default_rng(int(r['sha1'][:8],16))
    with np.load(lib/(r['sha1']+'.npz')) as d:
        x=np.concatenate([d['voice'],d['backing']],1)
    # Sample three nonoverlapping parts of the track, two biased to active singing.
    n=144*1024
    blocks=[]
    for j,chunk in enumerate(np.array_split(x,3)):
        a=int(rng.integers(0,2))
        length=n if not a else (n*147+159)//160
        starts=rng.integers(0,len(chunk)-length,4 if j<2 else 1)
        start=max(starts,key=lambda i:float(chunk[i:i+length:8,:2].astype('f').std()))
        b=chunk[start:start+length]
        if a: b=resample_poly(b.astype('f'),160,147,axis=0)[:n]
        blocks.append(b.T)
    return np.array(blocks,dtype='f2')
with (out/'train.f16').open('wb') as f, ThreadPoolExecutor(max_workers=4) as pool:
    for i,b in enumerate(pool.map(extract,songs)):
        b.tofile(f)
        if i%150==0:print(i,flush=True)
print('training cache ready',flush=True)
sys.path.insert(0,str(code))
from genres import clips
for i,(r,d,a,v) in enumerate(clips(code.parents[2]/'genre',root/'heldout',isolated=True)):
    np.savez(out/('stress%02d.npz'%i),voice=v,backing=a,genre=r['style'],name=r['title'])
print('stress cache ready',i+1)
