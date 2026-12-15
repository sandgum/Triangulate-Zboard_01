"""VocalSet F9, paired with 23 instrumental excerpts. Check high notes independently of treble."""
from test_hf import *
def female():
    with np.load('f9.npz') as f:
        backs=sorted((work/'karaoke').glob('stress*.npz'))
        edm=[];rest=[]
        for b in backs:
            with np.load(b) as r:(edm if str(r['genre'])=='Electronica' else rest).append(b)
        for i,k in enumerate(f.files):
            v=f[k]
            with np.load(edm[i//2] if i%2==0 else rest[i//2]) as r:
                a=r['backing'].astype('f')
            size=min(len(v),len(a))
            v=v[(len(v)-size)//2:(len(v)-size)//2+size]
            a=a[:size]
            v=v*(a.std()/v.std()*10**(-5/20))
            yield k,np.repeat(v[:,None],2,axis=1),a
def highframes(x):
    # First strong local peak of normalised autocorrelation, spanning 110–1050 Hz.
    a=x[:,0].unfold(-1,2048,1024)
    a=a-a.mean(-1,keepdim=True)
    corr=torch.fft.irfft(torch.fft.rfft(a,n=4096).abs().square())[0,:,:404]
    power=corr[:,0:1].clone()
    sums=F.pad(a[0].square().cumsum(-1),(1,0))
    corr=corr/((sums[:,1645:].flip(1)*(sums[:,-1:]-sums[:,:404])).clamp_min(1.e-9).sqrt())
    vals=corr[:,42:402]
    ok=(vals>=corr[:,41:401])&(vals>corr[:,43:403])&(vals>.70)&(vals>=vals.amax(1,keepdims=True)*.91)
    hz=44100/(42+ok.float().argmax(1))
    return (hz>=330)&ok.any(1)&(power[:,0]>power.mean()*.05)
def pitchscore(net,v,yv):
    eligible=highframes(v)
    def e(x):
        return x[:,0].unfold(-1,2048,1024).square().mean(-1)[:,eligible].sum(-1)
    return torch.stack([bench.db(e(yv)/e(v).clamp_min(1e-12)),eligible.sum().expand(len(yv))],1)
def metric(net,v,a,yv,ya):
    return torch.cat([bench.measure(net,44100,v,a,yv,ya),extra(net,44100,a,v,ya,yv),pitchscore(net,v,yv)],1)
@torch.inference_mode()
def run_pitch(names):
    net=wide();fn=legacy()
    models={k:getnet(k) for k in names}
    rows={}
    for k,v,a in female():
        v,a,zv,za=bench.prepare(net,v,a,44100,'cuda')
        p=fn(za+zv,44100)
        mask=combined(net,za+zv,44100,p)
        x=feat(za,zv,p,mask,44100)
        masks={'Wide2':mask}
        for name,model in models.items():
            pred=model(x[None])
            for power in [1.,1.5,2.]:masks[f'{name}-{power}']=mask*policy(pred,44100,1.,power)
        for tag,m in masks.items():
            vals=metric(net,v,a,net.synth(zv*m),net.synth(za*m))[0].cpu().numpy()
            rows.setdefault(tag,[]).append([k,*vals])
    for tag,r in rows.items():
        a=np.array([row[1:] for row in r],float)
        with open('scores/f9_'+tag+'.csv','w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(['track',*bench.FIELDS,'v8','a8','res8','highpitch','frames']);w.writerows(r)
        print(tag,'residual voice HF jump voiceHF v8 music8 pitch frames',np.median(a[a[:,-1]>=30],axis=0)[[0,1,5,6,10,12,13,15,16]].round(2),sum(a[:,-1]>=30))
if __name__=='__main__':run_pitch(sys.argv[1:])
