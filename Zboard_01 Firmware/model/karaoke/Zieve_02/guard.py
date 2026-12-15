"""Calibrate selective suppression and stereo protection against fixed signals."""
from pitch_eval import *
def guarded(pred,z,rate,exponent,protect):
    raw=policy(pred,rate,1.,exponent)
    m,s=z[0].abs().square()
    guard=(.18+.82*m/(m+protect*s+1.e-8)) if protect else torch.ones_like(m)
    return 1-(1-raw)*torch.stack([guard,.30*torch.ones_like(m) if protect else guard])[None]
@torch.inference_mode()
def run_g(root,names):
    net=wide();fn=legacy()
    models={k:getnet(k) for k in names}
    rows={}
    for i,item in enumerate(bench.items(work,root)[:146]+list(female())):
        if i>=146:
            key,v,a=item
        else:
            key=item[1];v,a=audio(item)
        v,a,zv,za=bench.prepare(net,v,a,44100,'cuda')
        p=fn(za+zv,44100) if i>=146 else torch.from_numpy(np.load(work/'karaoke/stable'/('mask%03d.npy'%i))[:,0]).cuda().float()
        mask=combined(net,za+zv,44100,p)
        x=feat(za,zv,p,mask,44100)
        masks={'Wide2':mask}
        for name,model in models.items():
            pred=model(x[None])
            if '--half' in sys.argv:
                masks[name+'-half']=mask*(.5+.5*guarded(pred,za+zv,44100,1.5,3))
                continue
            for e,g in [(1.,0),(1.5,0),(1.,2),(1.,6),(1.25,4),(1.5,3),(1.75,3)]:
                masks[f'{name}-{e}-{g}']=mask*guarded(pred,za+zv,44100,e,g)
        for tag,m in masks.items():
            ya,yv=net.synth(za*m),net.synth(zv*m)
            vals=torch.cat([bench.measure(net,44100,v,a,yv,ya),extra(net,44100,a,v,ya,yv)],1)[0].cpu().numpy()
            rows.setdefault(tag,[]).append([key,*vals])
    data={tag:np.array([row[1:] for row in r],float) for tag,r in rows.items()}
    for tag,r in rows.items():
        with open('scores/guard_'+tag+'.csv','w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(['track',*bench.FIELDS,'v8','a8','res8']);w.writerows(r)
        d=data[tag]-data['Wide2']
        med=lambda x:np.median(x,axis=0)[[10,5,6,12,13]].round(2).tolist()
        print(tag,med(d[:100]),med(d[100:146]),med(d[146:]))
if __name__=='__main__':run_g(Path(sys.argv[1]),[s for s in sys.argv[2:] if s!='--half'])
