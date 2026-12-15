"""Train a compact conditional spectral generator using the expectation over noise phases."""
from signals import *
from hfnet import Treble
from torch import nn
class Fill(Treble):
    def __init__(self):
        super().__init__()
        self.out=nn.Conv2d(16,4,1)
        nn.init.constant_(self.out.bias,-1.8)
    def forward(self,x):
        g=super().forward(x)
        return torch.stack((1.2*g[...,0],.90*g[...,1],.48*g[...,2],.88*g[...,3]),-1)
def loss(net,x,dip,guard):
    with torch.autocast('cuda',dtype=torch.float16):g=net(x[...,:20].float())
    c,t,e,r=g[:,16:].unbind(-1)
    st=x[:,16:,:,20:].float()
    def energy(terms):
        y,yc,yt,be,cc,tt,ee,rr,ct=terms.unbind(-1)
        extra=cc*c*c+tt*t*t+ee*e*e+rr*r*r+2*c*t*ct
        return y,y+extra+2*(yc*c+yt*t+be*e),extra
    a0,a,ea=energy(st[...,:9])
    v0,v,ev=energy(st[...,9:18])
    dc,dt,de,clean=st[...,18:].unbind(-1)
    norm=(clean+v0+.09)
    # Delta in squared reconstruction error plus explicit cost for adding voice.
    delta=((2*(dc*c+dt*t+de*e)+ea+ev)/norm).mean()
    leak=((v-v0+.20*ev)/(norm+.15)).mean()
    def block(z):
        return z.unflatten(1,(-1,4)).unflatten(-1,(-1,4)).mean((2,4))
    den=block(clean)+.04
    gain=((block(a).clamp_min(0)+.04)/den).sqrt()
    err=((1-gain).square()*(den/(den+.1))).mean()
    variation=(gain[:,1:]-gain[:,:-1]).square().mean()
    # Predict the conditional residual variance as well as the complex mean.
    noise=(st[...,7]*r.square())
    missing=(clean-(a-noise)).relu()
    texture=((torch.sqrt(noise+.002)-torch.sqrt(missing+.002)).square()/norm).mean()
    if guard:
        # Emphasise the risk of resynthesising even faint singing. Compensate
        # backing dips with short texture and stereo detail instead.
        leak=((v-v0).relu()/(v0+.04*clean+.04)).mean()+.25*(ev/norm).mean()
        objective=delta+1.8*leak+dip*(err+.7*variation+.44*texture)
    else:objective=delta+1.45*leak+dip*(err+.32*variation+.09*texture)
    return objective,torch.stack([delta,leak,err,variation,texture]).detach()
def train(name,dip,epochs):
    torch.set_num_threads(2)
    torch.manual_seed(825)
    net=Fill().cuda().to(memory_format=torch.channels_last)
    print('trainable',sum(p.numel() for p in net.parameters()),flush=True)
    while not Path('cache/complete.json').exists():time.sleep(4)
    files=sorted(Path('cache').glob('shard*.npy'))
    count=1443*8
    bank=torch.empty(count,96,64,42,device='cuda',dtype=torch.float16)
    i=0
    for path in files:
        data=torch.from_numpy(np.load(path))
        bank[i:i+len(data)].copy_(data);i+=len(data)
    assert i==count
    b=24
    batch=torch.zeros_like(bank[:b])
    lr=torch.tensor(.0008,device='cuda')
    opt=torch.optim.AdamW(net.parameters(),lr=lr,fused=True,capturable=True)
    def step():
        opt.zero_grad(set_to_none=True)
        val,metrics=loss(net,batch,dip,name.startswith('guard'))
        val.backward()
        norm=torch.nn.utils.clip_grad_norm_(net.parameters(),.5)
        opt.step()
        return torch.cat([val.detach().view(1),metrics,norm.view(1)])
    batch.copy_(bank[::481][:b])
    stream=torch.cuda.Stream()
    stream.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(stream):
        for _ in range(4):step()
        graph=torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph,stream=stream):stats=step()
    torch.cuda.current_stream().wait_stream(stream)
    start=time.monotonic()
    for ep in range(epochs):
        rows=torch.randperm(count,device='cuda').view(-1,b)
        logs=[]
        for j,row in enumerate(rows):
            if j%8==0:lr.fill_(.00008+.001*(1+math.cos(math.pi*(ep+j/len(rows))/epochs)))
            batch.copy_(bank[row]);graph.replay()
            logs.append(stats.clone())
        vec=torch.stack(logs).mean(0).cpu()
        if not torch.isfinite(vec).all():raise ValueError('unstable fit')
        print(name,ep+1,round(time.monotonic()-start,1),np.round(vec.numpy(),6),flush=True)
        torch.save(net.state_dict(),f'{name}{ep+1}.pt')
if __name__=='__main__':train(sys.argv[1],float(sys.argv[2]),int(sys.argv[3]))
