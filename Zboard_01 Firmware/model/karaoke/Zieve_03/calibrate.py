"""Evaluate reconstruction trade-offs using fixed mixtures, with no tuning on the F9 recordings."""
from measure import *
profiles={'normal':[1,1,1,1],'side':[1,0,1,1],'phase':[0,1,0,0],'stereo':[1,0,0,0],'air':[0,0,0,1],'edge':[0,0,1,0],'protect':[.8,.18,.6,.55]}
@torch.inference_mode()
def run_cal(root,names):
    torch.set_num_threads(2)
    net,process=backbone()
    models={n:loadfill(n) for n in names}
    results={}
    start=time.monotonic()
    for i,(info,pair,prior) in enumerate(cases(root)):
        if i>=146:break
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
            if i==0:print(name,gains.mean((0,1)).cpu().tolist())
            for tag,profile in profiles.items():
                g=gains*torch.tensor(profile,device=z.device)
                score(name+'-'+tag,net.synth(render(za,mask,op,g)),net.synth(render(zv,mask,op,g)))
        if i%60==0:print(i,round(time.monotonic()-start,1),flush=True)
    save(results,Path('calibration'))
if __name__=='__main__':run_cal(Path(sys.argv[1]),sys.argv[2:])
