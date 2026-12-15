"""Train a causal full-spectrum GRU and a shared local mask head."""
import argparse
from pathlib import Path

import numpy as np
import torch
from torch import nn

from train import SEED, stems, extra_sources, examples


def prepare(root, dest, sequences=True):
    vocals, music, _, drums = stems(root/'onair.zip')
    extra, pairs = extra_sources(root)
    count = 240 + 8*len(extra) + 120
    offsets = [0]
    with dest.open('wb') as out:
        for x in examples(vocals, music, count, extra, pairs, drums, sequences=sequences):
            x.tofile(out)
            offsets.append(offsets[-1]+len(x))
            if len(offsets)%64 == 1:
                print(len(offsets)-1, '/', count, flush=True)
    np.save(dest.with_suffix('.npy'), offsets)


class Separator(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Linear(576, 128)
        self.memory = nn.GRU(128, 128, batch_first=True)
        self.context = nn.Linear(128, 192*4)
        self.head = nn.Sequential(nn.Linear(16, 8), nn.ReLU(), nn.Linear(8, 1))

    def forward(self, x):
        z = self.encoder(x[..., :3].flatten(-2)).relu()
        h, _ = self.memory(z)
        c = self.context(h).unflatten(-1,(192,4))
        return self.head(torch.cat((x,c),dim=-1)).squeeze(-1).sigmoid()


def train(cache, dest, steps, augment):
    torch.manual_seed(SEED)
    torch.set_float32_matmul_precision('high')
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    print('Device',device,flush=True)
    net = Separator().to(device)
    print(sum(p.numel() for p in net.parameters()), 'parameters',flush=True)
    offsets = np.load(cache.with_suffix('.npy'))
    data = torch.from_numpy(np.fromfile(cache,dtype='f2').reshape(-1,192,14)).to(device)
    assert len(data) == offsets[-1]
    length = 96
    starts = torch.from_numpy(np.concatenate([np.arange(i,j-length+1)
                                             for i,j in zip(offsets,offsets[1:])])).to(device)
    time = torch.arange(length,device=device)
    freq = torch.arange(192,device=device)
    opt = torch.optim.AdamW(net.parameters(),lr=.002,fused=device=='cuda')
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.0001)
    for step in range(1,steps+1):
        first = starts[torch.randint(len(starts),(32,1),device=device)]
        if augment:
            # Warp together across the whole sequence, preserving drum timing.
            warp = torch.empty(32,1,1,device=device).uniform_(.80,1.22)
            idx = (freq*warp).round().long().clamp_(0,191)
            batch = data[(first+time).unsqueeze(-1),idx].float()
            # Vary stereo width and spectral balance over complete passages.
            shift = torch.randn(32,1,1,device=device)*.11
            batch[...,0] += shift
            batch[...,3] += shift
            batch[...,1] += torch.randn(32,1,192,device=device)*.15
            batch[...,:3] += torch.randn_like(batch[...,:3])*.065
        else:
            batch = data[first+time].float()
        mask = net(batch[..., :12])[:,12:]
        target, weight = batch[:,12:,:,12:].unbind(-1)
        if augment:
            # Penalize lost vocal detail more strongly where consonants occur.
            weight = weight*(1+.4*target*(freq>=80))
        loss = ((mask-target).square()*weight).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(),1.)
        opt.step()
        schedule.step()
        if step%250 == 0 or step==steps:
            print(step,loss.item(),flush=True)
        if step%1500 == 0 or step==steps:
            torch.save(net.state_dict(),dest.with_suffix('.tmp'))
            dest.with_suffix('.tmp').replace(dest)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--reuse',action='store_true')
    ap.add_argument('--augment',action='store_true')
    ap.add_argument('--cache',type=Path)
    ap.add_argument('--steps',type=int,default=6000)
    args = ap.parse_args()
    cache = args.cache or args.out.with_suffix('.f16')
    if not args.reuse:
        prepare(args.root,cache)
    train(cache,args.out,args.steps,args.augment)
    from compare import compare
    compare(args.root,args.out)
