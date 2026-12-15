"""Bounded-memory iterator for the growing collection of estimated vocal/backing pairs."""
import argparse
import csv
from pathlib import Path
import random
import numpy as np

RATE=44100


def excerpts(folder,seed=3101,seconds=5):
    """Snapshot the accepted ledger once per epoch, then stream one track at a time."""
    if not isinstance(seconds,int) or not 1<=seconds<=60:
        raise ValueError('Expected an integer duration of 1–60 seconds')
    with (folder/'training.csv').open(encoding='utf-8-sig',newline='') as f:
        tracks=list(csv.DictReader(f))
    rng=random.Random(seed)
    rng.shuffle(tracks)
    seen=set()
    for row in tracks:
        if row['status']!='accepted' or row['audio_hash'] in seen:
            continue
        path=folder/(row['sha1']+'.npz')
        with np.load(path,allow_pickle=False) as d:
            v,a=d['voice'],d['backing']
        if v.shape!=a.shape or v.shape!=(60*RATE,2):
            raise ValueError(path)
        seen.add(row['audio_hash'])
        n=seconds*RATE
        starts=list(range(0,len(v)-n+1,n))
        rng.shuffle(starts)
        for i in starts:
            voice=v[i:i+n].astype('f')
            backing=a[i:i+n].astype('f')
            if not np.isfinite(voice).all() or not np.isfinite(backing).all():
                raise ValueError(path)
            # Retain instrumental passages as negative examples for leakage.
            if max(voice.std(),backing.std())>.001:
                yield row,i//RATE,voice,backing


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    args=p.parse_args()
    ids=set()
    count=0
    for r,offset,v,a in excerpts(args.folder):
        count+=1
        ids.add(r['sha1'])
    print(len(ids),'unique pairs,',count,'five-second excerpts')
