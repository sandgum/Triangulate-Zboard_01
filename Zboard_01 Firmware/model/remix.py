"""Cross-artist stress examples drawn solely from the accepted training pairs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import numpy as np
from scipy.signal import resample_poly
import train
from milestone_data import sample
from prune_rejected import rows


def remix(job):
    lib,track,singer,index=job
    rng=np.random.default_rng(9102+index)
    def part(record,stem):
        with np.load(lib/(record['sha1']+'.npz')) as d:
            x=d[stem].reshape(12,5*44100,2)
        power=(x[:,::64].astype('f')**2).mean(axis=(1,2))
        return x[rng.choice(power.argsort()[-5:])].astype('f')
    a=part(track,'backing')
    v=part(singer,'voice')
    # Match the loudness distribution of quiet singers through vocal-forward pop.
    v*=10**(rng.uniform(-10,1)/20)*a.std()/(v.std()+1e-5)
    if index%5==0:
        v*=0
    # Random stereo field for the backing including near-centred synths.
    mid=a.mean(1,keepdims=True)
    a=mid+(a-mid)*rng.uniform(.35,1.6)
    vm=v.mean(1,keepdims=True)
    v=vm+(v-vm)*rng.uniform(.15,1.05)
    x=a+v
    rate=44100 if index%2 else 48000
    def fft(y):
        return train.spec(resample_poly(y,rate,44100) if rate!=44100 else y)
    m,s=fft(x.mean(1)),fft((x[:,0]-x[:,1])*.5)
    voice=fft(v.mean(1))
    pv=train.group_power(voice)
    pa=train.group_power(m-voice)
    w=(pv+pa)**.38
    w/=w.mean()+1e-6
    target=pv/(pv+pa+1e-8)
    f=train.features(train.group_power(m),train.group_power(s),rate)
    frames=np.concatenate([f,target[...,None],w[...,None]],axis=-1).astype('f2')
    return sample(frames,rng,4096),frames


if __name__=='__main__':
    lib,out=map(Path,sys.argv[1:])
    train.set_resolution(2)
    songs=rows(out/'accepted.csv')
    rng=np.random.default_rng(271)
    rng.shuffle(songs)
    jobs=[(lib,r,songs[i-1],i) for i,r in enumerate(songs)]
    offsets=[0]
    with ThreadPoolExecutor(max_workers=3) as pool,(out/'remix.tmp').open('wb') as f,(out/'cross.f16').open('wb') as g:
        for start in range(0,len(jobs),30):
            for b,seq in pool.map(remix,jobs[start:start+30]):
                assert np.isfinite(b).all()
                b.tofile(f)
                seq.tofile(g)
                offsets.append(offsets[-1]+len(seq))
            if start%150==0:
                print('Remixes',len(offsets)-1,flush=True)
    np.save(out/'cross.npy',offsets)
    (out/'remix.tmp').replace(out/'remix.f16')
    print('Remixes complete',len(songs))
