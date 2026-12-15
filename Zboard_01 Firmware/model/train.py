"""Train a causal, shared time-frequency mask from the OnAir v4 misc ZIP.

Example: python train.py onair.zip --out ../main/stem_weights.h
Use --test-dir (outside the project) to export the two held-out stems for verify.py.
"""
import argparse
import csv
import hashlib
import io
import zipfile
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.fft import rfft
import soundfile as sf
import torch
from torch import nn

SEED = 3101
N, H = 1024, 512
BINS = np.r_[np.arange(128), np.arange(128, 256, 4), np.arange(256, 512, 8)]
WIDTH = np.diff(np.r_[BINS, 513])
WINDOW = np.sin(np.pi * (np.arange(N) + .5) / N).astype('f')
HASH = "bf2d6b8e460e523134fd9228c9bf3314d0be055bd9f93f4c40cfe92238b64765"


def set_resolution(scale):
    """Set once at program startup, before extracting any examples."""
    global N,H,BINS,WIDTH,WINDOW
    if scale not in (1,2,4):
        raise ValueError(scale)
    N,H = 1024*scale,512*scale
    BINS = np.r_[np.arange(128*scale),np.arange(128*scale,256*scale,4),
                 np.arange(256*scale,H,8)]
    WIDTH = np.diff(np.r_[BINS,H+1])
    WINDOW = np.sin(np.pi*(np.arange(N)+.5)/N).astype('f')


def stems(path):
    with open(path, 'rb') as f:
        assert hashlib.file_digest(f, 'sha256').hexdigest() == HASH
    with zipfile.ZipFile(path) as z:
        def read(song, suffix):
            name, = [n for n in z.namelist() if f'/{song}' in n and n.endswith(suffix+'.wav')]
            x, fs = sf.read(io.BytesIO(z.read(name)), dtype='float32', always_2d=True)
            assert fs == 44100 and x.shape[1] == 2
            return x

        def group(song, *names):
            return sum(read(song, name) for name in names)

        vocals = [group('Action', ' - Hook', ' - Verse', ' - Intro Outro', ' - Ads'),
                  read('Ronin', ' - Acappella'), read('Set Me Free', '/Vox')]
        music = [read('Action', ' - Instrumental'), read('Ronin', ' - Instrumental'),
                 group('Set Me Free', '/Bass', '/Build Drums', '/Hats', '/Kick',
                       '/Lead Fill', '/Pluck', '/Snare', '/Ambience, FX, Drones'),
                 read('Aurora', '(feat. Holocene)'), read('Reflections', '(feat. Holocene)')]
        # Entire song held out, including every accompaniment stem.
        test = (read('Under My Skin', '/Vox'),
                group('Under My Skin', '/Bass', '/Break Drums', '/Build Drums', '/Chords',
                      '/FX, Ambience, Drones', '/Guitar', '/Kick', '/Piano', '/Snare'))
        drums = [read('Action',' - Drums'),read('Ronin',' - Drums'),
                 group('Set Me Free','/Kick','/Hats','/Snare','/Build Drums'),
                 group('Reflections','/Hi and Shaker','/Snare and Percaussions')]
    return vocals, music, test, drums


def spec(x):
    frames = np.lib.stride_tricks.sliding_window_view(x, N)[::H]
    return rfft(frames * WINDOW)


def group_power(x):
    return np.add.reduceat(x.real**2 + x.imag**2, BINS, axis=1)


def logp(x):
    # Same piecewise-linear log2 as the inference kernel.
    return ((x.astype('f') + np.float32(1e-12)).view('i') - (127 << 23)) / 8388608.


