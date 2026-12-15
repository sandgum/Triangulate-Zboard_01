"""Export bounded, local stereo restoration MLP."""
import sys
import torch
from pathlib import Path
def write(src,out):
    state=torch.load(src,map_location='cpu',weights_only=True)
    with open(out,'w',newline='\n') as f:
        print('// Vocal-active backing correction. See model/karaoke/stable/README.md.',file=f)
        for i,key in enumerate(('0.weight','0.bias','2.weight','2.bias')):
            w=state['layers.'+key].flatten().numpy()
            print('static const float restore_'+('w0','b0','w1','b1')[i]+'['+str(len(w))+'] = {',file=f)
            for j in range(0,len(w),8):print('    '+','.join('%.9ef'%v for v in w[j:j+8])+',',file=f)
            print('};',file=f)
if __name__=='__main__':write(*sys.argv[1:])
