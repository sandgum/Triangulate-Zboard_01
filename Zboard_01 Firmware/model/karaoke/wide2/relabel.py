"""Relabel the complete frozen pool using the approved local teacher. Can resume after interruption."""
import csv,json,sys,os,shutil,time,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
import torch
from teacher import Teacher,RATE,CHUNK,SHA
EXCLUDE='8895fb573fb56a70cbc1040cf526de9e33beb23e'

def ledger(work,root):
    library=work/'library'
    rows=list(csv.DictReader((library/'automation/final/accepted.csv').read_text(encoding='utf-8-sig').splitlines()))
    items=[('archive',library/(r['sha1']+'.npz'),60,r['group']) for r in rows]
    items.extend(('pilot',p,60,'pilot') for p in sorted((work/'more').glob('*.npz')))
    items.extend(('finished',p,90,'finished') for p in sorted((root/'pairs').glob('*.npz')) if p.stem!=EXCLUDE)
    assert Counter(t[0] for t in items)=={'archive':1394,'pilot':38,'finished':11}
    assert len({t[1].stem for t in items})==1443 and all(p.stem!=EXCLUDE and p.exists() for _,p,_,_ in items)
    # Shuffle each of the three sources together, deterministically.
    return sorted(items,key=lambda t:t[1].stem)
def mix(item):
    with np.load(item[1],allow_pickle=False) as f:
        x=f['voice'].astype('f')+f['backing'].astype('f')
    assert x.shape==(item[2]*RATE,2) and np.isfinite(x).all()
    return x
def atom(path,txt):
    dest=path.with_suffix('.partial')
    dest.write_text(txt,encoding='utf8')
    os.replace(dest,path)
def sha(path):
    with path.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def done(folder,p):
    f=folder/(p.stem+'.npy');m=f.with_suffix('.json')
    if not f.exists() or not m.exists():return False
    info=json.loads(m.read_text())
    return info['teacher']==SHA and info['sha256']==sha(f)
@torch.inference_mode()
def estimate(model,x,bs):
    # 12s network, 6s hop. Sine-squared transitions with unity endcaps.
    hop=CHUNK//2
    pad=(-len(x))%hop
    z=torch.from_numpy(np.pad(x,((0,pad),(0,0)),mode='reflect').T.copy()).cuda()
    chunks=z.unfold(1,CHUNK,hop).transpose(0,1)
    pred=[]
    index=0
    while index<len(chunks):
        try:
            y=model(chunks[index:index+bs].contiguous())
            if not torch.isfinite(y).all():
                raise ArithmeticError('nonfinite teacher estimate')
            pred.append(y)
            index+=len(y)
        except torch.cuda.OutOfMemoryError:
            if bs==1:raise
            bs=max(1,bs-1)
            torch.cuda.empty_cache()
            print('lowering batch to',bs,flush=True)
    pred=torch.cat(pred)
    fade=torch.linspace(0,torch.pi/2,hop,device='cuda').sin().square()
    both=pred[1:,:,:hop]*fade+pred[:-1,:,hop:]*(1-fade)
    y=torch.cat([pred[0,:,:hop],both.transpose(0,1).reshape(2,-1),pred[-1,:,hop:]],1)
    return y.T[:len(x)].contiguous().cpu().numpy(),bs
def label(folder,item,model,bs):
    source,p,seconds,genre=item
    x=mix(item)
    y,bs=estimate(model,x,bs)
    v=y.astype('f2')
    if not np.isfinite(v).all() or abs(y).max()>max(8,abs(x).max()*8):raise ValueError('bad peak')
    r=lambda x:float(np.sqrt(np.mean(x*x)))
    rec=dict(id=p.stem,source=source,seconds=seconds,genre=genre,teacher=SHA,input_sha256=sha(p),
             voice_ratio=r(y)/max(r(x),1e-8),peak=float(abs(y).max()))
    path=folder/(p.stem+'.npy')
    tmp=path.with_suffix('.saving')
    with tmp.open('wb') as f:np.save(f,v,allow_pickle=False)
    os.replace(tmp,path)
    rec['sha256']=sha(path)
    atom(path.with_suffix('.json'),json.dumps(rec))
    return bs
def main(work,root,limit=None):
    items=ledger(work,root)
    if limit:items=items[:limit]
    folder=Path('labels');folder.mkdir(exist_ok=True)
    model=Teacher()
    remaining=[item for item in items if not done(folder,item[1])]
    n=len(items)-len(remaining)
    free=torch.cuda.mem_get_info()[0]
    bs=6 if free>8*1024**3 else 4
    print('pending',len(remaining),'batch',bs,flush=True)
    start=time.monotonic()
    for idx,item in enumerate(remaining):
        if Path('PAUSE').exists():raise SystemExit('Paused by flag')
        if shutil.disk_usage('.').free < 9*1024**3:raise RuntimeError('Insufficient disk space')
        bs=label(folder,item,model,bs)
        duration=time.monotonic()-start
        log=dict(done=n+idx+1,total=len(items),batch=bs,run_seconds=round(duration),seconds_per_song=round(duration/(idx+1),2),
                 estimated_minutes_left=round(duration/(idx+1)*(len(remaining)-idx-1)/60,1),
                 peak_GiB=round(torch.cuda.max_memory_allocated()/1024**3,2),
                 reserved_GiB=round(torch.cuda.max_memory_reserved()/1024**3,2),last=item[1].stem)
        atom(Path('progress.json'),json.dumps(log))
        if idx<3 or idx%20==19:print(log,flush=True)
    records=[json.loads((folder/(p.stem+'.json')).read_text()) for _,p,_,_ in items]
    with Path('labels.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    print('Complete',len(records),'voice ratio percentiles',np.percentile([r['voice_ratio'] for r in records],[5,50,95]),flush=True)
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]) if len(sys.argv)>3 else None)
