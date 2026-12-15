"""Sweep selective thresholds and measure the matched baseline."""
from features import *
from hfnet import Treble
import csv
def getnet(name):
    m=Treble().eval()
    m.load_state_dict(torch.load(name+'.pt',map_location='cpu',weights_only=True))
    return m.cuda()
def ts(x,rate):
    w=torch.arange(1024,device=x.device)*rate/2048
    return ((w-3650)/1400).clamp(0,1)
def policy(pred,rate,scale,power):
    h=ts(pred,rate)
    cut=pred[0].permute(2,0,1).pow(power)*scale
    cut=F.pad(cut.repeat_interleave(24,dim=-1),(160,0))
    return F.pad(1-h*cut,(0,1),value=1)
def extra(net,rate,a,v,ya,yv):
    def hf(x):
        z=net.spec(x)[...,int(8000*2048/rate):int(16000*2048/rate)]
        return z.abs().square().mean((1,2,3))
    return torch.stack([bench.db(hf(yv)/hf(v)),bench.db(hf(ya)/hf(a)),bench.db(hf(ya+yv-a)/hf(a))],1)
def summarize(data):
    tags=list(data)
    groups={'teacher':np.arange(100),'genre':np.arange(100,146),'edm':[i for i,r in enumerate(data[tags[0]]) if r[0]=='Electronica'],'true44':[146],'true48':[147]}
    def get(t):return np.array([r[3:] for r in data[t]],float)
    base=get('Wide2')
    print('HF vocal change, p90 dip increase, jump increase, change in percent >3dB, 8k vocal change, 8k backing change')
    for t in tags:
        d=get(t)-base
        print(t,*[np.nanmedian(d[groups[g]],axis=0)[[10,5,6,7,12,13]].round(2).tolist() for g in ('teacher','genre','edm')],flush=True)
@torch.inference_mode()
def run(root,names):
    torch.set_num_threads(2)
    net=wide()
    models={n:getnet(n) for n in names}
    data={}
    t=time.monotonic()
    for i,item in enumerate(bench.items(work,root)):
        rate=item[3]
        v,a,zv,za=bench.prepare(net,*audio(item),rate,'cuda')
        prior=torch.from_numpy(np.load(work/'karaoke/stable'/('mask%03d.npy'%i))[:,0]).cuda().float()
        mask=combined(net,za+zv,rate,prior)
        f=feat(za,zv,prior,mask,rate)
        pred={k:m(f[None]) for k,m in models.items()}
        def choices():
            yield 'Wide2',mask
            for k,p in pred.items():
                for s,e in [(1.,1.),(1.,1.5),(1.,2.),(1.,2.5),(1.,3.),(.65,1.),(.85,1.5)]:
                    yield f'{k}-{s}-{e}',mask*policy(p,rate,s,e)
        for tag,y in choices():
            yv=net.synth(zv*y);ya=net.synth(za*y)
            vals=torch.cat([bench.measure(net,rate,v,a,yv,ya),extra(net,rate,a,v,ya,yv)],1)
            data.setdefault(tag,[]).append([item[0] if i>=100 else 'Big6x',item[1],rate,*vals[0].cpu().numpy()])
        if i%30==0:print(i,round(time.monotonic()-t,1),flush=True)
    out=Path('scores');out.mkdir(exist_ok=True)
    for name,rows in data.items():
        with (out/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(['group','track','rate',*bench.FIELDS,'v8','a8','res8']);w.writerows(rows)
    summarize(data)
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2:])
