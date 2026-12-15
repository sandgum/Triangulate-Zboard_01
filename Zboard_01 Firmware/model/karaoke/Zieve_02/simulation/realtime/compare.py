"""Compare candidate C paths with the original Zieve_02 Full desktop runtime."""
import csv,sys,ctypes as ct,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
root=Path(sys.argv[1])
work=Path.cwd().parent
sys.path.insert(0,str(work/'teacher2'))
from score import audio,cases
class Render:
    def __init__(self,dll,w):
        self.lib=ct.CDLL(str(dll.resolve()))
        self.weights=np.fromfile(w,'u1')
        self.lib.bind_model.argtypes=[ct.c_void_p,ct.c_uint]
        assert self.lib.bind_model(self.weights.ctypes.data,len(self.weights))>0
        self.lib.run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
    def __call__(self,x,rate):
        y=np.empty(x.shape,'f')
        assert self.lib.run(x.ctypes.data,y.ctypes.data,len(x),rate,1)>0
        assert np.isfinite(y).all()
        return y
release=work/'highs/release'
ref=Render(release/'runtime/wide.dll',release/'w8.bin')
nets={arg:Render(Path(arg+'-native/test.dll'),Path('main/w8v.bin')) for arg in sys.argv[2:]}
here=Path.cwd()
os.chdir(work/'karaoke')
items=[(g,k,f.resolve(),r) for g,k,f,r in cases(root)]
os.chdir(here)
female=sorted((work/'karaoke').glob('stress*.npz'))
edm=[];other=[]
for f in female:
    with np.load(f) as d:(edm if str(d['genre'])=='Electronica' else other).append(f)
with np.load(work/'highs/f9.npz') as d:
    for i,k in enumerate(d.files):
        v=d[k]
        with np.load(edm[i//2] if i%2==0 else other[i//2]) as a:back=a['backing'].astype('f')
        n=min(len(v),len(back))
        v=v[(len(v)-n)//2:(len(v)-n)//2+n];back=back[:n]
        v=v*(back.std()/v.std()*10**(-5/20))
        items.append(('F9',k,(np.repeat(v[:,None],2,axis=1),back),44100))
def check(pair):
    i,(g,k,f,r)=pair
    v,a=f if g=='F9' else audio((g,k,f,r))
    n=min(len(a),len(v),r*6)
    x=(v[:n]+a[:n])
    amp=30000/max(1.e-7,np.max(abs(x)))
    pcm=np.ascontiguousarray((x*amp).round(),dtype='i2')
    out=[]
    target=ref(pcm,r)
    def power(z):return (z*z).mean(dtype='d')+1.e-10
    db=lambda z:10*np.log10(z)
    for name,net in nets.items():
        y=net(pcm,r)
        err=y-target
        snr=db(power(target)/power(err))
        z0=target[:len(y)//1024*1024].reshape(-1,1024,2)
        z1=y[:len(y)//1024*1024].reshape(-1,1024,2)
        def high(z):
            f=np.fft.rfft(z*np.hanning(1024)[None,:,None],axis=1)
            return np.abs(f[:,int(6000*1024/r):])**2
        a0=high(z0);a1=high(z1)
        e0=a0.mean((1,2));e1=a1.mean((1,2))
        active=e0>max(e0.max()*1.e-4,1.e-8)
        delta=db((e1+1)/(e0+1))
        def vocal(z):
            voice=v[:len(z)*1024].reshape(z.shape)*amp
            coef=(z*voice).mean((1,2))/(1.e-5+(voice*voice).mean((1,2)))
            return db(power(voice*np.maximum(0,coef)[:,None,None])/power(voice)+1.e-9)
        out.append([name,g,i,r,n, snr,db(power(y)/power(target)),vocal(z1)-vocal(z0),
                np.sqrt(np.mean(delta[active]**2)) if active.any() else 0,
                db((e1.mean()+1)/(e0.mean()+1))])
    return out
print('cases',len(items),flush=True)
with open(sys.argv[2]+'-quality.csv','w',newline='') as dest, ThreadPoolExecutor(5) as pool:
    writer=csv.writer(dest);writer.writerow(['model','group','index','rate','frames','snr_db','level_delta_db','voice_projection_delta_db','high_rms_delta_db','high_level_delta_db'])
    for i,rows in enumerate(pool.map(check,enumerate(items))):
        writer.writerows(rows)
        if i%20==0:print(i,rows[0][1],round(rows[0][5],2),flush=True);dest.flush()
