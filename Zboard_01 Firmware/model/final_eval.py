"""Offline selection on teacher clips and unchanged, isolated genre recordings."""
from pathlib import Path
import argparse
import csv
import numpy as np
import torch
import soundfile as sf
from scipy.fft import irfft
from scipy.signal import resample_poly
import train
from temporal import evaluate
from final_fit import restore,TRIALS
from genres import clips
from verify import snr


@torch.no_grad()
def separate(x,rate,models):
    from train import H, WINDOW, WIDTH, group_power, features, spec
    pad=lambda v: np.pad(v,(H,H+(-len(v))%H))
    mid=spec(pad(x.mean(1)))
    side=spec(pad((x[:,0]-x[:,1])*.5))
    z=torch.from_numpy(features(group_power(mid),group_power(side),rate)).cuda()
    result={}
    for name,net in models.items():
        m=net.margin
        inp=torch.nn.functional.pad(z,(0,0,0,0,m,m))
        mask=torch.cat([net(inp[None,i:i+512+2*m])[0] for i in range(0,len(z),512)]).cpu().numpy()
        frames=irfft(mid*np.repeat(mask,WIDTH,axis=1))*WINDOW
        result[name]=(frames[:-1,H:]+frames[1:,:H]).ravel()[:len(x),None]
    return result


def crosscheck(root,work,models,out,tag):
    v,a=[sf.read(root/'heldout'/(name+'.wav'),dtype='float32')[0] for name in ('voice','backing')]
    v*=a.std()/v.std()*10**(-5/20)
    tests=[('Under My Skin',v,a,44100),('Under My Skin',resample_poly(v,160,147,axis=0),
                                         resample_poly(a,160,147,axis=0),48000)]
    with np.load(root/'pairs/8895fb573fb56a70cbc1040cf526de9e33beb23e.npz') as d:
        tests.append(('Here Lies',d['voice'],d['backing'],44100))
    with (out/(tag+'-songs.csv')).open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['model','song','rate','voice_snr_db','backing_snr_db'])
        for song,v,a,rate in tests:
            for name,y in separate(v+a,rate,models).items():
                w.writerow([name,song,rate,snr(v,y),snr(a,v+a-y)])
    records=[]
    for row,digest,a,v in clips(work/'genre',root/'heldout',isolated=True):
        pure=separate(a,44100,models)
        mix=separate(a+v,44100,models)
        for name in models:
            leak=10*np.log10((np.mean(pure[name]**2)+1e-14)/np.mean(a**2))
            records.append([name,row['style'],row['isrc'],leak,snr(v,mix[name])])
    assert len(records)==46*len(models)
    with (out/(tag+'-genres.csv')).open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['model','genre','isrc','instrument_leakage_db','mixed_voice_snr_db'])
        w.writerows(records)
    for name in models:
        print(name,'all / synth',
              *[np.median([r[-2:] for r in records if r[0]==name and (not g or r[1]==g)],axis=0).round(2)
                for g in ('','Electronica')],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('root',type=Path)
    ap.add_argument('work',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('tag')
    ap.add_argument('models',nargs='*',default=list(TRIALS))
    args=ap.parse_args()
    train.set_resolution(2)
    models={n:restore(args.out,n) for n in args.models}
    evaluate(args.root,models,args.out,args.tag+'.csv')
    crosscheck(args.root,args.work,models,args.out,args.tag)
