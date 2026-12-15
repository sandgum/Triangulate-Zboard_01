"""Fine-tune Wide on the complete relabelled library. Resume at shard boundaries."""
import time,math,sys,os,json,csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import torch,numpy as np
import torch.nn.functional as F
from scipy.signal import resample_poly
from relabel import ledger,mix,done,sha,atom
from karaoke import H,ms
from wide import build
from pack import pack
T=144
B=12
N=24
PASSES=4
EDGE=21
STRIDE=(T-2*EDGE)*H
def tiles(job):
    item,epoch=job
    _,p,seconds,genre=item
    path=Path('labels')/(p.stem+'.npy')
    if epoch==0:
        assert done(path.parent,p) and sha(p)==json.loads(path.with_suffix('.json').read_text())['input_sha256']
    v=np.load(path,allow_pickle=False)
    x=mix(item)
    assert v.shape==x.shape and np.isfinite(v).all()
    x=np.concatenate((v,x-v),axis=1)
    rate=48000 if (epoch+int(p.stem[:6],16))%2 else 44100
    if rate==48000:x=resample_poly(x,160,147,axis=0)
    # Centres tile the full recording with 21 hops of context on each side.
    starts=np.arange(0,len(x),STRIDE)
    x=np.pad(x.astype('f2'),((EDGE*H,T*H),(0,0)))
    out=np.stack([x[k:k+T*H].T for k in starts])
    assert np.isfinite(out).all()
    return out,rate

def objective(model,v,a,split,hweight):
    # Apply the mask estimated from the mix separately to each source. A loud
    # sibilant cannot hide the disappearance of cymbals in this comparison.
    za,zv=model.spec(a),model.spec(v)
    with torch.autocast('cuda',dtype=torch.float16):
        m=model.masks(model.features(za+zv))
    m=F.pad(m.index_select(-1,model.idx),(0,1),value=1)
    cut=(EDGE-1)*H
    ya=model.synth(za*m)[...,cut:-cut]
    yv=model.synth(zv*m)[...,cut:-cut]
    a=a[...,EDGE*H:-EDGE*H];v=v[...,EDGE*H:-EDGE*H]
    energy=lambda x:x.square().mean((1,2))
    pv,pa=energy(v),energy(a)
    total=(pv+pa).clamp_min(1e-8)
    r=ya+yv-a
    wave=energy(r)/total+.10*r.abs().mean((1,2))/total.sqrt()
    leak=energy(yv)/(pv+.10*total)
    broad=energy(ya-a)/(pa+.10*total)
    # Compare reference-only transfer in contiguous ~135ms intervals.
    # Small floors suppress silent-bin errors; no post-hoc volume matching.
    def damage(lo,hi):
        z=za[:,:,EDGE-1:-EDGE,lo:hi]
        p=z.real.square()+z.imag.square()
        mask=m[:,:,EDGE-1:-EDGE,lo:hi]
        f=torch.arange(lo,hi,device=v.device)[None,None,None,:]*split/2048
        valid=(f>=4000)&(f<15000)
        bank=torch.stack((valid&(f<8000),valid&(f>=8000)),1).float()
        def group(e):
            return (e[:,None]*bank).sum((2,4)).unflatten(-1,(-1,6)).mean(-1)
        den=group(p)
        floor=.02*den.mean(-1,keepdim=True)+.01*total[:,None,None]+1.e-8
        gain=((group(p*mask.square())+floor)/(den+floor)).sqrt()
        change=(gain[...,1:]-gain[...,:-1]).square()
        return ((1-gain).square().mean((1,2))+1.5*change.mean((1,2)))
    highs=damage(170,697)
    metrics=torch.stack([wave,leak,broad,highs]).mean(-1)
    return metrics[0]+.20*metrics[1]+.10*metrics[2]+hweight*metrics[3],metrics.detach()
def augment(batch,rate,real,bg):
    v,a=ms(batch[:,:2].float()),ms(batch[:,2:].float())
    rand=lambda:torch.rand(B,1,1,device=v.device)
    choose=lambda x:ms(x[torch.randint(len(x),(B,),device=x.device)].float())
    # Most examples are the complete original mix. Supplement rather than
    # replace source material by appending remixes in each shard.
    rv,ra=choose(real),choose(bg)
    apply=batch_aug
    a=torch.where(apply,torch.where(rand()<.25,ra,torch.roll(a,1,0)),a)
    v=torch.where(apply&(rand()<.65),rv,v)
    v=v*torch.where(apply,(rand()>.14)*2**(rand()*2-1),2**(rand()*.7-.35))
    gain=(rand()*.66+.24)/((a+v).abs().amax((1,2),keepdim=True).clamp_min(.08))
    return v*gain,a*gain
