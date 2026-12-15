from measure import *
def mod(mask,op,gains,p):
    m,s=mask[0,:,:,:1024]
    c,t,e,r=op
    power,phase,stereo,air,edge=p
    b=s**power
    g=gains*torch.tensor([stereo,phase,1.,air],device=s.device)
    g[...,2]=gains[...,3]*edge
    return (c*b,t*prev(m).pow(power),e*b,r*b),g
def options():
    # Anchor expansion to reliable retained stereo or to a previously audible note.
    return {'keep':[0.,.55,.55,.55,0.],'safe':[2.,.9,.8,.55,0.],'guarded':[3.,.8,.8,.45,.25],
            'stereo':[4.,.6,.5,.4,.45],'extra':[6.,.8,.6,.5,.8],
            'fill':[2.,1.,1.,.65,.35],'sustain':[4.,1.,1.,.4,.5],
            'bright':[6.,.85,.7,.35,.45],'cautious':[5.,.7,.55,.25,.32]}
@torch.inference_mode()
def run(root):
    torch.set_num_threads(2)
    net,process=backbone()
    model=loadfill('guard9')
    results={}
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
        gains=model(x[None])[0]
        for tag,profile in options().items():
            ops,g=mod(mask,op,gains,profile)
            score(tag,net.synth(render(za,mask,ops,g)),net.synth(render(zv,mask,ops,g)))
    save(results,Path('settings'))
if __name__=='__main__':run(Path(sys.argv[1]))
