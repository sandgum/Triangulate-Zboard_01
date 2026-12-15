"""Learn shared per-band features once, reuse them at past and future taps."""
import sys
from pathlib import Path
import numpy as np
import torch
from torch import nn
import train
from temporal import evaluate, SEED


class Context(nn.Module):
    def __init__(self,scale):
        super().__init__()
        self.taps = [0,-1,1,-2,2,-4,4,-8,8] if scale==2 else [0,-1,1,-2,2,-4,4,-6,6]
        self.margin=max(self.taps)
        self.enc=nn.Linear(32,16)
        self.head=nn.Sequential(nn.Linear(80,20),nn.ReLU(),nn.Linear(20,12),
                                nn.ReLU(),nn.Linear(12,1),nn.Sigmoid())

    def forward(self,x):
        z=self.enc(x).relu()
        m=self.margin
        n=x.shape[1]-2*m
        v=[z[:,m:m+n]]+[z[:,m+d:m+d+n,:,:8] for d in self.taps[1:]]
        return self.head(torch.cat(v,dim=-1)).squeeze(-1)


def fit(data,offsets,k,folder,weighted,steps=11000,base_end=None):
    torch.manual_seed(SEED)
    name='drum_focus' if weighted else 'context'
    net=Context(k).cuda()
    opt=torch.optim.AdamW(net.parameters(),lr=.0035,fused=True)
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.0002)
    m=net.margin
    starts=torch.from_numpy(np.concatenate([np.arange(i+m,j-m) for i,j in zip(offsets,offsets[1:])])).cuda()
    taps=torch.tensor(net.taps,device='cuda')
    end=len(offsets)-1 if base_end is None else base_end
    drum_start,drum_end=int(offsets[end-120]),int(offsets[end])
    for step in range(1,steps+1):
        t=starts[torch.randint(len(starts),(8192,),device='cuda')]
        f=torch.randint(data.shape[1],t.shape,device='cuda')
        b=data[t[:,None]+taps,f[:,None]].float()
        z=net.enc(b[...,:32]).relu()
        mask=net.head(torch.cat((z[:,0],z[:,1:,:8].flatten(1)),dim=-1)).flatten()
        y,w=b[:,0,32:].unbind(-1)
        # A pure drum error receives extra cost. Keep the consonant loss on
        # voice-rich high bands, avoiding blanket attenuation of the entire mask.
        if weighted:
            w=w*(1+1.5*((t>=drum_start)&(t<drum_end))*(1-y)+.35*y*(f>=80*k))
        loss=((mask-y).square()*w).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        schedule.step()
        if step%2000==0:
            print(name,step,loss.item(),flush=True)
    torch.save(net.state_dict(),folder/(name+'.pt'))
    return net.eval()


if __name__=='__main__':
    root,out=map(Path,sys.argv[1:3])
    for k in (2,4):
        train.set_resolution(k)
        folder=out/str(train.N)
        offsets=np.load(folder/'full.npy')
        data=torch.from_numpy(np.fromfile(folder/'full.f16',dtype='f2').reshape(-1,len(train.BINS),34)).cuda()
        assert len(data)==offsets[-1]
        models={name:fit(data,offsets,k,folder,w) for name,w in [('context',False),('drum_focus',True)]}
        del data
        evaluate(root,models,folder,'context.csv')
