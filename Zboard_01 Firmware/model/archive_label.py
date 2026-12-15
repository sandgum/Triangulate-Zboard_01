"""Follow the verified music queue and build training-only HTDemucs pairs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import time
import numpy as np
from scipy.signal import resample_poly
from archive_fetch import FIELDS, RESERVE, read_csv, save_csv
from isolated_audio import read_verified
from teacher import load_teacher
from track_timeout import DeadlineWorker

RATE=44100
STATS=['status','seconds','active_seconds','voice_ratio','audio_hash']


def label(folder,row,predict,seen):
    x,fs=read_verified(folder,row)
    if fs!=RATE:
        x=resample_poly(x,RATE,fs,axis=0)
    if x.shape[1]==1:
        x=np.repeat(x,2,axis=1)
    if len(x)!=60*RATE or not np.isfinite(x).all() or x.std()<.001:
        return dict(status='silent')
    digest=hashlib.sha256(np.ascontiguousarray(x)).hexdigest()
    if digest in seen:
        return dict(status='duplicate',audio_hash=digest)
    v=predict(x)['vocals']
    a=x-v
    if not np.isfinite(v).all() or np.abs(v).max()>10:
        return dict(status='invalid')
    def energy(y):
        return np.sqrt(np.mean(y.reshape(60,-1)**2,axis=1))
    level=energy(x)
    active=(level>.006)&(energy(v)>.14*level)&(energy(a)>.16*level)
    ratio=float(v.std()/x.std())
    keep=active.sum()>=10 and ratio>=.1 and a.std()/x.std()>=.15
    if keep:
        tmp=folder/(row['sha1']+'.tmp')
        with tmp.open('wb') as f:
            np.savez(f,voice=v.astype('f2'),backing=a.astype('f2'))
        tmp.replace(tmp.with_suffix('.npz'))
    seen.add(digest)
    return dict(status='accepted' if keep else 'weak',seconds=60,active_seconds=int(active.sum()),
                voice_ratio=round(ratio,4),audio_hash=digest)


def screening_worker(root,folder):
    predict=load_teacher(root)
    seen={r['audio_hash'] for r in read_csv(folder/'screening.csv') if r.get('audio_hash')}
    return lambda r: label(folder,r,predict,seen)


def main(root,folder,wait):
    worker=DeadlineWorker(screening_worker,root,folder)
    try:
        screen(folder,wait,worker)
    finally:
        worker.close()


def screen(folder,wait,worker):
    dest=folder/'screening.csv'
    records=read_csv(dest) if dest.exists() else []
    known={r['sha1'] for r in records}
    save_csv(dest,FIELDS+STATS,records)
    save_csv(folder/'training.csv',FIELDS+STATS,[r for r in records if r['status']=='accepted'])
    worker.start()
    deadline=time.monotonic()+wait
    while True:
        if (folder/'STOP').exists() or shutil.disk_usage(folder).free<RESERVE+2**27:
            break
        queue=folder/'verified.csv'
        pending=[r for r in read_csv(queue) if r['sha1'] not in known] if queue.exists() else []
        if not pending:
            if time.monotonic()>=deadline or (folder/'fetch.done').exists():
                break
            time.sleep(8)
            continue
        for r in pending:
            if (folder/'STOP').exists() or shutil.disk_usage(folder).free<RESERVE+2**27:
                return
            try:
                stats=worker.call(r,60)
            except TimeoutError:
                print('Skipped screening timeout',r['identifier'],flush=True)
                stats=dict(status='timeout')
            except (ValueError,RuntimeError,OSError) as e:
                print('Error',r['identifier'],repr(e),flush=True)
                stats=dict(status='error')
            records.append(dict(r,**stats))
            known.add(r['sha1'])
            save_csv(dest,FIELDS+STATS,records)
            accepted=[x for x in records if x['status']=='accepted']
            save_csv(folder/'training.csv',FIELDS+STATS,accepted)
            status=dict(screened=len(records),accepted=len(accepted),
                        minutes=len(accepted),groups=dict(Counter(x['group'] for x in accepted)),
                        artists=len(set(x['artist'] for x in accepted)))
            (folder/'progress.json').write_text(json.dumps(status,indent=2))
            if len(records)%10==0 or r is pending[-1]:
                print(status,flush=True)
    print('Screening finished',len(records),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('folder',type=Path)
    ap.add_argument('--wait',type=int,default=0,help='seconds to follow the downloader')
    a=ap.parse_args()
    main(a.root,a.folder,a.wait)
