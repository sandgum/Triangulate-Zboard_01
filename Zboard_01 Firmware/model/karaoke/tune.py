"""Adapt to stereo singing and tune the residual/bleed trade-off on training tracks only."""
import sys, time
from pathlib import Path
import torch,numpy as np
from karaoke import H, build, loss_fn, sample
def mix(bank,batch):
    v,a=sample(bank,batch)
    rand=lambda:torch.rand(batch,1,device='cuda')
    # Vary stereo spread with short delayed reflections, panning and wider doubles.
    m,s=v.unbind(1)
    width=rand()
    extra=torch.roll(m,317,-1)*(rand()-.5)+torch.roll(m,1613,-1)*(rand()-.5)
    s=torch.where(width<.48,s*(.7+rand()*1.5)+extra+(rand()-.5)*m*.26,s)
    m=torch.where((width<.18),m+torch.roll(m,449,-1)*.35,m)
    v=torch.stack((m,s),1)
    a=torch.stack((a[:,0],a[:,1]*torch.where(rand()<.35,.2+1.6*rand(),1)),1)
    return v,a
def tune(path,steps,tag,weight):
    torch.manual_seed(5302)
    net=build()
    net.load_state_dict(torch.load(path,weights_only=True))
    bank=torch.from_numpy(np.memmap('train.f16',mode='c',dtype='f2').reshape(-1,4,144*H)).cuda()
    lr=torch.tensor(.00025,device='cuda')
    opt=torch.optim.AdamW(net.parameters(),lr=lr,fused=True,capturable=True)
    def step():
        opt.zero_grad(set_to_none=True)
        loss=loss_fn(net,*mix(bank,12),weight)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
        opt.step()
        return loss
    s=torch.cuda.Stream()
    s.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(s):
        for i in range(6):step()
        graph=torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph,stream=s):loss=step()
    torch.cuda.current_stream().wait_stream(s)
    t=time.monotonic()
    for i in range(1,steps+1):
        if i%10==1:lr.fill_(.000045+.00032*(1+np.cos(i*np.pi/steps)))
        graph.replay()
        if i%1000==0 or i==steps:
            print(i,loss.item(),round(time.monotonic()-t,1),flush=True)
            if not torch.isfinite(loss):raise ValueError('divergence')
            if i%3000==0 or i==steps:torch.save(net.state_dict(),tag+str(i)+'.pt')
if __name__=='__main__':tune(sys.argv[1],int(sys.argv[2]),sys.argv[3],float(sys.argv[4]))
