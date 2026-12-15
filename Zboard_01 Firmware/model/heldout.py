"""Independent waveform checks on real stems and the sung demo excerpt."""
import csv
from pathlib import Path
import sys
import numpy as np
import torch
import soundfile as sf
from scipy.fft import irfft
from scipy.signal import resample_poly
import train
from temporal import CONFIG as temporal_config, Delayed
from windowed import CONFIG as window_config, Windowed
from context import Context
from pyramid import Pyramid
from verify import snr


@torch.no_grad()
def check(root,out,scale,report):
    train.set_resolution(scale)
    from train import H, WINDOW, WIDTH, group_power, features, spec
    folder = out if scale==1 else out/str(train.N)
    models = {k:Windowed(k) for k in window_config}
    if scale==1:
        models.update({k:Delayed(k) for k in temporal_config})
        models.update(pyr16=Pyramid([12,16,24,32,48]),pyr32=Pyramid([16,24,32,48,64,80]))
    else:
        models.update(context=Context(scale),drum_focus=Context(scale))
    for name in list(models):
        file=folder/(name+'.pt')
        if not file.exists():
            del models[name]
            continue
        models[name].load_state_dict(torch.load(file,map_location='cpu',weights_only=True))
        models[name].cuda().eval()
    for song in ('Under My Skin','Here Lies'):
        if song=='Under My Skin':
            v,a=[sf.read(root/'heldout'/(name+'.wav'),dtype='float32')[0] for name in ('voice','backing')]
            v*=a.std()/v.std()*10**(-5/20)
        else:
            with np.load(root/'pairs'/'8895fb573fb56a70cbc1040cf526de9e33beb23e.npz') as d:
                v,a=d['voice'],d['backing']
        for rate in ([44100,48000] if song=='Under My Skin' else [44100]):
            if rate!=44100:
                v,a=[resample_poly(x,rate,44100,axis=0) for x in (v,a)]
            mix=v+a
            pad=lambda x: np.pad(x,(H,H+(-len(x))%H))
            mid=spec(pad(mix.mean(1)))
            side=spec(pad((mix[:,0]-mix[:,1])*.5))
            x=torch.from_numpy(features(group_power(mid),group_power(side),rate)).cuda()
            for name,net in models.items():
                m=net.margin
                inp= torch.nn.functional.pad(x,(0,0,0,0,m,m))
                masks=[net(inp[None,i:i+512+2*m])[0].cpu().numpy() for i in range(0,len(x),512)]
                mask=np.concatenate(masks)
                frames=irfft(mid*np.repeat(mask,WIDTH,axis=1))*WINDOW
                y=(frames[:-1,H:]+frames[1:,:H]).ravel()[:len(v),None]
                report.writerow([train.N,name,song,rate,snr(v,y),snr(a,mix-y)])


if __name__=='__main__':
    root,out=map(Path,sys.argv[1:3])
    with (out/'heldout.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['fft','model','song','rate','voice_snr_db','backing_snr_db'])
        for k in (1,2,4):
            check(root,out,k,writer)
            f.flush()
            print('Finished',train.N,flush=True)
