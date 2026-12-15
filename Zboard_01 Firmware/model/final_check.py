"""Check a newly compiled firmware model, including isolated genres and true stems."""
import csv
import ctypes as ct
from concurrent.futures import ThreadPoolExecutor
import sys
import subprocess
from pathlib import Path
import numpy as np
from benchmark import compile_student, benchmark
from genres import clips


def check(root,work,out,name):
    folder=out/name
    folder.mkdir(exist_ok=True)
    lib=compile_student(out/(name+'.h'),folder,vectorize=True)
    lib=lib.replace(folder/(name+lib.suffix))
    with (folder/'verify.log').open('w') as log:
        subprocess.run([sys.executable,'-u',str(Path(__file__).with_name('verify.py')),str(lib),
                        str(root/'heldout'),'--demo',str(folder/'Compare.html')],
                       stdout=log,check=True)
    print((folder/'verify.log').read_text(),flush=True)
    benchmark(root/'references',[lib],folder/'scores.csv',independent=True)
    run=ct.CDLL(str(lib.resolve())).run
    run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
    def separate(x):
        scale=30000/np.abs(x).max()
        src=np.ascontiguousarray(np.rint(x*scale),dtype='i2')
        y=np.empty(src.shape,dtype='f')
        if run(src.ctypes.data,y.ctypes.data,len(src),44100,2)<=0 or not np.isfinite(y).all():
            raise RuntimeError('C inference failed')
        return y/scale
    def level(x):
        return 10*np.log10(np.mean(x*x,dtype='d')+1e-14)
    def score(clip):
        row,digest,a,v=clip
        return [name,row['style'],row['isrc'],row['title'],digest,
                level(separate(a))-level(a),level(v)-level(separate(a+v)-v)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(score,clips(work/'genre',root/'heldout',isolated=True)))
    assert len(records)==46
    with (folder/'genres.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.writer(f)
        writer.writerow(['model','genre','isrc','title','sha256','instrument_leakage_db','mixed_voice_snr_db'])
        writer.writerows(records)
    for group in ['all','Electronica']:
        vals=[r[-2:] for r in records if group=='all' or r[1]==group]
        print(group,len(vals),np.median(vals,axis=0).round(2),flush=True)


if __name__=='__main__':
    check(*map(Path,sys.argv[1:4]),sys.argv[4])
