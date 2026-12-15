"""Choose active portions of verified studio stems for augmentation only."""
from pathlib import Path
from train import stems
from scipy.signal import resample_poly
import numpy as np,sys
def main(root):
    vocals,music,_,_=stems(root/'onair.zip')
    rng=np.random.default_rng(311)
    for group,clips in [('singers',vocals),('backings',music[:3])]:
        segments=[]
        n=144*1024
        for x in clips:
            for rate in [44100,48000]:
                y=x if rate==44100 else resample_poly(x,160,147,axis=0)
                parts=[y[k:k+n] for k in range(0,len(y)-n,n//2) if y[k:k+n:10].std()>.45*y[::10].std()]
                for j in rng.choice(len(parts),min(len(parts),52),replace=False):
                    segments.append(parts[j].T.astype('f2'))
        print(group,len(segments))
        np.save(group+'.npy',np.stack(segments),allow_pickle=False)
if __name__=='__main__':main(Path(sys.argv[1]))
