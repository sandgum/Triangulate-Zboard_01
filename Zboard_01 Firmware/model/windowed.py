"""Small independent band masks with delayed stereo and transient evidence."""
from pathlib import Path
import sys
import torch
import numpy as np
from torch import nn
from temporal import evaluate, SEED

# Stereo ratio, relative spectral power, attack strength, local tonal contrast.
COLS = [3,6,8,10]
CONFIG = {'attack':(1,2,4,8), 'phrase':(1,4,12,28), 'broad':(2,8,24,64)}
class Windowed(nn.Module):
    def __init__(self,name):
        super().__init__()
        self.taps = [d for k in CONFIG[name] for d in (-k,k)]
        self.margin = max(self.taps)
        self.net = nn.Sequential(nn.Linear(64,24),nn.ReLU(),nn.Linear(24,16),
                                 nn.ReLU(),nn.Linear(16,1),nn.Sigmoid())

    def forward(self,x):
        m = self.margin
        n = x.shape[1]-2*m
        z = [x[:,m:-m]]+[x[:,m+d:m+d+n,:,COLS] for d in self.taps]
        return self.net(torch.cat(z,dim=-1)).squeeze(-1)


def fit(data,offsets,name,out,steps=8500):
    torch.manual_seed(SEED)
    model = Windowed(name).cuda()
    opt = torch.optim.AdamW(model.parameters(),lr=.0035,fused=True)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.00015)
    m = model.margin
    starts = torch.from_numpy(np.concatenate([np.arange(i+m,j-m)
                        for i,j in zip(offsets,offsets[1:]) if j>i+2*m])).cuda()
    taps = torch.tensor(model.taps,device='cuda')
    cols = torch.tensor(COLS,device='cuda')
    aux = data.index_select(2,cols)
    for step in range(1,steps+1):
        t = starts[torch.randint(len(starts),(12288,),device='cuda')]
        f = torch.randint(data.shape[1],t.shape,device='cuda')
        batch = data[t,f].float()
        local = aux[t[:,None]+taps,f[:,None]].flatten(1).float()
        y,w = batch[:,32:].unbind(-1)
        mask = model.net(torch.cat([batch[:,:32],local],dim=-1)).squeeze(-1)
        loss = ((mask-y).square()*w*(1+.18*y*(f>=80*data.shape[1]//192))).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        schedule.step()
        if step%2000==0:
            print(name,step,loss.item(),flush=True)
    torch.save(model.state_dict(),out/(name+'.pt'))
    return model.eval()


if __name__=='__main__':
    root,out = map(Path,sys.argv[1:3])
    offsets=np.load(out/'full.npy')
    data=torch.from_numpy(np.fromfile(out/'full.f16',dtype='f2').reshape(-1,192,34)).cuda()
    assert len(data)==offsets[-1]
    models={name:fit(data,offsets,name,out) for name in CONFIG}
    del data
    evaluate(root,models,out,'windowed.csv')
