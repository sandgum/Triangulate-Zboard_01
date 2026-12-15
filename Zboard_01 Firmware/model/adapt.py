"""Retrain the deployable 0.2 kernel from the base cache plus new teacher pairs."""
import sys
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import torch
from torch import nn
from catalogue import rows
from train import SEED, group_power, spec, features, export


def additional(folder,manifest,stride=2,*,records=None,seed=SEED+1):
    rng=np.random.default_rng(seed)
    for row in (rows(manifest) if records is None else records):
        if records is None and (row['title'] in ('Inner Peace Meditation','Inspiring Piano') or 'FREE BEAT' in row['title']):
            continue
        path=folder/(row['sha1']+'.npz')
        if not path.exists():
            continue
        with np.load(path) as d:
            v,a=d['voice'].astype('f'),d['backing'].astype('f')
        for i in range(len(v)//(5*44100)):
            section=slice(i*5*44100,(i+1)*5*44100)
            voice,music=v[section],a[section]
            if music.std()<.001:
                continue
            rate=int(rng.choice([44100,48000]))
            if i%3==1:
                voice=voice*10**(rng.uniform(-4,4)/20)
            if i%3==2:
                # Break song-specific accompaniment correlations.
                j=(i+3)%(len(a)//(5*44100))
                music=a[j*5*44100:(j+1)*5*44100]
            x=voice+music
            def fft(y):
                return spec(resample_poly(y,rate,44100) if rate!=44100 else y)
            mid=fft(x.mean(1))
            side=fft((x[:,0]-x[:,1])*.5)
            ref=fft(voice.mean(1))
            pv,pa=group_power(ref),group_power(mid-ref)
            weight=(pv+pa)**.38
            weight/=weight.mean()+1e-6
            target=pv/(pv+pa+1e-8)
            f=features(group_power(mid),group_power(side),rate)
            yield np.concatenate((f,target[...,None],weight[...,None]),axis=-1).astype('f2')[::stride]


def fit(base,extra,path,amount):
    torch.manual_seed(SEED)
    net=nn.Sequential(nn.Linear(32,24),nn.ReLU(),nn.Linear(24,12),nn.ReLU(),
                      nn.Linear(12,1),nn.Sigmoid()).cuda()
    opt=torch.optim.AdamW(net.parameters(),lr=.004,fused=True)
    steps=12000
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.00015)
    def sample(data,n):
        return data[torch.randint(len(data),(n,),device='cuda')]
    for step in range(steps):
        b=torch.cat([sample(base,8192-amount),sample(extra,amount)]).float()
        mask=net(b[:,:32]).flatten()
        loss=((mask-b[:,32]).square()*b[:,33]).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        schedule.step()
    export(net,path)
    print(path.name,loss.item(),flush=True)


if __name__=='__main__':
    from benchmark import compile_student, benchmark
    root,out,manifest=map(Path,sys.argv[1:4])
    folder=out/'more'
    extra=np.concatenate(list(additional(folder,manifest))).reshape(-1,34)
    print(len(extra),'additional rows',flush=True)
    base=np.memmap(out/'full.f16',mode='r',dtype='f2').reshape(-1,192,34)
    base=torch.from_numpy(base[::3].copy().reshape(-1,34)).cuda()
    extra=torch.from_numpy(extra).cuda()
    libs=[]
    for n in [2048,4096]:
        name='adapt'+str(n)
        path=folder/(name+'.h')
        fit(base,extra,path,n)
        d=folder/name
        d.mkdir(exist_ok=True)
        lib=compile_student(path,d)
        libs.append(lib.replace(d/(name+lib.suffix)))
    benchmark(root/'references',libs,folder/'adapt.csv')
