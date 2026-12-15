"""Compare spectral blends with the existing student on aligned backing waveforms."""
from score import *
import torch,karaoke
import torch.nn.functional as F
root,code,final=map(Path,sys.argv[1:4])
sys.path.insert(0,str(code))
import train,refine
train.set_resolution(2)
name=sys.argv[4]
old=refine.restore(final,name)
if name=='full_mix':
    old=refine.Refined(old).cuda()
    old.correct.load_state_dict(torch.load(final/(name+'.correction.pt'),weights_only=True))
    old.eval()
net=karaoke.build()
net.load_state_dict(torch.load('base16000.pt',weights_only=True))
net.eval()
@torch.no_grad()
def process(x,rate):
    z=karaoke.ms(torch.from_numpy(x.T[None]).cuda())
    spec=net.spec(F.pad(z,(1024,1024+(-len(x))%1024)))
    features=net.features(spec)
    with torch.autocast('cuda',dtype=torch.float16):
        mask=torch.cat([net.masks(features[:,:,max(0,i-24):i+1048])[:,:,min(i,24):min(i,24)+1024] for i in range(0,features.shape[2],1024)],2)
    keep=F.pad(mask.index_select(-1,net.idx),(0,1),value=1)
    a,b=spec[0].cpu().numpy()
    f=train.features(train.group_power(a),train.group_power(b),rate)
    m=old.margin
    inp=F.pad(torch.from_numpy(f).cuda(),(0,0,0,0,m,m))
    voice=torch.cat([old(inp[None,i:i+512+2*m])[0] for i in range(0,len(f),512)])
    prev=1-voice.index_select(-1,torch.tensor(np.repeat(np.arange(384),train.WIDTH),device='cuda'))
    for w,g,side in [(0.,1.55,0.),(.5,1.,1.),(.5,1.3,1.),(.5,1.6,1.),(.35,1.45,1.),(.35,1.85,1.4),(.60,1.85,1.45),(.35,2.3,1.7)]:
        k=torch.stack([((1-w)*prev+w*keep[0,0]).pow(g),keep[0,1].pow(side)],0)
        pred=net.synth(k*spec)[0,:,:len(x)]
        yield str((w,g,side)),torch.stack((pred[0]+pred[1],pred[0]-pred[1]),1).cpu().numpy()
def evaluate():
    results={}
    for i,task in enumerate(cases(root)):
        v,a=audio(task)
        x=v+a
        scale=30000/32768/np.max(abs(x))
        for label,y in process(x*scale,task[-1]):
            results.setdefault(label,[]).append([*task[:2],task[-1],*metrics(v,a,y/scale)])
        if (i+1)%25==0:print(i+1,flush=True)
    for k,r in results.items():summary(k,r)
if __name__=='__main__':evaluate()
