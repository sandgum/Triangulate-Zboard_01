"""Score the complete INT8 path. Measure backing and voice under the SAME mixture mask."""
import csv,json,sys,os,time
from pathlib import Path
import numpy as np, torch
from torch.nn import functional as F
from karaoke import ms,H
from score import cases,audio
from pack import load
# Low-band student fraction & exponent, treble student fraction & exponent,
# side treble exponent. 3-5 kHz ramp avoids a hard crossover.
PROFILES={
 'original':(.35,1.45,.35,1.45,1.),
 'soft':(.35,1.45,.62,1.08,.95),
 'even':(.40,1.56,.75,1.12,.96),
 'clear':(.32,1.70,.72,1.,1.),
 'guard':(.35,1.85,.77,.90,.92),
 'firm':(.34,1.85,.65,1.23,1.02),
 'blend':(.56,1.52,.82,1.07,.95),
 'body':(.55,1.78,.78,1.18,1.04),
 'smooth':(.40,1.68,.9,.82,.88),
 'sharp':(.31,1.96,.74,1.30,1.04),
 'solo':(1.,1.5,1.,1.,1.)
}
FIELDS=['residual','voice','loss90','jump90','dip_pct','high90','highjump90','highdip_pct','high50','lost_high','voice_high','windows']
def items(work,root):
    here=Path.cwd()
    os.chdir(work/'karaoke')
    records=[(g,n,f.resolve(),rate) for g,n,f,rate in cases(root)]
    os.chdir(here)
    assert len(records)==148
    return records
def get(task):
    g,n,f,rate=task
    if g=='HTDemucs':
        v=np.load(Path('dev')/(n+'.npy'))
        with np.load(f) as d:a=d['mix'].astype('f')-v
    else:v,a=audio(task)
    return v,a
def mask_profile(prior,z,rate,params):
    low,exp,high,power,side=params[:5]
    f=torch.arange(1024,device=z.device)*rate/2048
    w=((f-3000)/2000).clamp(0,1)
    st=low+(high-low)*w
    m=((1-st)*prior+st*z[:,0]).clamp(0,1).pow(exp+(power-exp)*w)
    if len(params)>5:m=m*(1-params[5]*w*(1-m).square())
    s=z[:,1].clamp(0,1).pow(1+(side-1)*w)
    return F.pad(torch.stack([m,s],1),(0,1),value=1)
def db(x):return 10*torch.log10(x.clamp_min(1.e-12))
def pool(p):return p.unfold(-1,8,2).mean(-1)
def signal(x):
    return pool(x.unflatten(-1,(-1,H)).square().mean((1,3)))
def high(model,x,rate):
    z=model.spec(F.pad(x,(H,0)))[...,int(np.ceil(4000*2048/rate)):int(np.ceil(15000*2048/rate))]
    return pool((z.real.square()+z.imag.square()).sum((1,3)))
def drops(ref,res,active):
    loss=db(ref)-db(res)
    valid=active&(ref>ref.mean()*.03)
    now=loss[:,valid[0]]
    # Only compare with a previous non-silent backing window.
    trans=(valid[:,4:]&(ref[:,:-4]>ref.mean()*.03))[0]
    jump=(loss[:,4:]-loss[:,:-4])[:,trans].relu()
    q=lambda x,p:torch.quantile(x,p,dim=1) if x.shape[1] else torch.full((len(res),),float('nan'),device=res.device)
    return q(now,.9),q(jump,.9),(now>3).float().mean(1)*100,q(now,.5),valid.sum().expand(len(res))
def measure(net,rate,v,a,yv,ya):
    avg=lambda x:x.square().mean((1,2))
    pa,pv=signal(a),signal(v)
    active=(pv>pv.mean()*.1)&(pv>pa*.02)&(pa>pa.mean()*.05)
    harm=drops(pa,signal(ya),active)
    ha,hv=high(net,a,rate),high(net,v,rate)
    hy=high(net,ya,rate)
    hh=drops(ha,hy,active)
    return torch.stack([db(avg(ya+yv-a)/avg(a)),db(avg(yv)/avg(v)),*harm[:3],*hh[:4],
        db(high(net,ya-a,rate).mean(-1)/ha.mean()),db(high(net,yv,rate).mean(-1)/hv.mean()),hh[-1]],1)
def prepare(net,v,a,rate,device):
    scale=30000/32768/np.max(abs(a+v))
    def data(x):
        z=ms(torch.from_numpy(x.T.copy()[None]).to(device)*float(scale))
        return F.pad(z,(0,(-len(x))%H))
    v,a=data(v),data(a)
    za,zv=(net.spec(F.pad(t,(H,H))) for t in (a,v))
    return v,a,zv,za
def predict(net,features):
    seq=[]
    for i in range(0,features.shape[2],1024):
        pred=net.masks(features[:,:,max(0,i-24):i+1048])
        seq.append(pred[:,:,min(i,24):min(i,24)+1024])
    return torch.cat(seq,2).index_select(-1,net.idx)
