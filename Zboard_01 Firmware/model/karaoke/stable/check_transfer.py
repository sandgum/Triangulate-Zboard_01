"""Measure all three C kernels with the mixture masks held fixed."""
from duck import *
import ctypes as ct
from concurrent.futures import ThreadPoolExecutor
from score import dll

def load(path):
    lib=ct.CDLL(str(path.resolve()))
    lib.extract.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int]
    return lib

root,wide=map(Path,sys.argv[1:3])
lib=load(D/'wide_check/check.dll')
buf=np.fromfile(wide/'w8.bin','u1')
lib.bind_model.argtypes=[ct.c_void_p,ct.c_uint]
assert lib.bind_model(buf.ctypes.data,len(buf))>0
def run(task):
    v,a=audio(task)
    x=v+a
    pcm=np.ascontiguousarray(np.rint(x*(30000/np.max(abs(x)))),dtype='i2')
    n=(len(x)+1023)//1024+1
    masks=np.empty((n,3,1024),'f')
    if lib.extract(pcm.ctypes.data,masks.ctypes.data,len(x),task[-1])!=n:raise ValueError('failed extraction')
    return v,a,masks
@torch.no_grad()
def test():
    rows=[]
    tasks=list(cases(root))
    with ThreadPoolExecutor(max_workers=4) as pool:
        # Bound memory even on slow graphics cards.
        for start in range(0,len(tasks),8):
            for task,(v,a,m) in zip(tasks[start:start+8],pool.map(run,tasks[start:start+8])):
                za,zv=[torch.from_numpy(y).cuda()[None] for y in (a,v)]
                pieces=[]
                for i in range(0,len(v),1024*H):
                    l=max(0,i-H)
                    r=min(len(v),i+1025*H)
                    spec_a,spec_v=spec(za[:,l:r]),spec(zv[:,l:r])
                    u=torch.from_numpy(m[l//H:l//H+spec_a.shape[1]]).cuda()[None]
                    keep=F.pad(baseline(u),(0,1),value=1)
                    pieces.append(torch.stack([render(keep*sp)[:,i-l:i-l+min(1024*H,r-i)] for sp in (spec_a,spec_v)]))
                ya,yv=torch.cat(pieces,dim=2)
                rows.append([*task[:2],task[-1],*measure(za,zv,ya,yv)[0].cpu().numpy()])
            print(len(rows),flush=True)
    assert len(rows)==148
    with (D/'guard-int8.csv').open('w',newline='',encoding='utf8') as file:
        w=csv.writer(file);w.writerow(['group','track','rate',*FIELDS]);w.writerows(rows)
    summary({'wide':rows})
if __name__=='__main__':test()
