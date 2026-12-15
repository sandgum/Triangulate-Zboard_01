"""Learn a bounded correction from both frozen mask estimates and local mix statistics."""
from pathlib import Path
import sys,time,math
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
H=1024
def spec(x):
    # Stereo PCM -> mid/side, shape B x frames x 2 x bins
    w=torch.sin((torch.arange(2048,device=x.device)+.5)*(math.pi/2048))
    mid,side=(x[:,:,0]+x[:,:,1])*.5,(x[:,:,0]-x[:,:,1])*.5
    z=torch.stack((mid,side),1)
    return torch.fft.rfft(F.pad(z,(H,H+(-x.shape[1])%H)).unfold(-1,2048,H)*w).transpose(1,2)
def render(z):
    w=torch.sin((torch.arange(2048,device=z.device)+.5)*(math.pi/2048))
    f=torch.fft.irfft(z.transpose(1,2))*w
    y=(f[:,:,:-1,H:]+f[:,:,1:,:H]).flatten(-2)
    return torch.stack((y[:,0]+y[:,1],y[:,0]-y[:,1]),-1)
def source_masks(m):
    a,b,c=m.unbind(2)
    return torch.stack((.65*a+.35*b,c),2)
def inputs(m,x):
    a,b,c=m.unbind(2)
    p=x.real[...,:1024].square()+x.imag[...,:1024].square()
    pm,ps=p.unbind(2)
    e=pm+ps
    k=.65*a+.35*b
    idx=torch.arange(1024,device=m.device)/1024.
    sig=lambda u,v:u/(u+v+1.e-7)
    avg=lambda x:x.mean(-1,keepdim=True)
    # Compress powers to keep loud bass from dominating the occupancy statistic.
    mass=(e+1e-12).sqrt()
    global_keep=avg(k*mass)/(avg(mass)+1.e-6)
    mid_share=sig(pm,ps)
    prev=lambda x,d:F.pad(x[:,:-d],(0,0,d,0))
    vals=[a,b,c,abs(a-b),k*k,idx,torch.clamp(idx*8,max=1),mid_share,
          sig(e,avg(e)),sig(e,prev(e,1)),prev(k,1),prev(k,4),
          global_keep,sig(avg(pm),avg(ps)),avg(k),sig(e,prev(e,4))]
    return torch.stack(torch.broadcast_tensors(*vals),dim=-1)
