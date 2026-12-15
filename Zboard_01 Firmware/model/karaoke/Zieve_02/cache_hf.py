"""Cache frozen Wide 2 features and teacher energy, using only local numeric arrays."""
from features import *
from concurrent.futures import ThreadPoolExecutor
from scipy.signal import resample_poly
def load_song(item):
    p=item[1]
    assert done(old/'labels',p)
    v=np.load(old/'labels'/(p.stem+'.npy')).astype('f')
    x=mix(item)
    rate=48000 if int(p.stem[:4],16)%4==0 else 44100
    if rate!=44100:
        v,x=[resample_poly(j,160,147,axis=0) for j in (v,x)]
    return v,x-v,rate
@torch.inference_mode()
def run(root):
    torch.set_num_threads(2)
    net=wide()
    fn=legacy()
    pool=ledger(work,root)
    out=here/'cache';out.mkdir(exist_ok=True)
    start=time.monotonic()
    real,bg=[np.load(old/(s+'.npy'),mmap_mode='r') for s in ('singers','backings')]
    def get(v,a,rate):
        _,_,zv,za=bench.prepare(net,v,a,rate,'cuda')
        prior=fn(za+zv,rate)
        mask=combined(net,za+zv,rate,prior)
        f=feat(za,zv,prior,mask,rate)
        y=target(za,zv,mask,rate)
        b=torch.cat([f,y],-1)[24:-24]
        count=len(b)//96
        return b[:count*96].reshape(-1,96,N,26)
    n=0
    for start_id in range(0,len(pool),24):
        dest=out/('shard%04d.npy'%start_id)
        if dest.exists():
            n+=len(np.load(dest,mmap_mode='r'));continue
        arr=[]
        subset=pool[start_id:start_id+24]
        with ThreadPoolExecutor(3) as workers:
            for i,(v,a,r) in enumerate(workers.map(load_song,subset)):
                arr.append(get(v,a,r).half().cpu())
                rng=np.random.default_rng(2094+i+start_id)
                # Reuse training-only isolated voices over a new backing,
                # including backing-only negatives to protect bright instruments.
                j=int(rng.integers(len(a)-144*H))
                aa=a[j:j+144*H] if i%3 else bg[rng.integers(len(bg))].T.astype('f')
                vv=real[rng.integers(len(real))].T.astype('f')
                vv*=0 if i%5==0 else rng.uniform(.4,1.2)*aa.std()/max(vv.std(),1.e-6)
                arr.append(get(vv,aa,r).half().cpu())
        z=torch.cat(arr).numpy()
        assert np.isfinite(z).all()
        tmp=dest.with_suffix('.temp')
        with tmp.open('wb') as file:np.save(file,z)
        os.replace(tmp,dest)
        n+=len(z)
        print('songs',start_id+len(subset),'blocks',n,'seconds',round(time.monotonic()-start,1),flush=True)
    (out/'complete.json').write_text(json.dumps(dict(songs=len(pool),blocks=n)))
if __name__=='__main__':run(Path(sys.argv[1]))
