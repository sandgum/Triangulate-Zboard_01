"""Genre stress test using unseen instrumentals and an independently held-out singer."""
from pathlib import Path
import argparse
import csv
import ctypes as ct
import hashlib
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


def clips(folder,heldout,isolated=False):
    voice,fs=sf.read(heldout/'voice.wav',always_2d=True,dtype='float32')
    assert fs==44100
    length=16*fs
    passages=voice[:len(voice)//length*length].reshape(-1,length,2)
    v=max(passages,key=lambda x:x.std())
    if isolated:
        from isolated_audio import decode
        with Path(__file__).with_name('genres.csv').open(encoding='utf-8-sig') as f:
            hashes={r['isrc']:r['sha256'] for r in csv.DictReader(f)}
    for row in csv.DictReader((folder/'selection.csv').read_text(encoding='utf-8-sig').splitlines()):
        path=folder/(row['isrc']+'.mp3')
        with path.open('rb') as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        if row.get('sha256',digest)!=digest:
            raise ValueError(path)
        if isolated:
            payload=path.read_bytes()
            if hashlib.sha256(payload).hexdigest()!=hashes[row['isrc']]:
                raise ValueError('Wrong genre clip')
            x,rate=decode(payload)
        else:
            x,rate=sf.read(path,always_2d=True,dtype='float32')
        if len(x)<rate*32:
            raise ValueError(f'Incomplete download {path}')
        start=(len(x)-16*rate)//2
        a=x[start:start+16*rate]
        if rate!=fs:
            a=resample_poly(a,fs,rate,axis=0)
        if a.shape[1]==1:
            a=np.repeat(a,2,axis=1)
        assert a.shape==v.shape and a.std()>1e-5
        yield row,digest,a,v*(a.std()/v.std())*10**(-5/20)


def evaluate(folder,heldout,libraries,output,isolated=False):
    funcs={}
    for lib in libraries:
        run=ct.CDLL(str(lib.resolve())).run
        run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
        funcs[lib.stem]=run
    def separate(run,x):
        scale=30000/np.abs(x).max()
        src=np.ascontiguousarray(np.rint(x*scale),dtype='i2')
        result=np.empty(src.shape,dtype='f')
        run(src.ctypes.data,result.ctypes.data,len(src),44100,2)
        if not np.isfinite(result).all():
            raise ValueError('Invalid output')
        return result/scale
    def level(x):
        return 10*np.log10(np.mean(x*x,dtype='d')+1e-14)
    records=[]
    for row,digest,a,v in clips(folder,heldout,isolated):
        for model,run in funcs.items():
            leakage=level(separate(run,a))-level(a)
            snr=level(v)-level(separate(run,a+v)-v)
            records.append([model,row['style'],row['isrc'],row['title'],digest,leakage,snr])
    with output.open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f)
        w.writerow(['model','genre','isrc','title','sha256','instrument_leakage_db','mixed_voice_snr_db'])
        w.writerows(records)
    for model in funcs:
        for genre in ['all','Electronica']:
            scores=[r[-2:] for r in records if r[0]==model and (genre=='all' or r[1]==genre)]
            print(model,genre,len(scores),np.median(scores,axis=0).round(2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('heldout',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('libraries',nargs='+',type=Path)
    args=parser.parse_args()
    evaluate(args.folder,args.heldout,args.libraries,args.output)
