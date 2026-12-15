"""Chunked frequency-time encoder/decoder. Pooling lets context grow at low MAC cost."""
import sys
from pathlib import Path
import torch
from torch import nn
import numpy as np
from temporal import SEED, evaluate


class Pyramid(nn.Module):
    margin = 0
    def __init__(self,widths):
        super().__init__()
        self.start=nn.Linear(32,widths[0])
        self.down=nn.ModuleList()
        self.up=nn.ModuleList()
        self.refine=nn.ModuleList()
        for c,d in zip(widths,widths[1:]):
            self.down.append(nn.Linear(4*c,d))
            self.up.append(nn.Linear(d,4*c))
            self.refine.append(nn.Linear(2*c,c))
        self.core=nn.Sequential(nn.Linear(widths[-1],widths[-1]),nn.ReLU(),
                                nn.Linear(widths[-1],widths[-1]),nn.ReLU())
        self.end=nn.Linear(widths[0],1)
        self.block=2**len(self.down)

    def forward(self,x):
        b,t,f,c=x.shape
        z=self.start(nn.functional.pad(x,(0,0,0,0,0,(-t)%self.block))).relu()
        skips=[]
        for layer in self.down:
            skips.append(z)
            _,h,w,c=z.shape
            z=z.view(b,h//2,2,w//2,2,c).transpose(2,3).reshape(b,h//2,w//2,4*c)
            z=layer(z).relu()
        z=self.core(z)+z
        for i in reversed(range(len(skips))):
            skip=skips[i]
            _,h,w,c=skip.shape
            z=self.up[i](z).view(b,h//2,w//2,2,2,c).transpose(2,3).reshape_as(skip)
            z=self.refine[i](torch.cat([z,skip],dim=-1)).relu()
        return self.end(z[:,:t]).squeeze(-1).sigmoid()


def train(data,offsets,out,name,widths,steps):
    torch.manual_seed(SEED)
    net=Pyramid(widths).cuda()
    print(name,sum(p.numel() for p in net.parameters()),'parameters',flush=True)
    opt=torch.optim.AdamW(net.parameters(),lr=.0025,fused=True)
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.0001)
    length=64
    starts=torch.from_numpy(np.concatenate([np.arange(i,j-length+1)
                          for i,j in zip(offsets,offsets[1:]) if j>=i+length])).cuda()
    time=torch.arange(length,device='cuda')
    freq=torch.arange(192,device='cuda')
    for step in range(1,steps+1):
        first=starts[torch.randint(len(starts),(12,1),device='cuda')]
        batch=data[first+time].float()
        y,w=batch[...,32:].unbind(-1)
        with torch.autocast('cuda',dtype=torch.bfloat16):
            pred=net(batch[...,:32]).float()
        loss=((pred-y).square()*w*(1+.2*y*(freq>=80))).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(),1.)
        opt.step()
        schedule.step()
        if step%1000==0:
            print(name,step,loss.item(),flush=True)
    torch.save(net.state_dict(),out/(name+'.pt'))
    return net.eval()


if __name__=='__main__':
    root,out=map(Path,sys.argv[1:3])
    offsets=np.load(out/'full.npy')
    data=torch.from_numpy(np.fromfile(out/'full.f16',dtype='f2').reshape(-1,192,34)).cuda()
    assert len(data)==offsets[-1]
    models={}
    for name,widths in [('pyr16',[12,16,24,32,48]),('pyr32',[16,24,32,48,64,80])]:
        models[name]=train(data,offsets,out,name,widths,6500)
    del data
    evaluate(root,models,out,'pyramid.csv')
