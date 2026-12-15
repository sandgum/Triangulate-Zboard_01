"""Additional high-register training examples. No F9 or benchmark voices."""
from features import *
from scipy.signal import resample_poly
from concurrent.futures import ThreadPoolExecutor
def remix(item):
    i,entry=item
    p=entry[1]
    rng=np.random.default_rng(i+182839)
    v=np.load(old/'labels'/(p.stem+'.npy')).astype('f')
    a=mix(entry)-v
    # Pair with raised-pitch excerpts from unrelated studio stems.
    studio=np.load(old/'singers.npy',mmap_mode='r')
    vv=studio[rng.integers(len(studio),size=5)].astype('f').transpose(0,2,1).reshape(-1,2)
    vv=resample_poly(vv,100,int(rng.integers(119,159)),axis=0)
    if i%3!=0:vv=vv.mean(-1,keepdims=True)
    start=int(rng.integers(0,len(a)-len(vv)))
    aa=a[start:start+len(vv)]
    vv*=rng.uniform(.36,1.05)*aa.std()/max(vv.std(),1.e-5)
    if vv.shape[1]==1:vv=np.repeat(vv,2,axis=1)
    return vv,aa
@torch.inference_mode()
def run(root):
    net=wide();fn=legacy()
    pool=ledger(work,root);t=time.monotonic()
    for j in range(0,len(pool),120):
        out=Path(f'boost{j:04d}.npy')
        if out.exists():continue
        arr=[]
        with ThreadPoolExecutor(3) as workers:
            for v,a in workers.map(remix,enumerate(pool[j:j+120],j)):
                _,_,zv,za=bench.prepare(net,v,a,44100,'cuda')
                p=fn(za+zv,44100)
                mask=combined(net,za+zv,44100,p)
                z=torch.cat([feat(za,zv,p,mask,44100),target(za,zv,mask,44100)],-1)[24:-24]
                arr.append(z[:len(z)//96*96].reshape(-1,96,36,26).half().cpu())
        data=torch.cat(arr).numpy()
        assert np.isfinite(data).all()
        np.save(out,data)
        print(j,len(data),round(time.monotonic()-t,1),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]))