def summary(rows):
    groups=[('teacher',range(100)),('genres',range(100,146)),('synth',[i for i,r in enumerate(rows) if r[0]=='Electronica']),('true44',[146]),('true48',[147])]
    return {key:np.nanmedian(np.array([rows[i][3:] for i in idx],dtype=float),axis=0) for key,idx in groups}
def rank(data,train):
    # dB relative to Wide, paired within each clip. Thresholds correspond to a
    # 1 dB change in vocal attenuation and 1 dB change in 90th percentile HF loss.
    def values(rows):return np.array([r[3:] for r in rows],float)
    base=values(data['w8-original'])
    scores=[]
    for tag,rows in data.items():
        z=values(rows)-base
        parts=[]
        for indices in [range(100),range(100,146),[i for i in range(100,146) if rows[i][0]=='Electronica']]:
            sub=[i for i in indices if (i%3!=0)==train]
            d=np.nanmedian(z[sub],axis=0)
            v=d[1]+.12*d[10]
            treble=.40*d[5]+.45*d[6]+.015*d[7]
            s=.44*v+.40*treble+.12*d[0]+.04*d[2]+1.5*max(d[1]-.85,0)+max(d[0]-.35,0)
            parts.append([s,*d[:8]])
        scores.append([tag,*np.average(parts,axis=0,weights=[.5,.3,.2])])
    return sorted(scores,key=lambda x:x[1])
@torch.inference_mode()
def main(work,root,smoke=False,fine=False):
    torch.set_num_threads(2)
    device='cpu' if smoke else 'cuda'
    nets={n:load(n,True).to(device,memory_format=torch.channels_last) for n in (['w8'] if smoke else ['w8','refit3'] if fine else ['w8','refit1','refit2','refit3','refit4'])}
    if fine:
        for j,(w,e) in enumerate([(.55,1.78),(.46,1.56),(.35,1.54),(.53,1.64)]):
            for k,(wh,eh,s,c) in enumerate([(.78,1.18,1.04,.95),(.86,1.0,.95,1.),(.70,1.,.94,1.),(.74,1.24,1.,.75),(.86,1.27,1.,1.),(.82,1.48,1.02,1.),(.72,1.13,1.,.45)]):
                PROFILES[f'shape{j}{k}']=(w,e,wh,eh,s,c)
        Path('profiles.json').write_text(json.dumps(PROFILES))
    net=nets['w8']
    records=items(work,root)
    start=time.monotonic()
    data={}
    for i,task in enumerate(records):
        if smoke and i!=100:continue
        rate=task[3]
        v,a,zv,za=prepare(net,*get(task),rate,device)
        prior=torch.from_numpy(np.load(work/'karaoke/stable'/('mask%03d.npy'%i))[:,0]).to(device).float()[None]
        assert za.shape[2]==prior.shape[1]
        features=net.features(za+zv)
        step=1 if za.shape[2]>2500 or smoke else 4
        for name,student in nets.items():
            z=predict(student,features)
            profiles=['original'] if fine and name=='w8' else list(PROFILES)
            for j in range(0,len(profiles),step):
                ps=profiles[j:j+step]
                mask=torch.cat([mask_profile(prior,z,rate,PROFILES[p]) for p in ps])
                scores=measure(net,rate,v,a,net.synth(zv*mask),net.synth(za*mask)).cpu().numpy()
                for p,vals in zip(ps,scores):
                    data.setdefault(name+'-'+p,[]).append([task[0] if i>=100 else 'Big6x',task[1],rate,*vals])
        if i%10==0:print('item',i,'s',round(time.monotonic()-start,1),flush=True)
    if smoke:
        print(data['w8-original'])
        return
    dest=Path('fine' if fine else 'scores');dest.mkdir(exist_ok=True)
    with (dest/'summary.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['model','group',*FIELDS])
        for name,rows in data.items():
            with (dest/(name+'.csv')).open('w',encoding='utf-8',newline='') as ff:
                ww=csv.writer(ff);ww.writerow(['group','track','rate',*FIELDS]);ww.writerows(rows)
            for group,vals in summary(rows).items():w.writerow([name,group,*vals])
    r1=rank(data,True)
    r2=dict((r[0],r[1:]) for r in rank(data,False))
    with (dest/'ranking.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['model','tune',*FIELDS[:8],'check',*('check_'+k for k in FIELDS[:8])])
        for row in r1:w.writerow([*row,*r2[row[0]]])
    best=next(r[0] for r in r1 if r[0].startswith('refit'))
    print('top',[x[0] for x in r1[:6]],'candidate',best,flush=True)
    for n in ('w8-original',best):
        for k,v in summary(data[n]).items():print(n,k,v.round(2),flush=True)
    Path('fine_selected.txt' if fine else 'selected.txt').write_text(best)
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),'--smoke' in sys.argv,'--fine' in sys.argv)
