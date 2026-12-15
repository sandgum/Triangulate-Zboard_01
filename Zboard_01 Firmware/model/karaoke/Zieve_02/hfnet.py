"""High-frequency residual suppressor. Causal, two channels, 36 frequency groups."""
import torch,math,sys,time,json
from torch import nn
from torch.nn import functional as F
import numpy as np
from pathlib import Path
W=16
DIL=(1,2,4,8)
class Treble(nn.Module):
    def __init__(self):
        super().__init__()
        self.scale=nn.BatchNorm2d(20)
        self.enc=nn.Sequential(nn.Conv2d(20,W,1,bias=False),nn.BatchNorm2d(W))
        self.layers=nn.ModuleList([nn.Sequential(nn.Conv2d(W,W,(2,3),dilation=(d,1),padding=(0,1),bias=False),nn.BatchNorm2d(W)) for d in DIL])
        self.out=nn.Conv2d(W,2,1)
        nn.init.constant_(self.out.bias,-2.)
    def forward(self,x):
        h=self.enc(self.scale(x.permute(0,3,1,2))).relu()
        for d,layer in zip(DIL,self.layers):
            h=(h+layer(F.pad(h,(0,0,d,0)))).relu()
        return self.out(h).permute(0,2,3,1).float().sigmoid()

def objective(net,b,penalty):
    with torch.autocast('cuda',dtype=torch.float16):
        cut=net(b[...,:20].float())
    v,a,clean,h=torch.split(b[:,16:,:,20:].float(),[2,2,1,1],dim=-1)
    cut=cut[:,16:]*h
    keep=(1-cut).square()
    # Local voice energy surviving the cascade versus the *additional* loss
    # of backing, normalised to music level. Group 4 hops to catch consonants.
    def group(q):
        return q.unflatten(1,(-1,4)).sum((2,3,4))
    v0=group(v);a0=group(a);orig=group(clean)
    floor=.025*(v0+orig).mean(1,keepdim=True)+.05
    leak=group(v*keep)/(v0+.25*orig+floor)
    lost=group(a*cut.square())/(a0+.10*v0+floor)
    gain=((group(a*keep)+floor)/(a0+floor)).sqrt()
    swing=(gain[:,1:]-gain[:,:-1]).square().mean()
    harm=(1-gain).square().mean()
    parts=torch.stack([leak.mean(),lost.mean(),harm,swing])
    return parts[0]+penalty*(parts[1]+1.8*parts[2]+1.4*parts[3]),parts.detach()
def train(tag,penalty,epochs=10):
    torch.set_num_threads(2)
    torch.manual_seed(9817)
    rng=np.random.default_rng(11243)
    net=Treble().cuda().to(memory_format=torch.channels_last)
    print('parameters',sum(p.numel() for p in net.parameters()),flush=True)
    src=Path('cache')
    while not (src/'complete.json').exists():time.sleep(5)
    files=sorted(src.glob('shard*.npy'))
    info=json.loads((src/'complete.json').read_text())
    assert len(files)==61 and info['songs']==1443
    if tag.startswith('pitch'):
        net.load_state_dict(torch.load('treble2.pt',map_location='cpu',weights_only=True))
        more=sorted(Path('.').glob('boost*.npy'))
        assert len(more)==13
        files+=more*2
    batch=32
    x=torch.zeros(batch,96,36,26,device='cuda',dtype=torch.float16)
    lr=torch.tensor(.002,device='cuda')
    opt=torch.optim.AdamW(net.parameters(),lr=lr,capturable=True,fused=True)
    def step():
        opt.zero_grad(set_to_none=True)
        loss,metrics=objective(net,x,penalty)
        loss.backward()
        norm=torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
        opt.step()
        return torch.cat([loss.detach().view(1),metrics,norm.view(1)])
    t=time.monotonic()
    g=None
    print('blocks',info['blocks'],'training',tag,penalty,flush=True)
    # Shuffle and rotate the shards between passes. Keep only one quarter
    # of the features in VRAM at once, leaving room for desktop audio.
    for ep in range(epochs):
        hist=[]
        for sub,ids in enumerate(np.array_split(rng.permutation(len(files)),4)):
            shards=[np.load(files[i],mmap_mode='c') for i in ids]
            count=sum(map(len,shards))
            bank=torch.empty(count,96,36,26,dtype=torch.float16,device='cuda')
            pos=0
            for data in shards:
                bank[pos:pos+len(data)].copy_(torch.from_numpy(data));pos+=len(data)
            ids=torch.randperm(len(bank),device='cuda')
            ids=torch.cat([ids,ids[:(-count)%batch]]).view(-1,batch)
            for i,row in enumerate(ids):
                pct=(ep+(sub+i/len(ids))/4)/epochs
                if i%8==0:lr.fill_((.00014+.00175*(1+math.cos(math.pi*pct)))*(.19 if tag.startswith('pitch') else 1))
                x.copy_(bank[row])
                if g is None:
                    stream=torch.cuda.Stream()
                    stream.wait_stream(torch.cuda.current_stream())
                    with torch.cuda.stream(stream):
                        for _ in range(4):step()
                        g=torch.cuda.CUDAGraph()
                        with torch.cuda.graph(g,stream=stream):stats=step()
                    torch.cuda.current_stream().wait_stream(stream)
                g.replay();hist.append(stats.clone())
            del bank
        metrics=torch.stack(hist).mean(0).cpu()
        print(tag,ep+1,round(time.monotonic()-t,2),'s',metrics.numpy().round(6),flush=True)
        if not torch.isfinite(metrics).all():raise RuntimeError('nonfinite loss')
        torch.save(net.state_dict(),f'{tag}{ep+1}.pt')
if __name__=='__main__':train(sys.argv[1],float(sys.argv[2]),int(sys.argv[3]))
