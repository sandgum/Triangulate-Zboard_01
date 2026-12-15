"""Learn temporal full-band branches without restarting the stereo backbone."""
from pathlib import Path
import sys, time
import numpy as np
import torch
from torch import nn
from karaoke import H, DILATIONS, Karaoke, layer, up, sample

class Wide(Karaoke):
    def __init__(self):
        super().__init__()
        self.global_blocks=nn.ModuleList()
        for d in (1,2,4,8,1):
            block=nn.Sequential(layer(768,320,(1,1)),layer(320,320,(3,1),d=d),
                                nn.Conv2d(320,768,1,bias=False),nn.BatchNorm2d(768))
            nn.init.constant_(block[-1].weight,.025)
            self.global_blocks.append(block)
    def masks(self,x):
        a=self.enc1(x)
        b=self.enc2(a)
        z=self.enc3(b)
        for i,block in enumerate(self.blocks):
            full=z.permute(0,2,3,1).flatten(2).unsqueeze(2).permute(0,3,1,2)
            z=z+block(z)+up(self.global_blocks[i](full),16)
            if i==1:
                full=z.permute(0,2,3,1).flatten(2).unsqueeze(2).permute(0,3,1,2)
                z=z+up(self.expand(self.down(full)),16)
        c=up(self.dec1(z),2)
        d=up(self.dec2(torch.cat((c,b),1)),4)
        return up(self.out(torch.cat((d,a),1)),4).float().sigmoid()
def objective(model,v,a):
    y=model(v+a)[...,6*H:-6*H]
    a=a[...,7*H:-7*H]
    v=v[...,7*H:-7*H]
    r=y-a
    mean=lambda x:x.mean((1,2))
    power=mean(v.square()+a.square()).clamp_min(1e-8)
    grouped=lambda x:x.unflatten(-1,(-1,6*H)).mean((1,3))
    vocal=grouped(v*r).relu().square()/(grouped(v.square())+1e-8)
    dips=grouped(-a*r).relu().square()/(grouped(a.square())+1e-8)
    return ((mean(r.square())+.25*vocal.mean(1)+.3*dips.mean(1))/power+
            .12*mean(r.abs())/power.sqrt()).mean()
def build():
    return Wide().cuda().to(memory_format=torch.channels_last)
def train(k,steps=12000,batch=12):
    torch.manual_seed(19206)
    torch.backends.cudnn.allow_tf32=True
    model=build()
    model.load_state_dict(torch.load(k/'base16000.pt',weights_only=True),strict=False)
    print('parameters',sum(p.numel() for p in model.parameters()),flush=True)
    bank=torch.from_numpy(np.memmap(k/'train.f16',mode='c',dtype='f2').reshape(-1,4,144*H)).cuda()
    lr=torch.tensor(.0002,device='cuda')
    lr2=torch.tensor(.0002,device='cuda')
    base=[p for n,p in model.named_parameters() if not n.startswith('global_blocks')]
    opt=torch.optim.AdamW([{'params':base,'lr':lr},{'params':model.global_blocks.parameters(),'lr':lr2}],
                           fused=True,capturable=True)
    def step():
        opt.zero_grad(set_to_none=True)
        loss=objective(model,*sample(bank,batch))
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
        opt.step()
        return loss
    stream=torch.cuda.Stream()
    stream.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(stream):
        for i in range(6):step()
        g=torch.cuda.CUDAGraph()
        with torch.cuda.graph(g,stream=stream): loss=step()
    torch.cuda.current_stream().wait_stream(stream)
    start=time.monotonic()
    for i in range(1,steps+1):
        if i%10==1:
            scale=.5+.5*np.cos(i*np.pi/steps)
            lr.fill_(.00005+.00047*scale)
            lr2.fill_(.00009+.00145*scale)
        g.replay()
        if i in (100,500) or i%1000==0 or i==steps:
            print(i,loss.item(),round(time.monotonic()-start,1),flush=True)
            if not torch.isfinite(loss):raise ValueError('divergence')
            if i%3000==0 or i==steps:torch.save(model.state_dict(),f'wide{i}.pt')
if __name__=='__main__':train(Path(sys.argv[1]),*map(int,sys.argv[2:]))
