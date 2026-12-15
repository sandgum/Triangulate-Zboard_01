"""Use local Zieve_02 alignment-test PCM. Each frame stores dry, Wide 2, then Full."""
from pathlib import Path
import numpy as np,sys
root=Path(sys.argv[1])
with open('main/music.bin','wb') as out:
    for rate in [48000,44100]:
        x=np.fromfile(root/f'pair{rate}.pcm',dtype='<f4').reshape(-1,3,2)
        assert len(x)==6*rate
        x=x[:192*1024]
        assert np.isfinite(x).all() and x[:,0].std()>.001
        q=(x[:,[0,2],:]*32768).clip(-32768,32767).astype('<i2')
        q.tofile(out)
        print(rate,q.shape,q[:,0].std(),q[:,1].std())
