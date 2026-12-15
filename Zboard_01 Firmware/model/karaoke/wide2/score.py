"""Residual energy and surviving vocal level, without post-hoc fitting of output gain."""
from pathlib import Path
import csv,sys,ctypes as ct
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
def cases(root):
    for f in sorted((root/'references').glob('mvsep_*.npz')):
        yield ('HTDemucs',f.stem,f,44100)
    for f in sorted(Path('.').glob('stress*.npz')):
        with np.load(f) as d:
            yield (str(d['genre']),str(d['name']),f,44100)
    for rate in (44100,48000):yield ('True stems','Under My Skin',root/'heldout',rate)
def audio(item):
    g,key,f,rate=item
    if g=='True stems':
        v,a=[sf.read(f/(k+'.wav'),dtype='float32')[0] for k in ('voice','backing')]
        v*=a.std()/v.std()*10**(-5/20)
        if rate==48000:v,a=[resample_poly(x,160,147,axis=0) for x in (v,a)]
    else:
        with np.load(f) as d:
            if g=='HTDemucs':
                v=d['vocals'].astype('f')
                a=d['mix'].astype('f')-v
            else:v,a=[d[k].astype('f') for k in ('voice','backing')]
    return v,a
def metrics(v,a,y):
    dot=lambda x,z:np.sum(x*z,dtype='d')
    r=y-a
    av=dot(a,v); aa=dot(a,a); vv=dot(v,v); rr=dot(r,r)
    # Joint least squares to disambiguate changes to accompaniment from voice.
    retain,bleed=np.linalg.solve([[aa,av],[av,vv]], [dot(y,a),dot(y,v)])
    db=lambda x:10*np.log10(max(1e-12,x))
    n=len(v)//8192*8192
    e=lambda x:np.sum(x[:n].reshape(-1,16384),axis=1,dtype='d')
    # Penalise bursts and opposite-phase leakage that cancel in whole-song projection.
    local=(e(r*v)**2/(e(v*v)+1e-9)).sum()/vv
    return db(rr/aa),db(rr/vv),db(bleed**2),db(local),db(retain**2)
def dll(path):
    run=ct.CDLL(str(path.resolve())).run
    run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
    def predict(x,rate):
        scale=30000/np.max(abs(x))
        src=np.ascontiguousarray(np.rint(x*scale),dtype='i2')
        out=np.empty(src.shape,'f')
        if run(src.ctypes.data,out.ctypes.data,len(x),rate,1)<=0:raise RuntimeError('C run failed')
        return out/scale
    return predict
def benchmark(root,names):
    tasks=list(cases(root))
    assert len(tasks)==148
    predictors={}
    for n in names:
        if n.endswith('.dll'):
            predictors[Path(n).stem]=dll(Path(n))
        else:
            import torch,karaoke
            net=karaoke.build()
            net.load_state_dict(torch.load(n+'.pt',weights_only=True))
            net.eval()
            @torch.no_grad()
            def predict(x,rate,m=net):
                z=karaoke.ms(torch.from_numpy(x.T[None]).cuda())
                pieces=[]
                for i in range(0,len(x),1024*1024):
                    s=max(0,i-24*1024)
                    u=m.separate(z[...,s:i+1048*1024])[0,:,i-s:i-s+1024*1024]
                    pieces.append(torch.stack((u[0]+u[1],u[0]-u[1]),1))
                return torch.cat(pieces).cpu().numpy()
            predictors[n]=predict
    def score(task):
        v,a=audio(task)
        return {n:[*task[:2],task[-1],*metrics(v,a,model(v+a,task[-1]))] for n,model in predictors.items()}
    records={k:[] for k in predictors}
    with ThreadPoolExecutor(max_workers=4 if all(x.endswith('.dll') for x in names) else 1) as pool:
        for i,result in enumerate(pool.map(score,tasks)):
            for k,row in result.items(): records[k].append(row)
            if (i+1)%25==0: print(i+1,flush=True)
    for k,data in records.items():
        with open(k+'.csv','w',newline='',encoding='utf-8') as f:
            w=csv.writer(f)
            w.writerow(['group','track','rate','residual_vs_backing_db','residual_vs_vocal_db','vocal_projection_db','local_vocal_db','backing_gain_db'])
            w.writerows(data)
        summary(k,data)
def summary(k,data):
    for name,rows in [('teacher',data[:100]),('stress',data[100:146]),('synth',[x for x in data[100:146] if x[0]=='Electronica']),('true44',data[146:147]),('true48',data[147:])]:
        print(k,name,np.median(np.array([r[3:] for r in rows],float),axis=0).round(3),flush=True)
if __name__=='__main__':benchmark(Path(sys.argv[1]),sys.argv[2:])
