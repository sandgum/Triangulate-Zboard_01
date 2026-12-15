"""Delayed mask sweep with finer frequency grids, at similar work per second."""
from pathlib import Path
import sys
import torch
import numpy as np
import train
from recurrent import prepare
from windowed import CONFIG, fit
from temporal import evaluate

if __name__=='__main__':
    root,out=map(Path,sys.argv[1:3])
    for k in (2,4):
        train.set_resolution(k)
        folder=out/str(train.N)
        folder.mkdir(exist_ok=True)
        cache=folder/'full.f16'
        print('FFT',train.N,flush=True)
        if not cache.with_suffix('.npy').exists():
            prepare(root,cache,'all')
        offsets=np.load(cache.with_suffix('.npy'))
        data=torch.from_numpy(np.fromfile(cache,dtype='f2').reshape(-1,len(train.BINS),34)).cuda()
        assert len(data)==offsets[-1]
        models={name:fit(data,offsets,name,folder) for name in ('attack','phrase')}
        del data
        evaluate(root,models,folder)
