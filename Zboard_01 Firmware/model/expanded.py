"""Retest the delayed models with pseudo-labels from the larger catalogue."""
import sys
from pathlib import Path
import torch
import numpy as np
import train
from adapt import additional
from context import fit
from temporal import evaluate
from windowed import fit as fit_window


if __name__=='__main__':
    root,out,manifest=map(Path,sys.argv[1:4])
    k=2
    train.set_resolution(k)
    base=out/'2048'
    folder=out/'more'
    offsets=np.load(base/'full.npy')
    end=len(offsets)-1
    lengths=[]
    with (folder/'extra.f16').open('wb') as f:
        for x in additional(folder,manifest,1):
            x.tofile(f)
            lengths.append(len(x))
    print(len(lengths),'new excerpts',flush=True)
    offsets=np.r_[offsets,offsets[-1]+np.cumsum(lengths)]
    data=torch.empty((int(offsets[-1]),384,34),device='cuda',dtype=torch.float16)
    for path,part in [(base/'full.f16',data[:offsets[end]]),(folder/'extra.f16',data[offsets[end]:])]:
        part.copy_(torch.from_numpy(np.fromfile(path,dtype='f2').reshape(part.shape)))
    models={'attack':fit_window(data,offsets,'attack',folder,12000),
            'drum_focus':fit(data,offsets,k,folder,True,14000,end)}
    del data,part
    evaluate(root,models,folder,'expanded.csv')
