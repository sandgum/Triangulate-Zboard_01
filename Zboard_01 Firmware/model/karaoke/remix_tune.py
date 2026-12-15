"""Adapt to layered stereo singers and independently mixed tracks."""
import torch,sys,numpy as np
import tune
def mix(bank,batch):
    v,a=tune.sample(bank,batch)
    rand=lambda:torch.rand(batch,1,device='cuda')
    # Independent left/right doubles from different passages of the same singer.
    m,s=v.unbind(1)
    double=torch.roll(m,7919,-1)*(.2+.6*rand())
    other=torch.roll(m,-12401,-1)*(.2+.6*rand())
    style=rand()
    stereo=(style<.40).float()
    m2=m+(double+other)*stereo*.6
    s2=s+(double-other)*stereo*.6
    s2=torch.where((style>.4)&(style<.58),s*1.5+torch.roll(m,197,-1)*rand()*.6,s2)
    v=torch.stack((m2,s2),1)
    a=torch.where(rand()[:,:,None]<.54,torch.roll(a,2,0),a)
    target=2.**(rand()[:,:,None]*2.-1.7)
    balance=a.square().mean((1,2),keepdim=True).sqrt()/(v.square().mean((1,2),keepdim=True).sqrt()+1e-6)
    v=v*torch.where(rand()[:,:,None]<.7,(balance*target).clamp(.2,5),1.)
    return v,a
if __name__=='__main__':
    tune.mix=mix
    tune.tune('base16000.pt',12000,'doubles',.38)
