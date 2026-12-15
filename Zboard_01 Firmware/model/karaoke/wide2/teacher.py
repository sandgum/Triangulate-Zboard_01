"""Standalone CUDA inference for pcunwa/Mel-Band-Roformer-big, big_beta6x.
No checkpoint code or unsafe deserialisation is used. Stereo, 44100 Hz.
"""
import hashlib,math,time,sys
from pathlib import Path
import torch, numpy as np
from torch.nn import functional as F

SHA='e16d702f4e20f13d60b293541c1dea75cb4414a5846b36780e28ef70352a4e5c'
CHUNK=529200
RATE=44100
def bands():
    # Slaney mel spacing. Each group uses the full positive support of a triangle.
    end=15+np.log(22.05)*27/np.log(6.4)
    f=np.linspace(0,end,62)
    hz=np.where(f<=15,f*(200/3),1000*np.exp((f-15)*np.log(6.4)/27))
    bins=np.arange(1025)*44100/2048
    cells=[np.flatnonzero((bins>l)&(bins<r)) for l,r in zip(hz,hz[2:])]
    cells[0]=np.union1d([0],cells[0])
    cells[-1]=np.union1d(cells[-1],[1024])
    assert np.array_equal(np.unique(np.concatenate(cells)),np.arange(1025))
    return cells

class Teacher:
    def __init__(self,precision=torch.float16):
        ck=Path('big_beta6x.ckpt')
        with ck.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
        data=torch.load(ck,map_location='cpu',mmap=True,weights_only=True)
        assert sum(w.numel() for w in data.values())==427044996
        self.dtype=precision
        self.cells=bands()
        for i,c in enumerate(self.cells):
            assert 4*len(c)==len(data[f'band_split.to_features.{i}.0.gamma']),i
        self.w={k:v.to('cuda',dtype=precision,non_blocking=True) for k,v in data.items()}
        self.win=torch.hann_window(2048,device='cuda')
        self.index=torch.tensor(np.concatenate(self.cells),device='cuda',dtype=torch.long)
        self.count=torch.bincount(self.index).view(1,1,1025,1)
        self.rope={}
        for n in [1201,60]:
            freq=data['layers.0.0.layers.0.0.rotary_embed.freqs'].cuda()
            angle=(torch.arange(n,device='cuda')[:,None]*freq).repeat_interleave(2,-1)
            self.rope[n]=(angle.cos().to(precision),angle.sin().mul_(torch.tensor([-1.,1.],device='cuda').repeat(32)).to(precision))
        self.swap=torch.arange(64,device='cuda')^1

    def norm(self,x,name):
        return F.rms_norm(x,(x.shape[-1],),self.w[name+'.gamma'],eps=1e-12)
    def fc(self,x,name):
        return F.linear(x,self.w[name+'.weight'],self.w.get(name+'.bias'))
    def block(self,x,name):
        p=name+'.layers.0.0.'
        b,t,d=x.shape
        h=self.norm(x,p+'norm')
        gate=self.fc(h,p+'to_gates').sigmoid().unsqueeze(-1)
        q,k,v=self.fc(h,p+'to_qkv').view(b,t,3,8,64).permute(2,0,3,1,4).unbind(0)
        del h
        cos,sin=self.rope[t]
        def rotate(q):
            return torch.addcmul(q*cos,q.index_select(-1,self.swap),sin)
        y=F.scaled_dot_product_attention(rotate(q),rotate(k),v)
        del q,k,v
        out=(y.transpose(1,2)*gate).reshape(b,t,d)
        x=x+self.fc(out,p+'to_out.0')
        del out,y,gate
        p=name+'.layers.0.1.net.'
        h=F.gelu(self.fc(self.norm(x,p+'0'),p+'1'))
        x=x+self.fc(h,p+'4')
        return self.norm(x,name+'.norm')
    @torch.inference_mode()
    def __call__(self,pcm):
        b=pcm.shape[0]
        assert pcm.shape==(b,2,CHUNK)
        z=torch.stft(pcm.flatten(0,1),2048,441,window=self.win,return_complex=True)
        z=z.view(b,2,1025,-1).permute(0,3,2,1).contiguous()
        t=z.shape[1]
        groups=[]
        for i,c in enumerate(self.cells):
            prefix=f'band_split.to_features.{i}.'
            a=torch.view_as_real(z[:,:,c[0]:c[-1]+1]).flatten(-3)
            # Normalise in FP32 before converting low-energy bins to FP16.
            a=F.normalize(a,dim=-1)*math.sqrt(a.shape[-1])
            groups.append(self.fc(a.to(self.dtype)*self.w[prefix+'0.gamma'],prefix+'1'))
        x=torch.stack(groups,dim=2)
        del groups
        for i in range(12):
            x=self.block(x.transpose(1,2).reshape(-1,t,512),f'layers.{i}.0')
            x=self.block(x.view(b,60,t,512).transpose(1,2).reshape(-1,60,512),f'layers.{i}.1')
            x=x.view(b,t,60,512)
        y=[]
        for j in range(60):
            p=f'mask_estimators.0.to_freqs.{j}.0.'
            h=self.fc(x[:,:,j].contiguous(),p+'0').tanh()
            h=self.fc(h,p+'2').tanh()
            y.append(F.glu(self.fc(h,p+'4'),dim=-1))
        estimates=torch.view_as_complex(torch.cat(y,dim=-1).float().reshape(b,t,-1,2,2))
        mask=torch.zeros_like(z).index_add_(2,self.index,estimates)/self.count
        result=(z*mask).permute(0,3,2,1).reshape(2*b,1025,t)
        result[:,0]=0
        return torch.istft(result,2048,441,window=self.win,length=CHUNK).reshape(b,2,-1)

if __name__=='__main__':
    d=Path(sys.argv[1])
    t=Teacher()
    import soundfile as sf
    v,a=[sf.read(d/'heldout'/(s+'.wav'),dtype='float32')[0] for s in ('voice','backing')]
    v*=a.std()/v.std()*10**(-5/20)
    start=int(np.argmax([v[i:i+CHUNK].std() for i in range(0,len(v)-CHUNK,CHUNK)]))*CHUNK
    v,a=[torch.tensor(x[start:start+CHUNK].T.copy(),device='cuda') for x in (v,a)]
    for n in [1,1,2,3,4]:
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize(); before=time.perf_counter()
        try:
            data=torch.stack(([v+a,a,v,v+a])[:n])
            pred=t(data)
            torch.cuda.synchronize()
            print('batch',n,'s',round(time.perf_counter()-before,3),'GB',torch.cuda.max_memory_allocated()/1e9,
                  'voice SNR',float(20*torch.log10(v.std()/(pred[0]-v).std())),
                  'rms',pred.std((1,2)).tolist(), 'input',data.std((1,2)).tolist(),flush=True)
        except torch.cuda.OutOfMemoryError:
            print('memory bound at',n);break