class Steady(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers=nn.Sequential(nn.Linear(16,12),nn.ReLU(),nn.Linear(12,2))
        nn.init.zeros_(self.layers[-1].bias)
        nn.init.normal_(self.layers[-1].weight,std=.02)
    def forward(self,m,f):
        correction=self.layers(f).transpose(-2,-1)
        k=source_masks(m)
        # Cap the restoration in voice-dominant bins and limit gain on preserved music.
        return (k*(1+correction)).clamp(0,1.24)
def baseline(m,strong=False):
    k=source_masks(m)
    return torch.stack((k[:,:,0]**(2.3 if strong else 1.45),k[:,:,1]**(1.7 if strong else 1)),2)
def loss(net,m,a,v,duck,bleed,guard=False):
    za,zv=spec(a),spec(v)
    f=inputs(m,za+zv)
    k=net(m,f)
    # These masks depend on the full mixture. Apply the identical frozen masks
    # to each stem to measure their contributions without re-estimating activity.
    ka=F.pad(k,(0,1),value=1)
    ya=render(ka*za)[:,12*H:76*H]
    yv=render(ka*zv)[:,12*H:76*H]
    a=a[:,12*H:76*H];v=v[:,12*H:76*H]
    win=lambda x:x.reshape(len(m),8,-1)
    energy=lambda x:win(x).square().mean(-1)
    avg=lambda x:x.mean(1,keepdim=True)
    aa=energy(a); vv=energy(v)
    total=aa+vv
    reg=avg(total)*.03+1.e-8
    scale=total+reg
    err=energy(ya+yv-a)/scale
    # Match the 186 ms accompaniment envelope, especially under active vocals.
    # The floor avoids driving the correction with inaudible material.
    ratio=(energy(ya)+reg)/(aa+reg)
    deficit=(-ratio.log()-.06).relu()
    active=(vv/(vv+.13*aa+reg))
    dips=deficit.square()*(.35+.65*active)
    dips=dips+.35*F.pad(torch.diff(ratio.log(),dim=1).square(),(1,0))
    leak=energy(yv)/scale
    distortion=energy(ya-a)/scale
    if guard:
        prev=F.pad(baseline(m),(0,1),value=1)
        old_voice=energy(render(zv*prev)[:,12*H:76*H])
        excess=((energy(yv)-old_voice)/(old_voice+.025*vv+.25*reg)).relu()
        # Penalise vocal breakthrough per phrase and give consecutive
        # gain changes extra weight, independent of the original beat.
        change=F.pad(torch.diff(ratio.log(),dim=1).square(),(1,0))
        return (err+.09*distortion+duck*(dips+change)+bleed*excess+.13*leak).mean()
    return (err+.12*distortion+duck*dips+bleed*leak).mean()
def bank(data):
    packed=[]
    for path in data:
        with np.load(path) as t:
            packed.append(np.concatenate([t['masks'].flatten(),t['a'].flatten(),t['v'].flatten()]))
    return torch.from_numpy(np.asarray(packed)).cuda()
def train(n,steps,mode):
    torch.manual_seed(481)
    rng=np.random.default_rng(481)
    songs=sorted(Path('stable').glob('train*.npz'))
    assert len(songs)>=n
    songs=songs[:n]
    order=rng.permutation(n)
    print('loading',n,'songs',flush=True)
    net=Steady().cuda()
    cfg={'natural':(.125,.32),'protect':(.34,.5),'dry':(.22,1.0),'clear':(.16,1.65),'anchor':(.32,3.2),'firm':(.07,2.75)}
    cfg.update(level=(.16,.065),even=(.26,.15),safe=(.09,.19))
    dip,leak=cfg[mode]
    lr=torch.tensor(.003,device='cuda')
    opt=torch.optim.AdamW(net.parameters(),lr=lr,fused=True,capturable=True)
    batch=5
    def step():
        opt.zero_grad(set_to_none=True)
        x=storage[torch.randint(len(storage),(batch,),device='cuda')].float()
        m,a,v=x.split((81*3072,80*2048,80*2048),1)
        cost=loss(net,m.reshape(batch,81,3,1024),a.reshape(batch,-1,2),v.reshape(batch,-1,2),dip,leak,mode in ('level','even','safe'))
        cost.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
        opt.step()
        return cost
    # Use one bank, with exact PCM and frozen outputs for each 80-hop passage.
    storage=bank([songs[i] for i in order])
    print('bank',storage.shape,flush=True)
    stream=torch.cuda.Stream()
    stream.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(stream):
        for _ in range(5):step()
        graph=torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph,stream=stream):cost=step()
    torch.cuda.current_stream().wait_stream(stream)
    t=time.monotonic()
    for i in range(steps):
        if i%10==0:lr.fill_(.00014+.0025*(1+math.cos(i*math.pi/steps)))
        graph.replay()
        if i in [40,300] or (i+1)%1000==0:
            print(mode,i+1,cost.item(),round(time.monotonic()-t,2),torch.cuda.max_memory_reserved()//(1024**2),flush=True)
            if not torch.isfinite(cost):raise ValueError('divergence')
    torch.save(net.state_dict(),Path('stable')/(mode+'.pt'))
if __name__=='__main__':
    for mode in sys.argv[3:]:
        train(int(sys.argv[1]),int(sys.argv[2]),mode)
        import gc
        gc.collect();torch.cuda.empty_cache()


