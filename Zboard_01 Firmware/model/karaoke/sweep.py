"""Joint retention-mask sweep. Only outputs and residuals influence model selection."""
from score import *
import torch, karaoke, torch.nn.functional as F
@torch.no_grad()
def sweep(net,x,gammas):
    z=karaoke.ms(torch.from_numpy(x.T[None]).cuda())
    spec=net.spec(F.pad(z,(1024,1024+(-len(x))%1024)))
    features=net.features(spec)
    with torch.autocast('cuda',dtype=torch.float16):
        mask=torch.cat([net.masks(features[:,:,max(0,i-24):i+1048])[:,:,min(i,24):min(i,24)+1024] for i in range(0,features.shape[2],1024)],2)
    keep=F.pad(mask.index_select(-1,net.idx),(0,1),value=1)
    for g in gammas:
        pred=net.synth(keep.pow(g)*spec)[0,:,:len(x)]
        yield torch.stack((pred[0]+pred[1],pred[0]-pred[1]),1).cpu().numpy()
def evaluate(net,name,tasks):
    print(name,flush=True)
    gammas=[1.,1.35,1.75,2.25,3.]
    results={}
    for i,task in enumerate(tasks):
        v,a=audio(task)
        x=v+a
        peak=np.max(abs(x))
        for g,y in zip(gammas,sweep(net,x*(30000/32768/peak),gammas)):
            y*=peak*32768/30000
            results.setdefault(str(g),[]).append([*task[:2],task[-1],*metrics(v,a,y)])
    for key,rows in results.items():
        summary(key,rows)
if __name__=='__main__':
    for name in sys.argv[2:]:
        net=karaoke.build()
        net.load_state_dict(torch.load(name+'.pt',weights_only=True))
        evaluate(net.eval(),name,list(cases(Path(sys.argv[1]))))