def features(mid, side, rate):
    """Power features, one row per frame and frequency group, no lookahead."""
    m, s = mid / WIDTH, side / WIDTH
    p = m + s
    avg = lambda x: x.mean(axis=1, keepdims=True)
    smooth = lambda x, a: signal.lfilter([a], [1, a-1], x, axis=0)
    rel = lambda x, y: np.clip((logp(x)-logp(y)) / 8, -2, 2)
    prev = np.vstack((np.zeros_like(p[:1]), p[:-1]))
    nearby = np.pad(p, ((0,0),(3,3)), mode='edge')
    near = nearby[:,2:-4] + nearby[:,4:-2]
    wide = nearby[:,:-6] + nearby[:,6:]
    k = N//1024
    fast = 1-.84**k
    short = smooth(p, fast)
    long = smooth(p, 1-.985**k)
    index = np.arange(len(BINS))
    hz = (BINS + (WIDTH-1)*.5)*rate/N
    cols = [np.minimum(hz/1000, 2), hz/12000, np.minimum(hz/250, 2),
            rel(m, s), rel(smooth(m,fast), smooth(s,fast)), rel(avg(m), avg(s)),
            rel(p, avg(p)), rel(p, prev), rel(p, short), rel(short, long),
            rel(p, .5*near), rel(p, .5*wide), rel(p, p[:,index//2]),
            rel(p, p[:,np.minimum(index*2,len(BINS)-1)]), rel(avg(p), avg(short)),
            rel(avg(p[:,:5*k]), avg(p)), rel(avg(p[:,96*k:]), avg(p)),
            rel(avg(p[:,6*k:64*k]), avg(p)), rel(avg(p), avg(long)),
            rel(p, (near+wide)*.25+avg(p)*.1),
            rel(avg(p[:,:5*k]),avg(short[:,:5*k])),
            rel(avg(p[:,5*k:32*k]),avg(short[:,5*k:32*k])),
            rel(avg(p[:,32*k:96*k]),avg(short[:,32*k:96*k])),
            rel(avg(p[:,96*k:]),avg(short[:,96*k:])),
            rel(avg(m[:,5*k:32*k]),avg(s[:,5*k:32*k])),
            rel(avg(m[:,32*k:96*k]),avg(s[:,32*k:96*k])),
            rel(avg(m[:,96*k:]),avg(s[:,96*k:])),
            rel(avg(np.maximum(p-prev,0)),avg(p)),
            rel(avg(np.maximum(p[:,96*k:]-prev[:,96*k:],0)),avg(p[:,96*k:])),
            rel(avg(p[:,:3*k]), avg(p[:,3*k:10*k])),
            rel(avg(p[:,3*k:10*k]),avg(p[:,10*k:32*k])),
            rel(p, avg(p[:,3*k:10*k]))]
    return np.stack(np.broadcast_arrays(*cols), axis=-1).astype('f')


def extra_sources(root):
    instrumental, pairs = [], []
    for row in csv.DictReader((root/'cc0.csv').read_text(encoding='utf-8-sig').splitlines()):
        audio = root/'cc0'/row['file']
        with audio.open('rb') as f:
            if row['licence'] != 'CC0-1.0' or hashlib.file_digest(f,'sha256').hexdigest()!=row['sha256']:
                raise ValueError(audio)
        with sf.SoundFile(audio) as f:
            f.seek(max(0,(len(f)-f.samplerate*30)//2))
            x = f.read(f.samplerate*30,dtype='float32',always_2d=True)
            if f.samplerate != 44100:
                x = signal.resample_poly(x,44100,f.samplerate,axis=0)
            if x.shape[1]==1:
                x = np.repeat(x,2,axis=1)
            if len(x)<6*44100:
                x = np.tile(x,(1+6*44100//len(x),1))
            instrumental.append(x)
    for row in csv.DictReader((root/'finished.csv').read_text(encoding='utf-8-sig').splitlines()):
        if row['sha1']=='8895fb573fb56a70cbc1040cf526de9e33beb23e':
            continue  # Here Lies is reserved for listening only
        with np.load(root/'pairs'/(row['sha1']+'.npz')) as p:
            pairs.append((p['voice'],p['backing']))
    print(len(instrumental),'CC0 tracks and',len(pairs),'teacher pairs',flush=True)
    return instrumental, pairs


def examples(vocals, music, count, extra, pairs, drums, *, sequences=False):
    rng = np.random.default_rng(SEED)
    for i in range(count):
        rate = int(rng.choice([44100,48000,32000,16000], p=[.42,.45,.08,.05]))
        def clip(bank, voice):
            src = bank[rng.integers(len(bank))]
            for _ in range(30):
                start = rng.integers(len(src)-6*44100)
                x = src[start:start+6*44100]
                if x.std() > .008:
                    break
            # Resampling augments pitch and tempo together.
            x = signal.resample_poly(x, rate//100, int(rng.integers(402,481)), axis=0)
            x = x[:5*rate]
            mid = x.mean(axis=1)
            width = rng.uniform(.05,1.15) if voice else rng.uniform(.5,1.7)
            side = (x[:,0]-x[:,1])*.5*width
            if voice:
                side += mid*rng.uniform(-.07,.07)
            return np.stack([mid,side]) / (x.std()+1e-5)

        if i >= 240 + 8*len(extra):
            a = clip(drums, False)
            v = clip(vocals + [pair[0] for pair in pairs],True)
            v *= 0 if i%3==0 else 10**(rng.uniform(-8,3)/20)
        elif i >= 240 and (i-240)%2 == 0:
            # Preserve timing, level and stereo width on finished recordings.
            voice, backing = pairs[((i-240)//2) % len(pairs)]
            start = rng.integers(len(voice)-6*44100)
            def aligned(x):
                y = x[start:start+6*44100]
                y = signal.resample_poly(y,rate,44100,axis=0)[:5*rate]
                return np.stack([y.mean(axis=1),(y[:,0]-y[:,1])*.5])
            v, a = aligned(voice), aligned(backing)
        else:
            if i < 240:
                v = clip(vocals, True)
                a = clip(music, False)
            else:
                v = clip(vocals+[pair[0] for pair in pairs], True)
                a = clip([extra[((i-241)//2)%len(extra)]],False)
            v *= 10**(rng.uniform(-10,3)/20)
        if i % 10 == 0:
            v *= 0
        elif i % 19 == 0:
            a *= 0
        if i % 7 == 0:
            v[1] = a[1] = 0
        m, s = spec(v[0]+a[0]), spec(v[1]+a[1])
        pv, pa = group_power(spec(v[0])), group_power(spec(a[0]))
        x = features(group_power(m), group_power(s), rate)
        y = pv / (pv+pa+1e-8)
        weight = (pv+pa)**.38
        weight /= weight.mean()+1e-6
        if sequences:
            # Keep adjacent hops together. Reset hidden state between excerpts.
            local = x if sequences == 'all' else x[..., [3,6,8,4,7,9,10,11,0,1,12,13]]
            yield np.concatenate([local,y[...,None],weight[...,None]],axis=-1).astype('f2')
            continue
        # Keep every third hop after computing the full-rate history.
        yield np.concatenate([x, y[...,None], weight[...,None]], axis=-1)[::3].reshape(-1,34).astype('f')


def export(net, path):
    with open(path,'w',newline='\n') as f:
        f.write('// Generated by model/train.py. OnAir v4 misc, CC BY-SA 4.0. See model/README.md.\n')
        for i, layer in enumerate(net[::2]):
            w = layer.weight.detach().cpu().numpy()
            b = layer.bias.detach().cpu().numpy()
            for name, x in [('w',w), ('b',b)]:
                values = ',\n    '.join(', '.join(f'{v:.9e}f' for v in row) for row in np.atleast_2d(x))
                f.write(f'static const float {name}{i}[{x.size}] = {{\n    {values}\n}};\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('--out', type=Path, default=Path('stem_weights.h'))
    parser.add_argument('--test-dir', type=Path)
    parser.add_argument('--extra', type=Path, help='Folder with cc0, pairs and the source manifests')
    args = parser.parse_args()
    torch.manual_seed(SEED)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    print('Training on',torch.cuda.get_device_name() if device=='cuda' else device, flush=True)
    vocals, music, (v, a), drums = stems(args.zip)
    if args.test_dir:
        args.test_dir.mkdir(parents=True,exist_ok=True)
        for name, x in [('voice',v),('backing',a)]:
            sf.write(args.test_dir / (name+'.wav'),x,44100,subtype='FLOAT')
    extra, pairs = extra_sources(args.extra) if args.extra else ([],[])
    count = 240 + 8*len(extra) + 120
    print('Extracting',count,'examples',flush=True)
    data = torch.from_numpy(np.concatenate(list(examples(vocals,music,count,extra,pairs,drums)))).to(device)
    print('Training rows',len(data),flush=True)
    net = nn.Sequential(nn.Linear(32,24),nn.ReLU(),nn.Linear(24,12),nn.ReLU(),nn.Linear(12,1),nn.Sigmoid()).to(device)
    opt = torch.optim.AdamW(net.parameters(),lr=.004)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt,6500,eta_min=.00025)
    for step in range(6500):
        batch = data[torch.randint(len(data),(8192,),device=device)]
        pred = net(batch[:,:32]).squeeze(-1)
        loss = ((pred-batch[:,32]).square()*batch[:,33]).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        schedule.step()
        if step%500 == 0:
            print(step,loss.item(),flush=True)
    export(net,args.out)
    print('Exported',args.out,flush=True)
    if args.extra:
        from benchmark import evaluate
        evaluate(args.out,args.extra)


if __name__ == '__main__':
    main()
