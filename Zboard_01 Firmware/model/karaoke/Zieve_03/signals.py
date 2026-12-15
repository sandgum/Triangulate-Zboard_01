"""Zieve_03 experiment. Frozen Zieve_02 Full, then a conditional spectral synthesizer."""
import sys
from pathlib import Path
rootdir=Path(__file__).resolve().parent
hf=rootdir.parent/'highs'
sys.path.insert(1,str(hf))
from guard import *
from cache_hf import load_song
def backbone():
    net=wide()
    treble=getnet(str(hf/'pitch2'))
    anchor=legacy()
    def process(z,rate,prior=None):
        if prior is None:prior=anchor(z,rate)
        mask=combined(net,z,rate,prior)
        x=feat(z,torch.zeros_like(z),prior,mask,rate)
        return mask*guarded(treble(x[None]),z,rate,1.5,3)
    return net,process

def g(x):return x[...,:1024].unflatten(-1,(64,16)).mean(-1)
def norm2(x):return x.real.square()+x.imag.square()
def prev(x,d=1):return F.pad(x[:-d],(0,0,d,0))
def dot(x,y):return g((x*y.conj()).real)
def synthesis(z,mask,rate):
    mid,side=z[0,:,:,:1024]
    m,s=mask[0,:,:,:1024]
    y=mid*m; b=side*s
    pm,pb=norm2(y),norm2(b)
    eps=1.e-8
    # Predict the missing centre from the running complex mid/side transfer.
    # Use only already processed samples in all synthesis paths.
    c=y*b.conj()
    hist=lambda q:prev(q)+.75*prev(q,2)+.5*prev(q,3)+.25*prev(q,4)
    transfer=hist(c)/(hist(pb)+eps)
    transfer=transfer*(1.6/transfer.abs().clamp_min(1.6))
    # Extrapolate the phase increment of surviving partials by one hop.
    y1,y2=prev(y),prev(y,2)
    osc=(y1*y2.conj())/torch.maximum(prev(pm),prev(pm,2)).clamp_min(eps)
    k=torch.arange(1024,device=y.device)
    f=k*rate/2048
    width=(f/400).clamp(0,1)
    hole=(1-m)*width
    # Cap extrapolation on note endings. No dry complex bins are added.
    limit=((norm2(mid)+pb)/(prev(pm)+eps)).clamp(0,1).sqrt()
    stereo=hole*transfer
    tone=hole*osc*limit
    edge=hole*(.5+.5*s)
    diffuse=hole*((f-2500)/1800).clamp(0,1)
    total=pm+pb
    mix=norm2(mid)+norm2(side)
    after=g(total)
    before=g(mix)
    avg=lambda x:x.mean(1,keepdim=True)
    rel=lambda x,y:((x+eps).log2()-(y+eps).log2()).mul(.125).clamp(-2,2)
    frac=lambda x,y:x/(y+eps)
    bg=avg(after);avg0=avg(before)
    low=avg(after[:,:12]); hi=avg(after[:,12:])
    vals=[g(f)/12000,rel(after,bg),rel(before,avg0),frac(after,before),
          g(m),g(s),frac(g(pm),after),frac(g(norm2(mid)),before),
          frac(g(c.real),after),frac(g(c.imag),after),frac(g(total.sqrt()).square(),after),
          frac(g(norm2(stereo*b)),after),frac(g(norm2(tone*y1)),after),
          g(osc.abs()),g(transfer.abs()),rel(after,g(prev(total))),
          frac(bg,avg0),rel(hi,bg),rel(low,bg),frac(avg(g(pb)),bg)]
    inp=torch.stack(torch.broadcast_tensors(*vals),-1)
    return inp,(stereo,tone,edge,diffuse)
def sources(z,mask,operators):
    # Hold every coefficient fixed under the mixture, including the phase
    # estimates. The resulting synthesis is linear in the two donor signals.
    y,b=(z*mask)[0,:,:,:1024]
    c,o,e,r=operators
    return y,b,c*b,o*prev(y),e*b,r*b
def statistics(za,zv,mask,op):
    # Analytic frame-wise moments for stochastic training. The independent
    # complex excitation has zero mean and unit variance.
    def pack(z):
        y,b,c,t,e,r=sources(z,mask,op)
        return [dot(y,y)+dot(b,b),dot(y,c),dot(y,t),dot(b,e),
            dot(c,c),dot(t,t),dot(e,e),dot(r,r),dot(c,t)]
    a=pack(za);v=pack(zv)
    y,b,c,t,e,r=sources(za+zv,mask,op)
    m,s=za[0,:,:,:1024]
    diff=[dot(y-m,c),dot(y-m,t),dot(b-s,e)]
    clean=dot(m,m)+dot(s,s)
    q=torch.stack(a+v+diff+[clean],-1)
    # Scale each band by its own average energy, retaining a silence floor.
    scale=(clean+a[0]+v[0]).mean(0,keepdim=True)
    return (q/(scale+.0001*scale.mean()+1.e-8)[...,None]).clamp(-1.e4,1.e4)
def excitation(y):
    # Deterministic, repeatable random quadrature phases for successive bins.
    index=torch.arange(y.numel(),device=y.device,dtype=torch.int64).reshape_as(y)+1
    x=(index*2654435761)&0xffffffff
    x=((x^(x>>16))*2246822519)&0xffffffff
    idx=(x^(x>>13))&3
    return torch.tensor([1.,-1.,1.j,-1.j],device=y.device,dtype=torch.complex64)[idx]
def render(z,mask,op,gains):
    y,b,c,t,e,r=sources(z,mask,op)
    w=gains.repeat_interleave(16,dim=1)
    mid=y+w[...,0]*c+w[...,1]*t+w[...,3]*r*excitation(r)
    side=b+w[...,2]*e
    return torch.cat([torch.stack([mid,side],0)[None],z[...,1024:]],-1)
