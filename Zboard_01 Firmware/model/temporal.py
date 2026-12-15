"""Compare delayed mask estimators using the same held-out teacher clips."""
import argparse
import csv
import numpy as np
import torch
from torch import nn
from pathlib import Path
from scipy.fft import irfft
from scipy.signal import butter, sosfilt
from train import SEED, features, spec, group_power
from recurrent import prepare

# Centre, then symmetrically spaced context. Units are 512-sample hops.
CONFIG = {
    'short': (1, 2, 4),
    'medium': (1, 3, 8, 16),
    'long': (1, 4, 12, 28, 52),
}


class Delayed(nn.Module):
    def __init__(self, name):
        super().__init__()
        self.taps = [d for k in CONFIG[name] for d in (-k,k)]
        self.margin = max(self.taps)
        self.enc = nn.Linear(32,16)
        self.temporal = nn.Linear(len(self.taps)*8,12)
        self.project = nn.Linear(12*16,64)
        self.context = nn.Linear((len(self.taps)+1)*64,96)
        self.head = nn.Sequential(nn.Linear(36,16),nn.ReLU(),nn.Linear(16,1))

    def forward(self,x):
        # x always contains both margins. Group pooling lets bands exchange
        # information about broadband attacks and pitch without a large FFT net.
        z = self.enc(x).relu()
        g = self.project(z.unflatten(-2,(12,16)).mean(-2).flatten(-2)).relu()
        m = self.margin
        n = x.shape[1]-2*m
        local = torch.cat([z[:,m+d:m+d+n,:,:8] for d in self.taps],dim=-1)
        glob = torch.cat([g[:,m+d:m+d+n] for d in [0]+self.taps],dim=-1)
        ctx = self.context(glob).unflatten(-1,(12,8)).repeat_interleave(16,dim=-2)
        h = torch.cat((z[:,m:m+n],self.temporal(local).relu(),ctx),dim=-1)
        return self.head(h).squeeze(-1).sigmoid()


def fit(data,offsets,name,steps,out,seed=SEED):
    torch.manual_seed(seed)
    model = Delayed(name).cuda()
    opt = torch.optim.AdamW(model.parameters(),lr=.003,fused=True)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.00015)
    m = model.margin
    length = 48 + 2*m
    starts = torch.from_numpy(np.concatenate([np.arange(i,j-length+1)
                         for i,j in zip(offsets,offsets[1:]) if j>=i+length])).cuda()
    t = torch.arange(length,device='cuda')
    freq = torch.arange(192,device='cuda')
    for step in range(1,steps+1):
        first = starts[torch.randint(len(starts),(12,1),device='cuda')]
        batch = data[first+t]
        y,w = batch[:,m:-m,:,32:].float().unbind(-1)
        with torch.autocast('cuda',dtype=torch.bfloat16):
            mask = model(batch[...,:32].float()).float()
        loss = ((mask-y).square()*w*(1+.25*y*(freq>=80))).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        schedule.step()
        if step%500==0:
            print(name,step,loss.item(),flush=True)
    torch.save(model.state_dict(),out/(name+'.pt'))
    return model.eval()


def energy(x):
    return np.sum(x*x,dtype='d')+1e-12


@torch.no_grad()
def evaluate(root,models,out,filename='temporal.csv'):
    from train import H, WINDOW, BINS, WIDTH
    bp = butter(4,[4000,10000],fs=44100,output='sos',btype='bandpass')
    refs = sorted((root/'references').glob('mvsep_*.npz'))
    assert len(refs)==100
    rows=[]
    for i,path in enumerate(refs):
        with np.load(path) as d:
            mix,v,drums,bass = [d[k].astype('f') for k in ('mix','vocals','drums','bass')]
        # Match the firmware's leading empty half-window and final zero padding.
        pad = lambda x: np.pad(x,(H,H+(-len(x))%H))
        mid = spec(pad(mix.mean(1)))
        p = group_power(mid)
        side = group_power(spec(pad((mix[:,0]-mix[:,1])*.5)))
        x = torch.from_numpy(features(p,side,44100)).cuda()
        target = spec(pad(v.mean(1)))
        # Reference-aided real mask bound for per-frame weighted spectral error.
        oracle = np.clip(np.add.reduceat((mid.conj()*target).real,BINS,axis=1)/(p+1e-12),0,1)
        masks = {'oracle':oracle}
        for name,net in models.items():
            m = net.margin
            inp = nn.functional.pad(x,(0,0,0,0,m,m))
            masks[name]=net(inp[None])[0].cpu().numpy()
        basis = np.stack([a.ravel() for a in (v,drums,bass,mix-v-drums-bass)])
        inv = np.linalg.pinv(basis@basis.T,rcond=1e-6)
        detail = sosfilt(bp,v.mean(1))
        for name,mask in masks.items():
            frames = irfft(mid*np.repeat(mask,WIDTH,axis=1))*WINDOW
            y = (frames[:-1,H:]+frames[1:,:H]).ravel()[:len(v)]
            gain = inv@(basis@np.repeat(y,2))
            err = energy(y[:,None]-v)
            rows.append([name,path.stem,10*np.log10(energy(v)/err),
                         10*np.log10(energy(mix-v)/err),
                         20*np.log10(max(1e-6,abs(gain[1]))),
                         20*np.log10(max(1e-6,abs(gain[0]))),
                         10*np.log10(energy(detail)/energy(detail-sosfilt(bp,y)))])
        if (i+1)%25==0:
            print(i+1,'clips',flush=True)
    with (out/filename).open('w',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['model','track','voice_snr_db','backing_snr_db','drum_transfer_db','voice_transfer_db','treble_snr_db'])
        writer.writerows(rows)
    for name in masks:
        print(name,np.median([r[2:] for r in rows if r[0]==name],axis=0).round(2),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--steps',type=int,default=4500)
    ap.add_argument('--reuse',action='store_true')
    ap.add_argument('--eval-only',action='store_true')
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    cache=args.out/'full.f16'
    if not args.reuse and not args.eval_only:
        prepare(args.root,cache,'all')
    models={}
    if args.eval_only:
        for name in CONFIG:
            model=Delayed(name).cuda()
            model.load_state_dict(torch.load(args.out/(name+'.pt'),weights_only=True))
            models[name]=model.eval()
    else:
        offsets=np.load(cache.with_suffix('.npy'))
        data=torch.from_numpy(np.fromfile(cache,dtype='f2').reshape(-1,192,34)).cuda()
        assert len(data)==offsets[-1]
        for name in CONFIG:
            models[name]=fit(data,offsets,name,args.steps,args.out)
        del data
    evaluate(args.root,models,args.out)
