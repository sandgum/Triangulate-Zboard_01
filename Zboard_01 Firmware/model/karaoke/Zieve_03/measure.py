"""Score actual resynthesis using the same context, phase and excitation for both references."""
from learn import *
def loadfill(name):
    model=Fill().eval()
    model.load_state_dict(torch.load(name+'.pt',weights_only=True,map_location='cpu'))
    return model.cuda()
def cases(root):
    for i,item in enumerate(bench.items(work,root)):
        p=torch.from_numpy(np.load(work/'karaoke/stable'/('mask%03d.npy'%i))[:,0]).cuda().float()
        yield (item[0] if i>=100 else 'Big6x',item[1],item[3]),audio(item),p
    for k,v,a in female():yield ('F9',k,44100),(v,a),None
fields=bench.FIELDS+['v8','a8','res8','backing_gain','backing_err','peak']
def metrics(net,rate,v,a,yv,ya):
    eng=lambda x:x.square().mean((1,2))
    more=torch.stack([bench.db(eng(ya)/eng(a)),bench.db(eng(ya-a)/eng(a)),(ya+yv).abs().sum(1).amax(-1)],1)
    return torch.cat([bench.measure(net,rate,v,a,yv,ya),extra(net,rate,a,v,ya,yv),more],1)
def save(data,dest):
    dest.mkdir(exist_ok=True)
    for tag,rows in data.items():
        with (dest/(tag+'.csv')).open('w',newline='',encoding='utf8') as f:
            w=csv.writer(f);w.writerow(['group','track','rate',*fields]);w.writerows(rows)
    groups=[np.arange(100),np.arange(100,146),np.array([i for i,r in enumerate(data['full']) if r[0]=='Electronica']),np.arange(148,171)]
    vals={k:np.array([r[3:] for r in rows],float) for k,rows in data.items()}
    for tag,x in vals.items():
        if tag=='full':continue
        delta=x-vals['full']
        print(tag,*[np.median(delta[g],0)[[0,1,2,5,6,10,16]].round(3).tolist() for g in groups[:2]],flush=True)
@torch.inference_mode()
def run(root,names):
    torch.set_num_threads(2)
    net,process=backbone()
    models={n:loadfill(n) for n in names}
    results={}
    start=time.monotonic()
    for i,(info,pair,prior) in enumerate(cases(root)):
        rate=info[-1]
        v,a,zv,za=bench.prepare(net,*pair,rate,'cuda')
        z=zv+za
        mask=process(z,rate,prior)
        x,op=synthesis(z,mask,rate)
        def score(tag,ya,yv):
            row=metrics(net,rate,v,a,yv,ya).cpu().numpy()[0]
            results.setdefault(tag,[]).append([*info,*row])
        score('full',net.synth(za*mask),net.synth(zv*mask))
        for name,model in models.items():
            gains=model(x[None])[0]
            for tag,profile in [('all',[1,1,1,1]),('light',[.6,.6,.6,.6]),('tonal',[1,1,0,0]),('synth',[1,1,0,1]),('dry',[1,1,1,0])]:
                g=gains*torch.tensor(profile,device=z.device)
                score(name+'-'+tag,net.synth(render(za,mask,op,g)),net.synth(render(zv,mask,op,g)))
        if i%40==0:print(i,round(time.monotonic()-start,1),flush=True)
    save(results,Path('scores'))
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2:])
