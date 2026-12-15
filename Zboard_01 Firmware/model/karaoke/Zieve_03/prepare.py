"""Cache features and synthesis statistics across all stored training songs."""
from signals import *
from concurrent.futures import ThreadPoolExecutor
@torch.inference_mode()
def run(root):
    torch.set_num_threads(2)
    net,process=backbone()
    pool=ledger(work,root)
    out=Path('cache');out.mkdir(exist_ok=True)
    start=time.monotonic()
    def get(v,a,rate,seed):
        # Sample two passages, one emphasising vocal activity, one unbiased.
        rng=np.random.default_rng(seed)
        n=448*1024
        options=rng.integers(len(a)-n,size=6)
        u=max(options[:5],key=lambda i:v[i:i+n:64].std())
        l=options[-1]
        if abs(l-u)<n:l=(u+len(a)//2)%(len(a)-n)
        # Keep full temporal context and exclude both edges of each passage.
        v,a=[np.concatenate([x[u:u+n],x[l:l+n]]) for x in (v,a)]
        _,_,zv,za=bench.prepare(net,v,a,rate,'cuda')
        mask=process(za+zv,rate)
        f,op=synthesis(za+zv,mask,rate)
        st=statistics(za,zv,mask,op)
        arr=torch.cat([f,st],-1)
        return torch.cat([arr[32:416],arr[480:864]]).reshape(-1,96,64,42)
    for start_id in range(0,len(pool),32):
        dest=out/('shard%04d.npy'%start_id)
        if dest.exists():continue
        arr=[]
        subset=pool[start_id:start_id+32]
        with ThreadPoolExecutor(3) as workers:
            for i,(v,a,r) in enumerate(workers.map(load_song,subset)):
                arr.append(get(v,a,r,i+start_id+315).half().cpu())
        z=torch.cat(arr).numpy()
        assert np.isfinite(z).all()
        tmp=dest.with_suffix('.temp')
        with tmp.open('wb') as file:np.save(file,z)
        os.replace(tmp,dest)
        print('songs',start_id+len(subset),'seconds',round(time.monotonic()-start,1),flush=True)
    (out/'complete.json').write_text(json.dumps(dict(songs=len(pool))))
if __name__=='__main__':run(Path(sys.argv[1]))
