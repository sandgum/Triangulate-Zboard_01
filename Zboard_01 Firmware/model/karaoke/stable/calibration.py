"""Freeze both students on new passages of the 1,394 training tracks."""
import csv
from cache import *
library=Path(sys.argv[1])
songs=list(csv.DictReader((library/'automation/final/accepted.csv').read_text(encoding='utf-8-sig').splitlines()))
assert len(songs)==1394
def prepare(item):
    i,row=item
    path=Path('stable')/('train%04d.npz'%i)
    if path.exists():return
    rng=np.random.default_rng(int(row['sha1'][-8:],16)+118)
    with np.load(library/(row['sha1']+'.npz')) as f:
        v,a=f['voice'],f['backing']
    starts=rng.integers(0,len(v)-80*1024,3 if i%4 else 1)
    t=max(starts,key=lambda t:np.mean(v[t:t+81920:16].astype('f')**2))
    v,a=[np.ascontiguousarray(x[t:t+81920].astype('f')) for x in (v,a)]
    x=v+a
    scale=30000/max(1e-5,np.max(abs(x)))
    src=np.ascontiguousarray(np.rint(x*scale),dtype='i2')
    masks=np.empty((81,3,1024),'f')
    assert fn(src.ctypes.data,masks.ctypes.data,len(x),44100)==81
    assert np.isfinite(masks).all()
    tmp=path.with_suffix('.temp')
    with tmp.open('wb') as f:np.savez(f,masks=masks.astype('f2'),v=v.astype('f2'),a=a.astype('f2'))
    tmp.replace(path)
if __name__=='__main__':
    # Hash order lets a partial cache provide a reproducible mix of genres.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i,_ in enumerate(pool.map(prepare,enumerate(sorted(songs,key=lambda r:r['sha1'])))):
            if i%100==0:print(i,flush=True)
    print('Done',flush=True)
