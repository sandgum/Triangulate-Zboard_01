"""Fold batch normalization and store weights in the streaming kernel's traversal order."""
from pathlib import Path
import sys, torch, numpy as np
from karaoke import Karaoke
def export(name,output):
    net=Karaoke()
    net.load_state_dict(torch.load(name,map_location='cpu',weights_only=True))
    net.eval()
    with open(output,'w',newline='\n') as f:
        print('// Stereo karaoke student. See model/karaoke/README.md for provenance.',file=f)
        def emit(key,x):
            a=x.detach().cpu().numpy().ravel()
            assert np.isfinite(a).all()
            print('static const float',key+'['+str(len(a))+'] = {',file=f)
            for i in range(0,len(a),8):
                print('    '+','.join('%.9ef'%v for v in a[i:i+8])+',',file=f)
            print('};',file=f)
        for key,m in net.named_modules():
            if isinstance(m,torch.nn.Sequential):
                layer=torch.nn.utils.fusion.fuse_conv_bn_eval(m[0],m[1])
            elif key=='out':layer=m
            else:continue
            emit('kw_'+key.replace('.','_'),layer.weight.permute(2,3,1,0))
            emit('kb_'+key.replace('.','_'),layer.bias)
if __name__=='__main__':export(*sys.argv[1:])
