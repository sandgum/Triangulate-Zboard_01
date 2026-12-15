"""Cache bounded samples of the actual 2,048-point lookahead model inputs."""
from pathlib import Path
import shutil
import sys
import re
import numpy as np
import train
from adapt import additional
from windowed import COLS,CONFIG
from prune_rejected import rows

TAPS=np.array([d for k in CONFIG['attack'] for d in (-k,k)])
RESERVE=45*1024**3


def sample(x,rng,n):
    # Each clip is isolated, so no temporal taps cross a track boundary.
    m=int(TAPS.max())
    t=rng.integers(m,len(x)-m,n)
    f=rng.integers(0,384,n)
    z=x[t,f]
    taps=x[(t[:,None]+TAPS)[:,:,None],f[:,None,None],COLS].reshape(n,32)
    return np.concatenate((z[:,:32],taps,z[:,32:],(f>=160)[:,None]),axis=1).astype('f2')


def materialize(folder,manifest,include_base=True):
    train.set_resolution(2)
    cache=folder/'automation'/'features'
    cache.mkdir(exist_ok=True,parents=True)
    work=folder.parent
    if include_base and not (cache/'base.f16').exists():
        rng=np.random.default_rng(train.SEED)
        offsets=np.load(work/'2048/full.npy')
        data=np.memmap(work/'2048/full.f16',mode='r',dtype='f2').reshape(-1,384,34)
        if offsets[-1]!=len(data):
            raise ValueError('Unexpected base cache length')
        tmp=cache/'base.tmp'
        with tmp.open('wb') as f:
            for a,b in zip(offsets,offsets[1:]):
                sample(data[a:b],rng,6144).tofile(f)
            for clip in additional(work/'more',Path(__file__).with_name('training-songs.csv'),1):
                sample(clip,rng,6144).tofile(f)
        tmp.replace(cache/'base.f16')
        print('Base examples ready',flush=True)
    records=rows(manifest)
    done=0
    for row in records:
        key=row['sha1']
        if row['status']!='accepted' or not re.fullmatch('[a-f0-9]{40}',key):
            raise ValueError('Only the accepted ledger is eligible')
        path=cache/(key+'.f16')
        if path.exists():
            continue
        if shutil.disk_usage(folder).free<RESERVE+2**27:
            raise RuntimeError('Insufficient space for feature cache')
        seed=int(key[:8],16)
        rng=np.random.default_rng(seed)
        features=[sample(x,rng,2048) for x in additional(folder,None,1,records=[row],seed=seed)]
        if not features:
            raise ValueError('Missing training pair or empty recording '+key)
        packed=np.concatenate(features)
        if not np.isfinite(packed).all():
            raise ValueError('Nonfinite training features '+key)
        tmp=path.with_suffix('.tmp')
        packed.tofile(tmp)
        tmp.replace(path)
        done+=1
        if done%25==0:
            print('Prepared',done,'new tracks',flush=True)
    print('Cache ready for',len(records),'songs',flush=True)


if __name__=='__main__':
    materialize(Path(sys.argv[1]),Path(sys.argv[2]))
