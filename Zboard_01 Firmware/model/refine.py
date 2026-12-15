"""Second-stage shared mask with cross-band agreement and future context."""
from pathlib import Path
import sys
import numpy as np
import torch
from torch import nn
from final_fit import restore,network
import train
from temporal import evaluate
from final_eval import crosscheck

# 5 hops of mask lookahead, in addition to the first stage's 8 raw hops.
T=5
G=(0,12,32,64,128,192,384)
FEATURES=[0,1,3,4,6,7,8,9,10,12,13,27]
TIME=[-1,1,-2,2,-5,5]


def context(x,y):
    # Approximate loudness weighting using the existing log-energy feature.
    weights=(x[...,6]+.8).clamp_min(.03)**3
    def score(lo,hi):
        w=weights[...,lo:hi]
        return (y[...,lo:hi]*w).sum(-1)/w.sum(-1)
    global_scores=[score(i,j) for i,j in zip(G,G[1:])]
    voice=score(6,128)
    spread=score(0,384)
    pad=lambda x: x[:,T:-T]
    parts=[pad(y)]
    for d in TIME:
        parts.append(y[:,T+d:y.shape[1]-T+d])
    bins=torch.arange(y.shape[-1],device=y.device)
    for k in [1,3]:
        parts.append((pad(y)[...,(bins-k).clamp_min(0)]+pad(y)[...,(bins+k).clamp_max(383)])*.5)
    parts.extend((pad(y)[...,bins//2],pad(y)[...,(bins*2).clamp_max(383)]))
    parts.extend(pad(x)[...,i] for i in FEATURES)
    parts.extend(pad(g).unsqueeze(-1) for g in global_scores)
    parts.extend([pad(voice).unsqueeze(-1),pad(spread).unsqueeze(-1),
                  (.5*(voice[:,:-2*T]+voice[:,2*T:])).unsqueeze(-1)])
    return torch.stack(torch.broadcast_tensors(*parts),dim=-1)


class Refined(nn.Module):
    def __init__(self,first):
        super().__init__()
        self.first=first
        self.margin=T+first.margin
        self.correct=network([16,8])
        self.correct[0]=nn.Linear(32,16)

    def forward(self,x):
        y=self.first(x)
        f=context(x[:,8:-8],y)
        return self.correct(f).squeeze(-1)


@torch.no_grad()
def prepare(first,src,offsets,n,seed,starts=None):
    # Sample full-context rows inside each individual excerpt. The same clip
    # never spans two tracks. Uniform sampling across bands retains negatives.
    rng=np.random.default_rng(seed)
    stride=160
    if starts is None:
        starts=np.array([rng.integers(i,j-stride+1) for i,j in zip(offsets,offsets[1:]) if j>=i+stride])
    result=torch.empty((len(starts),n,35),device='cuda',dtype=torch.float16)
    for i in range(0,len(starts),6):
        piece=starts[i:i+6]
        batch=torch.from_numpy(np.stack([src[k:k+stride] for k in piece])).cuda().float()
        x=batch[...,:32]
        y=first(x)
        f=context(x[:,8:-8],y)
        b=torch.arange(len(piece),device='cuda')[:,None]
        t=torch.randint(f.shape[1],(len(piece),n),device='cuda')
        k=torch.randint(384,t.shape,device='cuda')
        result[i:i+len(piece),:,:32]=f[b,t,k]
        result[i:i+len(piece),:,32:34]=batch[b,t+13,k,32:]
        result[i:i+len(piece),:,34]=(k>=160)
    return result.flatten(0,1)


def build(first,work,out,remixed=False):
    def data(path):
        return np.memmap(path,mode='r',dtype='f2').reshape(-1,384,34)
    base=prepare(first,data(work/'2048/full.f16'),np.load(work/'2048/full.npy'),6144,3101)
    archive=prepare(first,data(out/'seq.f16'),np.load(out/'seq.npy'),6144,8301)
    # Replay the pilot excerpts using their original sample rate schedule.
    pilot=data(work/'more/extra.f16')
    rates=np.random.default_rng(3102)
    lens=[]
    for _ in range(38):
        for j in range(12):
            rate=int(rates.choice([44100,48000]))
            if j%3==1:
                rates.uniform(-4,4)
            lens.append((5*rate-2048)//1024+1)
    assert sum(lens)==len(pilot)
    extra=prepare(first,pilot,np.r_[0,np.cumsum(lens)],4096,173)
    cross=None
    if remixed:
        cross=prepare(first,data(out/'cross.f16'),np.load(out/'cross.npy'),4096,1792)
    return torch.cat((base,extra)),archive,cross


def fit(first,work,out,name):
    torch.manual_seed(train.SEED)
    print('Preparing',name,flush=True)
    m=Refined(first).cuda()
    base,archive,cross=build(first,work,out,name.endswith('_mix'))
    print('Training',name,len(base),len(archive),flush=True)
    steps=10000 if cross is None else 15000
    opt=torch.optim.AdamW(m.correct.parameters(),lr=.003,fused=True)
    sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.00012)
    def sample(data,n):
        return data[torch.randint(len(data),(n,),device='cuda')]
    for i in range(steps):
        if cross is None:
            b=torch.cat((sample(base,4096),sample(archive,8192))).float()
        else:
            b=torch.cat((sample(base,4096),sample(archive,5120),sample(cross,3072))).float()
        mask=m.correct(b[:,:32]).flatten()
        y,w,h=b[:,32:].unbind(-1)
        loss=((mask-y).square()*w*(1+.3*h*y)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        sched.step()
    print('Fitted',name,loss.item(),flush=True)
    torch.save(m.correct.state_dict(),out/(name+'.correction.pt'))
    tmp=out/(name+'.correction.h')
    train.export(m.correct,tmp)
    text=tmp.read_text().replace('float w','float refine_w').replace('float b','float refine_b')
    header=(out/(name+'.h')).read_text()
    (out/(name+'_refined.h')).write_text(header+'\n#define REFINE_MASK 1\n'+text,newline='\n')
    return m.eval()


if __name__=='__main__':
    root,work,out=map(Path,sys.argv[1:4])
    names=sys.argv[4:] or ['compact','deep','large']
    train.set_resolution(2)
    models={}
    for name in names:
        first=restore(out,name)
        if (out/(name+'_refined.h')).exists():
            m=Refined(first).cuda()
            m.correct.load_state_dict(torch.load(out/(name+'.correction.pt'),weights_only=True))
            models[name+'_refined']=m.eval()
        else:
            models[name+'_refined']=fit(first,work,out,name)
    tag='refined_mix' if names[0].endswith('_mix') else 'refined'
    evaluate(root,models,out,tag+'.csv')
    crosscheck(root,work,models,out,tag)
