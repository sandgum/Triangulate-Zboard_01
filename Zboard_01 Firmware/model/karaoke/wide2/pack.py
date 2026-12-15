"""Export folded, output-channel symmetric signed quantized weights to a raw blob."""
from pathlib import Path
import argparse, json
import torch,numpy as np
from torch import nn
from wide import Wide

def folded(net):
    for key,m in net.named_modules():
        if not isinstance(m,nn.Conv2d):continue
        block=net.get_submodule(key.rsplit('.',1)[0]) if '.' in key else None
        if isinstance(block,nn.Sequential):
            bn=block[int(key.split('.')[-1])+1]
            assert isinstance(bn,nn.BatchNorm2d)
            yield key,torch.nn.utils.fusion.fuse_conv_bn_eval(m,bn)
        else:
            yield key,m

def pack(checkpoint,stem,bits):
    net=Wide().eval()
    net.load_state_dict(torch.load(checkpoint,weights_only=True,map_location='cpu'))
    layers={}
    total_macs=0
    with open(stem+'.bin','wb') as f:
        for key,m in folded(net):
            co,ci,kt,kf=m.weight.shape
            w=m.weight.detach().numpy().transpose(2,3,1,0).copy().reshape(-1,co)
            b=m.bias.detach().numpy()
            limit=(1<<(bits-1))-1
            s=np.maximum(np.abs(w).max(0),1e-20)/limit
            q=np.rint(w/s).clip(-limit,limit).astype('i1').ravel()
            if bits==4:q=((q[::2]&15)|((q[1::2]&15)<<4)).astype('u1')
            outputs={'enc1':128,'enc2':32,'enc3':16,'blocks':16,'dec1':16,'dec2':32,'out':128}
            total_macs+=w.size*outputs.get(key.split('.')[0],1)
            layers[key]=dict(shape=list(m.weight.shape),weight=f.tell(),scale=f.tell()+q.nbytes,bias=f.tell()+q.nbytes+s.nbytes)
            q.tofile(f);s.tofile(f);b.tofile(f)
        print(stem,'bytes',f.tell(),'macs_per_hop',total_macs,'macs_48k',total_macs*48000//1024,flush=True)
    Path(stem+'.json').write_text(json.dumps(dict(bits=bits,layers=layers),indent=2))
    return load(stem)

def load(stem,act=False):
    net=Wide().eval()
    meta=json.loads(Path(stem+'.json').read_text())
    raw=Path(stem+'.bin').read_bytes()
    with torch.no_grad():
        for name,m in list(net.named_modules()):
            if isinstance(m,nn.BatchNorm2d):
                parent,i=name.rsplit('.',1)
                net.get_submodule(parent)[int(i)]=nn.Identity()
        for name,m in net.named_modules():
            if not isinstance(m,nn.Conv2d):continue
            row=meta['layers'][name]
            co,ci,kt,kf=row['shape']
            read=lambda k:np.frombuffer(raw,'<f4',co,row[k])
            w=np.frombuffer(raw,'i1',row['scale']-row['weight'],row['weight'])
            if meta['bits']==4:w=np.stack([(w<<4)>>4,w>>4],-1).ravel()
            m.weight.copy_(torch.from_numpy((w.reshape(kt,kf,ci,co)*read('scale')).transpose(3,2,0,1)))
            m.bias=nn.Parameter(torch.from_numpy(read('bias').copy()))
            if act:
                def hook(layer,args):
                    x=args[0].float()
                    scale=x.abs().amax((1,3),keepdim=True).clamp_min(1e-8)/127
                    return ((x/scale).round().clamp(-127,127)*scale,)
                m.register_forward_pre_hook(hook)
    return net
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('input');ap.add_argument('stem');ap.add_argument('bits',type=int,choices=(4,8))
    a=ap.parse_args()
    pack(a.input,a.stem,a.bits)
