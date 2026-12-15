"""Stereo karaoke student. Shapes inside the convolutional backbone are N,C,time,frequency."""
import time,sys
from pathlib import Path
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
H=1024
DILATIONS=(1,2,4,8,1)
FUTURE=sum(DILATIONS)+2+1+1 # enc2, enc3, dec1, dec2
def layer(cin,cout,k,s=1,d=1):
    return nn.Sequential(nn.Conv2d(cin,cout,k,(1,s),(d*(k[0]//2),(k[1]-s)//2),dilation=(d,1),bias=False),
                         nn.BatchNorm2d(cout),nn.ReLU())
def up(x,n):
    b,c,t,f=x.shape
    return x.permute(0,2,3,1).reshape(b,t,n*f,c//n).permute(0,3,1,2)
class Karaoke(nn.Module):
    def __init__(self):
        super().__init__()
        self.enc1=layer(8,24,(1,8),4)
        self.enc2=layer(24,32,(3,8),4)
        self.enc3=layer(32,48,(3,4),2)
        self.blocks=nn.ModuleList(layer(48,48,(3,3),1,d) for d in DILATIONS)
        self.down=layer(768,64,(1,1))
        self.expand=layer(64,768,(1,1))
        self.dec1=layer(48,64,(3,3))
        self.dec2=layer(64,96,(3,3))
        self.out=nn.Conv2d(48,8,(1,3),padding=(0,1))
        self.register_buffer('window',torch.sin((torch.arange(2048)+.5)*(np.pi/2048)))
        self.register_buffer('freq',torch.linspace(-1,1,512))
        self.register_buffer('idx',torch.tensor(np.repeat(np.arange(512),[1]*256+[2]*128+[4]*128)).long())
    def masks(self,x):
        a=self.enc1(x)
        b=self.enc2(a)
        z=self.enc3(b)
        for i,block in enumerate(self.blocks):
            z=z+block(z)
            if i==1:
                full=z.permute(0,2,3,1).flatten(2).unsqueeze(2).permute(0,3,1,2)
                z=z+up(self.expand(self.down(full)),16)
        c=up(self.dec1(z),2)
        d=up(self.dec2(torch.cat((c,b),1)),4)
        return up(self.out(torch.cat((d,a),1)),4).float().sigmoid()
    def features(self,z):
        p=z.real.square()+z.imag.square()
        p=torch.cat([p[...,:256],p[...,256:512].unflatten(-1,(-1,2)).mean(-1),
                     p[...,512:1024].unflatten(-1,(-1,4)).mean(-1)],-1)
        m,s=p.unbind(1)
        total=m+s
        avg=total.mean(-1,keepdim=True)+1e-7
        lm,ls,lt=((v/avg+1e-7).log2()*.125 for v in (m,s,total))
        return torch.stack([lm,ls,lt,lm-ls,m/(total+1e-7),lt.clamp(-.4,.6),
                         self.freq.expand_as(lt),avg.log2().expand_as(lt)*.125],-1).permute(0,3,1,2)
    def spec(self,x):
        return torch.fft.rfft(x.unfold(-1,2048,H)*self.window)
    def synth(self,z):
        f=torch.fft.irfft(z)*self.window
        return (f[...,:-1,H:]+f[...,1:,:H]).flatten(-2)
    def forward(self,x):
        z=self.spec(x)
        with torch.autocast('cuda',dtype=torch.float16):
            keep=self.masks(self.features(z))
        keep=F.pad(keep.index_select(-1,self.idx),(0,1),value=1)
        return self.synth(keep*z)
    @torch.no_grad()
    def separate(self,x):
        return self(F.pad(x,(H,H+(-x.shape[-1])%H)))[...,:x.shape[-1]]
def ms(x):
    return torch.stack(((x[:,0]+x[:,1])*.5,(x[:,0]-x[:,1])*.5),1)
def loss_fn(net,v,a,penalty):
    y=net(v+a)
    cut=7*H
    y=y[...,cut-H:-cut+H]
    v=v[...,cut:-cut]
    a=a[...,cut:-cut]
    residual=y-a
    # Compare both channels at matched gain. Normalise by fixed input energy,
    # never by the output, so silencing the music incurs its full error.
    mean=lambda x:x.mean((1,2))
    power=mean(v.square()+a.square()).clamp_min(1e-8)
    err=mean(residual.square())/power
    # Short-time projection of the residual onto the reference vocal.
    vv=v.unflatten(-1,(-1,2*H))
    cross=(residual.unflatten(-1,(-1,2*H))*vv).mean((1,3)).relu()
    leak=(cross.square()/(vv.square().mean((1,3))+1e-8)).mean(1)/power
    detail=mean(residual.abs())/power.sqrt()
    return (err+.12*detail+penalty*leak).mean()
def sample(bank,batch):
    i=torch.randint(len(bank),(batch,),device='cuda')
    offset=torch.randint(0,144-80+1,(batch,),device='cuda')*H
    # Gather contiguous blocks without materialising all 144 hops.
    x=bank[i[:,None,None],torch.arange(4,device='cuda')[None,:,None],
           offset[:,None,None]+torch.arange(80*H,device='cuda')].float()
    v,a=ms(x[:,:2]),ms(x[:,2:])
    rand=lambda:torch.rand(batch,1,1,device='cuda')
    a=torch.where(rand()<.20,torch.roll(a,1,0),a)
    gain=2**(rand()*3-1.5)
    return v*gain*(rand()>.06),a
def build():
    return Karaoke().cuda().to(memory_format=torch.channels_last)
def train(out,steps=16000,batch=12):
    torch.manual_seed(2109)
    torch.backends.cudnn.allow_tf32=True
    net=build()
    print('parameters',sum(p.numel() for p in net.parameters()),flush=True)
    data=np.memmap(out/'train.f16',mode='c',dtype='f2').reshape(-1,4,144*H)
    bank=torch.from_numpy(data).cuda()
    lr=torch.tensor(.001,device='cuda')
    penalty=torch.tensor(.12,device='cuda')
    opt=torch.optim.AdamW(net.parameters(),lr=lr,fused=True,capturable=True)
    def step():
        opt.zero_grad(set_to_none=True)
        loss=loss_fn(net,*sample(bank,batch),penalty)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
        opt.step()
        return loss
    stream=torch.cuda.Stream()
    stream.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(stream):
        for i in range(6): loss=step()
    torch.cuda.current_stream().wait_stream(stream)
    print('warmup',loss.item(),flush=True)
    graph=torch.cuda.CUDAGraph()
    with torch.cuda.graph(graph): loss=step()
    t=time.monotonic()
    for i in range(1,steps+1):
        if i%10==1:lr.fill_(.00012+.00115*(1+np.cos(i*np.pi/steps)))
        graph.replay()
        if i in (100,500) or i%1000==0 or i==steps:
            print(i,round(loss.item(),6),round(time.monotonic()-t,1),'s',flush=True)
            if not torch.isfinite(loss): raise ValueError('divergence')
            if i%4000==0 or i==steps:torch.save(net.state_dict(),out/f'base{i}.pt')
if __name__=='__main__':train(Path('.'),*map(int,sys.argv[1:]))
