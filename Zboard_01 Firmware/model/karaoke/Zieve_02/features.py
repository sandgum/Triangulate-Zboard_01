"""Frozen Wide 2 and a high-frequency-only feature bank."""
import os,sys,json,time,math
from pathlib import Path
import numpy as np,torch
import torch.nn.functional as F
here=Path(__file__).resolve().parent
work=here.parent
old=work/'teacher2'
code=work/'library/automation/model'
sys.path[1:1]=[str(old),str(code)]
import benchmark as bench,pack
from karaoke import ms,H
from relabel import mix,ledger,done
N=36
D=20
def legacy():
    sys.path.insert(0,str(code))
    import refine,train
    sys.path.pop(0)
    train.set_resolution(2)
    out=code.parent/'final'
    model=refine.Refined(refine.restore(out,'full_mix')).cuda()
    model.correct.load_state_dict(torch.load(out/'full_mix.correction.pt',weights_only=True))
    model.eval()
    widths=torch.as_tensor(train.WIDTH,device='cuda')
    bins=torch.as_tensor(train.BINS,device='cuda')
    ids=torch.repeat_interleave(torch.arange(384,device='cuda'),widths)
    def prior(z,rate):
        # Causal exponential history with finite block convolution in double
        # precision for near-silent intervals.
        power=z[0].abs().square()
        sums=torch.zeros(2,power.shape[1],384,device='cuda')
        sums.scatter_add_(2,ids[None,None,:].expand_as(power),power)
        m,s=sums/widths
        p=m+s
        avg=lambda x:x.mean(1,keepdim=True)
        def smooth(x,r):
            n=len(p)
            t=torch.arange(n,device='cuda',dtype=torch.float64)
            filt=(1-r)*r**t
            return torch.fft.irfft(torch.fft.rfft(x.double(),n=2*n,dim=0)*torch.fft.rfft(filt,n=2*n)[:,None],n=2*n,dim=0)[:n].float().clamp_min_(0)
        fm,fs=smooth(torch.cat([m,s],1),.84**2).chunk(2,1)
        short=fm+fs
        long=smooth(p,.985**2)
        logp=lambda x:((x+1e-12).contiguous().view(torch.int32)-(127<<23))/8388608.
        rel=lambda x,y:((logp(x)-logp(y))*.125).clamp(-2,2)
        prev=F.pad(p[:-1],(0,0,1,0))
        nb=F.pad(p[None],(3,3),mode='replicate')[0]
        near=nb[:,2:-4]+nb[:,4:-2];wide=nb[:,:-6]+nb[:,6:]
        hz=(bins+(widths-1)*.5)*rate/2048
        k=torch.arange(384,device='cuda')
        cols=[(hz/1000).clamp_max(2),hz/12000,(hz/250).clamp_max(2),
              rel(m,s),rel(fm,fs),rel(avg(m),avg(s)),rel(p,avg(p)),rel(p,prev),
              rel(p,short),rel(short,long),rel(p,near*.5),rel(p,wide*.5),rel(p,p[:,k//2]),
              rel(p,p[:,(k*2).clamp_max(383)]),rel(avg(p),avg(short)),
              rel(avg(p[:,:10]),avg(p)),rel(avg(p[:,192:]),avg(p)),rel(avg(p[:,12:128]),avg(p)),rel(avg(p),avg(long)),
              rel(p,(near+wide)*.25+avg(p)*.1)]
        for l,r in [(0,10),(10,64),(64,192),(192,384)]:cols.append(rel(avg(p[:,l:r]),avg(short[:,l:r])))
        for l,r in [(10,64),(64,192),(192,384)]:cols.append(rel(avg(m[:,l:r]),avg(s[:,l:r])))
        flux=(p-prev).relu()
        cols.extend([rel(avg(flux),avg(p)),rel(avg(flux[:,192:]),avg(p[:,192:])),
                     rel(avg(p[:,:6]),avg(p[:,6:20])),rel(avg(p[:,6:20]),avg(p[:,20:64])),rel(p,avg(p[:,6:20]))])
        xx=F.pad(torch.stack(torch.broadcast_tensors(*cols),-1),(0,0,0,0,13,13))
        y=torch.cat([model(xx[None,i:i+538])[0] for i in range(0,len(p),512)])
        return (1-y[:,ids[:1024]]).clamp(0,1)
    return prior
def groups(x):
    return x[...,160:1024].unflatten(-1,(36,24))
def feat(za,zv,prior,mask,rate):
    z=za+zv
    pm,ps=z[0,:,:,:1024].abs().square()
    mid,side=mask[0,:,:,:1024]
    p=pm+ps
    eps=1.e-8
    avg=lambda x:x.mean(-1,keepdim=True)
    g=lambda x:groups(x).mean(-1)
    log=lambda x,y:((x+eps).log2()-(y+eps).log2()).mul(.125).clamp(-2,2)
    ratio=lambda x,y:x/(y+eps)
    b=g(p);m=g(pm);s=g(ps)
    cross=g((z[0,0]*z[0,1].conj()).real)
    geom=g(p.sqrt()).square()
    after=g(pm*mid.square()+ps*side.square())
    def nxt(x,d):return F.pad(x[d:],(0,0,0,d))
    low=lambda x:avg(x[:,12:160])
    voice=ratio(low(pm*(1-mid).square()),low(p))
    future=ratio(low(pm*(1-prior).square()),low(p))
    f=(torch.arange(N,device=p.device)*24+171.5)*rate/2048
    a=[f/12000,log(b,avg(p)),ratio(m,b),ratio(cross,b),ratio(geom,b),
       ratio(g(pm*mid),m),ratio(g(ps*side),s),g(mid),g(side),g(prior),
       nxt(g(prior),2),nxt(g(prior),6),log(after,avg(p)),ratio(after,b),
       voice,nxt(future,4),ratio(avg(pm[:,160:]),avg(p[:,160:])),
       ratio(avg((pm*mid.square()+ps*side.square())[:,160:]),avg(p[:,160:])),
       log(avg(p[:,160:]),avg(p)),log(b,avg(p[:,160:]))]
    return torch.stack(torch.broadcast_tensors(*a),-1)
def target(za,zv,mask,rate):
    # Store energy of each source that survived Wide 2. The loss uses both
    # stereo components and scales the extra attenuation through the crossover.
    ma=mask[0]
    remaining_v=(zv[0]*ma).abs().square()
    remaining_a=(za[0]*ma).abs().square()
    clean=za[0].abs().square().sum(0)
    freq=(torch.arange(N,device=za.device)*24+171.5)*rate/2048
    h=((freq-3650)/1400).clamp(0,1)
    val=torch.cat((remaining_v,remaining_a,clean[None]),0)
    val=groups(val).sum(-1).permute(1,2,0)
    val=(val/(val.mean()+1.e-9)).clamp_max(32000)
    return torch.cat([val,h[None,:,None].expand(len(val),-1,1)],-1)
def wide():
    return pack.load(str(old/'refit3'),True).cuda().to(memory_format=torch.channels_last)
def combined(net,z,rate,prior):
    raw=bench.predict(net,net.features(z))
    return bench.mask_profile(prior[None],raw,rate,(.53,1.64,.86,1.27,1.,1.))
def audio(task):
    if task[0]=='HTDemucs':
        v=np.load(old/'dev'/(task[1]+'.npy'))
        with np.load(task[2]) as d:a=d['mix'].astype('f')-v
        return v,a
    return bench.get(task)
@torch.inference_mode()
def check(root):
    net=wide();fn=legacy()
    for i in (0,100,147):
        item=bench.items(work,root)[i]
        v,a,zv,za=bench.prepare(net,*audio(item),item[-1],'cuda')
        if i==147:zv,za=zv[:,:,:1600],za[:,:,:1600]
        p=fn(za+zv,item[-1])
        expected=torch.from_numpy(np.load(work/'karaoke/stable'/('mask%03d.npy'%i))[:len(p),0]).cuda()
        mask=combined(net,za+zv,item[-1],p)
        f=feat(za,zv,p,mask,item[-1])
        print(i,'prior err',float((expected[20:-20]-p[20:-20]).abs().mean()),'features',f.shape,'finite',bool(torch.isfinite(f).all()),flush=True)
if __name__=='__main__':check(Path(sys.argv[1]))