def run(work,root,smoke=False):
    global batch_aug
    start=time.monotonic()
    pool=ledger(work,root)
    if smoke:pool=pool[:4]
    torch.manual_seed(32235)
    torch.backends.cudnn.allow_tf32=True
    torch.set_num_threads(2)
    model=build()
    state=Path('resume.pt')
    resume=torch.load(state,weights_only=True,map_location='cpu') if not smoke and state.exists() else None
    model.load_state_dict(resume['model'] if resume else torch.load('wide12000.pt',map_location='cpu',weights_only=True))
    lr=torch.tensor(.00008,device='cuda')
    opt=torch.optim.AdamW(model.parameters(),lr=lr,fused=True,capturable=True)
    if resume:
        opt.load_state_dict(resume['optimizer'])
        opt.param_groups[0]['lr']=lr
        torch.cuda.set_rng_state(resume['rng'])
    real,bg=[torch.from_numpy(np.load(f+'.npy')).cuda() for f in ('singers','backings')]
    batch=torch.zeros(B,4,T*H,device='cuda',dtype=torch.float16)
    rate=torch.full((B,1,1,1),44100.,device='cuda')
    batch_aug=torch.zeros(B,1,1,dtype=torch.bool,device='cuda')
    hweight=torch.tensor(.165,device='cuda')
    def step():
        opt.zero_grad(set_to_none=True)
        v,a=augment(batch,rate,real,bg)
        loss,metrics=objective(model,v,a,rate,hweight)
        loss.backward()
        grad=torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
        opt.step()
        return torch.cat([loss.detach().view(1),metrics,grad.view(1)])
    g=None
    steps=resume['steps'] if resume else 0
    groups=math.ceil(len(pool)/N)
    print('songs',len(pool),'groups',groups,'resume',steps,'CUDA',torch.cuda.get_device_name(),flush=True)
    for epoch in range(1 if smoke else PASSES):
        rng=np.random.default_rng(453+epoch)
        order=rng.permutation(len(pool))
        for group,ids in enumerate(np.array_split(order,groups)):
            stage=epoch*groups+group
            if resume and stage<resume['next']:continue
            if Path('PAUSE').exists():raise SystemExit('Paused')
            with ThreadPoolExecutor(max_workers=4) as workers:
                chunks=list(workers.map(tiles,[(pool[i],epoch) for i in ids]))
            size=sum(len(x) for x,r in chunks)
            bank=torch.empty(size,4,T*H,device='cuda',dtype=torch.float16)
            sr=torch.empty(size,1,1,1,device='cuda')
            pos=0
            for x,r in chunks:
                bank[pos:pos+len(x)].copy_(torch.from_numpy(x))
                sr[pos:pos+len(x)].fill_(r)
                pos+=len(x)
            del chunks,x
            total=math.ceil(1.35*size/B)*B
            base=np.arange(total)>=size
            chosen=np.r_[np.arange(size),rng.integers(size,size=total-size)]
            perm=rng.permutation(total)
            masks=torch.as_tensor(base[perm],device='cuda').view(-1,B,1,1)
            indices=torch.as_tensor(chosen[perm],dtype=torch.int64,device='cuda').view(-1,B)
            stats=[]
            for i in range(len(indices)):
                frac=(stage+i/len(indices))/(PASSES*groups)
                lr.fill_((.000026+.000275*.5*(1+math.cos(math.pi*frac)))*min(1,(steps+50)/300))
                j=indices[i]
                batch.copy_(bank[j]);rate.copy_(sr[j]);batch_aug.copy_(masks[i])
                if g is None:
                    stream=torch.cuda.Stream()
                    stream.wait_stream(torch.cuda.current_stream())
                    with torch.cuda.stream(stream):
                        for _ in range(4):print('warmup',step().tolist(),flush=True)
                        g=torch.cuda.CUDAGraph()
                        with torch.cuda.graph(g,stream=stream):values=step()
                    torch.cuda.current_stream().wait_stream(stream)
                g.replay()
                stats.append(values.clone())
                steps+=1
                if smoke and i>3:break
            m=torch.stack(stats).mean(0)
            print(epoch+1,group+1,'steps',steps,'tiles',size,'loss wave leak music highs grad',np.round(m.cpu().numpy(),5),'s',round(time.monotonic()-start,1),flush=True)
            if not torch.isfinite(m).all():raise ArithmeticError('nonfinite training')
            del bank,sr
            if smoke:return
            if group+1==groups:
                name='refit'+str(epoch+1)
                torch.save(model.state_dict(),name+'.pt')
                pack(name+'.pt',name,8)
            if group%5==4 or group+1==groups:
                torch.save(dict(next=stage+1,model=model.state_dict(),optimizer=opt.state_dict(),steps=steps,rng=torch.cuda.get_rng_state()),'resume.tmp')
                os.replace('resume.tmp',state)
                atom(Path('train_progress.json'),json.dumps(dict(epoch=epoch+1,groups_completed=group+1,groups=groups,steps=steps,seconds=round(time.monotonic()-start))))
    print('Training complete',steps)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),'--smoke' in sys.argv)
