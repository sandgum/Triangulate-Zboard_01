"""Reference-stem transfer at fixed masks, plus direct waveform subtraction."""
import sys,csv
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from score import cases,audio
from steady import *
D=Path('stable')
FIELDS=['residual_db','vocal_db','lost_p90_db','median_loss_db','abrupt_p90_db','deep_pct','missing_db','vocal_active_windows']
def db(x):return 10*torch.log10(x.clamp_min(1e-10))
def measure(a,v,ya,yv):
    # 8-hop (186 ms at 44.1 kHz) windows with a two-hop stride.
    avg=lambda x:x.square().mean((1,2))
    def power(x):
        blocks=x[:,:x.shape[1]//2048*2048].reshape(len(x),-1,4096).square().mean(-1)
        return blocks.unfold(1,4,1).mean(-1)
    pa,pv=power(a),power(v)
    mask=(pa>pa.mean()*.05)&(pv>pv.mean()*.1)&(pv>pa*.02)
    active=mask[0]
    level=db(pa)-db(power(ya))
    lost=level[:,active]
    # Increase in backing attenuation since 4 strides (8 hops) earlier.
    transition=active[4:]&(pa[0,:-4]>pa.mean()*.05)
    jump=(level[:,4:]-level[:,:-4])[:,transition].relu()
    if lost.shape[1]==0 or jump.shape[1]==0:raise ValueError('No singing windows')
    return torch.stack((db(avg(ya+yv-a)/avg(a)),db(avg(yv)/avg(v)),torch.quantile(lost,.90,dim=1),
               torch.quantile(lost,.5,dim=1),torch.quantile(jump,.90,dim=1),
               (lost>3).float().mean(1)*100,db(avg(ya-a)/avg(a)),torch.ones_like(avg(yv))*active.sum()),1)
def evaluate(task,i,models):
    v,a=audio(task)
    m=torch.from_numpy(np.load(D/('mask%03d.npy'%i))).cuda().float()[None]
    scale=30000/32768/np.max(abs(a+v))
    v,a=[torch.from_numpy(x).cuda()[None]*float(scale) for x in (v,a)]
    parts=[]
    for start in range(0,a.shape[1],1024*H):
        l=max(0,start-8*H)
        r=min(a.shape[1],start+1025*H)
        av,vv=a[:,l:r],v[:,l:r]
        za,zv=spec(av),spec(vv)
        local=m[:,l//H:l//H+za.shape[1]]
        f=inputs(local,za+zv)
        masks=[baseline(local),baseline(local,True)]
        masks.extend(model(local,f) for model in models.values())
        k=F.pad(torch.cat(masks),(0,1),value=1)
        offset=start-l
        take=min(1024*H,r-start)
        parts.append(torch.stack([render(z*k)[:,offset:offset+take] for z in (za,zv)],0))
    ya,yv=torch.cat(parts,dim=2).unbind(0)
    return measure(a,v,ya,yv).cpu().numpy()
def summary(records):
    for k,rows in records.items():
        for g,index in [('teacher',range(100)),('genre',range(100,146)),('synth',[i for i,r in enumerate(rows) if r[0]=='Electronica']),('true44',[146])]:
            print(k,g,np.median(np.array([rows[i][3:-1] for i in index]),axis=0).round(2),flush=True)
@torch.no_grad()
def main(root,names,tag):
    models={}
    for name in names:
        model=Steady().cuda()
        model.load_state_dict(torch.load(D/(name+'.pt'),weights_only=True))
        models[name]=model.eval()
    records={k:[] for k in ['balanced','strong',*models]}
    for i,task in enumerate(cases(root)):
        metrics=evaluate(task,i,models)
        for name,data in zip(records,metrics):
            records[name].append([*task[:2],task[-1],*data])
        if i%25==0:print(i,flush=True)
    for name,rows in records.items():
        assert len(rows)==148
        with (D/(tag+'-'+name+'.csv')).open('w',newline='',encoding='utf8') as file:
            w=csv.writer(file); w.writerow(['group','track','rate',*FIELDS]);w.writerows(rows)
    summary(records)
if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[3:],sys.argv[2])
