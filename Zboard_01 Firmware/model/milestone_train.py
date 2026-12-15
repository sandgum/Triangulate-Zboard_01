"""Train one candidate from an immutable cumulative snapshot and score its C kernel."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import numpy as np
import torch
from benchmark import benchmark, compile_student
from genres import evaluate
from milestone_data import materialize
from prune_rejected import rows
from train import export, SEED
from windowed import Windowed


def collect(cache,records):
    # Limit GPU usage as the collection grows. Draw the same number per song.
    cap=12_000_000//len(records)
    n=min(cap,24576)
    pool=torch.empty((len(records)*n,67),dtype=torch.float16,device='cuda')
    for i,r in enumerate(records):
        x=np.fromfile(cache/(r['sha1']+'.f16'),dtype='f2').reshape(-1,67)
        if len(x)!=n:
            rng=np.random.default_rng(SEED+i)
            x=x[rng.choice(len(x),n,replace=len(x)<n)]
        pool[i*n:(i+1)*n].copy_(torch.from_numpy(x))
    return pool


def train_model(cache,records,dest,steps):
    torch.manual_seed(SEED)
    base=torch.from_numpy(np.fromfile(cache/'base.f16',dtype='f2').reshape(-1,67)).cuda()
    extra=collect(cache,records)
    print('Training rows',len(base),len(extra),flush=True)
    model=Windowed('attack').cuda()
    opt=torch.optim.AdamW(model.parameters(),lr=.0035,fused=True)
    sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.00015)
    def sample(x,n):
        return x[torch.randint(len(x),(n,),device='cuda')]
    for step in range(steps):
        batch=torch.cat([sample(base,4096),sample(extra,8192)]).float()
        target,weight,high=batch[:,64:].unbind(-1)
        pred=model.net(batch[:,:64]).flatten()
        loss=((pred-target).square()*weight*(1+.18*target*high)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        sched.step()
        if (step+1)%2000==0 or step+1==steps:
            if not torch.isfinite(loss).item():
                raise ValueError('Nonfinite training loss')
            print(step+1,loss.item(),flush=True)
    if not all(torch.isfinite(p).all() for p in model.parameters()):
        raise ValueError('Nonfinite parameters')
    torch.save(model.state_dict(),dest/'attack.pt')
    tmp=dest/'attack.tmp'
    export(model.net,tmp)
    tmp.write_text('// STEM_DELAYED 2048, 8 future hops. See accepted.csv for credits.\n'+
                   tmp.read_text(),newline='\n')
    tmp.replace(dest/'attack.h')


def med(records,field):
    value=float(np.median([float(r[field]) for r in records]))
    if not np.isfinite(value):
        raise ValueError(field)
    return round(value,4)


def run(lib,root,out,steps=12000):
    manifest=out/'accepted.csv'
    records=rows(manifest)
    if not records or len({r['sha1'] for r in records})!=len(records):
        raise ValueError('Invalid song snapshot')
    if not (out/'attack.h').exists():
        materialize(lib,manifest)
        train_model(lib/'automation'/'features',records,out,steps)
        torch.cuda.empty_cache()
    kernel=compile_student(out/'attack.h',out)
    kernel=kernel.replace(out/('songs_'+str(len(records))+kernel.suffix))
    with (out/'heldout.log').open('w') as log:
        subprocess.run([sys.executable,str(Path(__file__).with_name('verify.py')),str(kernel),
                        str(root/'heldout')],stdout=log,check=True)
    benchmark(root/'references',[kernel],out/'scores.csv')
    evaluate(lib.parent/'genre',root/'heldout',[kernel],out/'genres.csv',isolated=True)
    score=rows(out/'scores.csv')
    drums=rows(out/'scores.drums.csv')
    genres=rows(out/'genres.csv')
    synth=[r for r in genres if r['genre']=='Electronica']
    if (len(score),len(drums),len(genres),len(synth))!=(100,4,46,12):
        raise ValueError('Incomplete benchmark')
    result={'songs':len(records),'steps':steps,'completed':time.strftime('%Y-%m-%d %H:%M:%S'),
            **{key:med(score,key) for key in list(score[0])[2:]},
            'snare_db':med([r for r in drums if r['drum']=='Snare'],'leakage_db'),
            'all_genres_voice_db':med(genres,'mixed_voice_snr_db'),
            'synth_voice_db':med(synth,'mixed_voice_snr_db'),
            'synth_leakage_db':med(synth,'instrument_leakage_db')}
    tmp=out/'result.tmp'
    tmp.write_text(json.dumps(result,indent=2))
    tmp.replace(out/'result.json')
    print(result,flush=True)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:4]))
