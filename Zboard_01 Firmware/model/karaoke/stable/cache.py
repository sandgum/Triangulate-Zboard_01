from pathlib import Path
import os,sys,ctypes as ct
import numpy as np
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from score import cases,audio
fn=ct.CDLL(str(Path('stable/extract.dll').resolve())).extract
fn.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int]
def process(job):
    i,task=job
    path=Path('stable')/('mask%03d.npy'%i)
    if path.exists():return
    v,a=audio(task)
    x=a+v
    src=np.ascontiguousarray(np.rint(x*(30000/np.max(abs(x)))),dtype='i2')
    masks=np.empty(((len(x)+1023)//1024+1,3,1024),'f')
    assert fn(src.ctypes.data,masks.ctypes.data,len(x),task[-1])==len(masks)
    assert np.isfinite(masks).all()
    dst=path.with_suffix('.temp')
    with dst.open('wb') as f:np.save(f,masks.astype('f2'))
    dst.replace(path)
if __name__=='__main__':
    items=list(cases(Path(sys.argv[1])))
    assert len(items)==148
    with ThreadPoolExecutor(max_workers=5) as pool:
        for i,_ in enumerate(pool.map(process,enumerate(items))):
            if i%20==0:print(i,flush=True)
    print('Done')

