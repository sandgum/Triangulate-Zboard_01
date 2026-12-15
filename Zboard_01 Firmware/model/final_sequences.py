"""Prepare contiguous frames for the second-stage model, without using tests."""
from pathlib import Path
import sys
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from scipy.signal import resample_poly
from prune_rejected import rows
import train


def clip(item):
    folder,r=item
    rng=np.random.default_rng(int(r['sha1'][-8:],16))
    with np.load(folder/(r['sha1']+'.npz')) as d:
        start=int(rng.integers(0,55*44100))
        v,a=[d[k][start:start+5*44100].astype('f') for k in ('voice','backing')]
    rate=int(rng.choice([44100,48000]))
    def spec(y):
        return train.spec(resample_poly(y,rate,44100) if rate!=44100 else y)
    x=v+a
    mid=spec(x.mean(1))
    side=spec((x[:,0]-x[:,1])*.5)
    ref=spec(v.mean(1))
    pv=train.group_power(ref)
    pa=train.group_power(mid-ref)
    weight=(pv+pa)**.38
    weight/=weight.mean()+1e-6
    target=pv/(pv+pa+1e-8)
    f=train.features(train.group_power(mid),train.group_power(side),rate)
    return np.concatenate((f,target[...,None],weight[...,None]),axis=-1).astype('f2')


if __name__=='__main__':
    lib,out=map(Path,sys.argv[1:])
    train.set_resolution(2)
    items=rows(out/'accepted.csv')
    offsets=[0]
    with (out/'seq.f16').open('wb') as f, ThreadPoolExecutor(max_workers=3) as pool:
        for i in range(0,len(items),30):
            for block in pool.map(clip,[(lib,r) for r in items[i:i+30]]):
                block.tofile(f)
                offsets.append(offsets[-1]+len(block))
            if i%150==0:
                print(len(offsets)-1,len(items),flush=True)
    np.save(out/'seq.npy',offsets)
    print('Final frames',offsets[-1])
