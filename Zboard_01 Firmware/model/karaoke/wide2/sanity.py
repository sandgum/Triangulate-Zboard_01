from refit import *
from wide import Wide
import refit
torch.set_num_threads(4)
if __name__=='__main__':
    root=Path(sys.argv[2])
    p=ledger(Path(sys.argv[1]),root)
    model=Wide()
    model.load_state_dict(torch.load("wide12000.pt",map_location="cpu",weights_only=True))
    batch,rate=tiles((p[0],0))
    batch=torch.from_numpy(batch[:B])
    real,bg=[torch.from_numpy(np.load(f+'.npy')) for f in ('singers','backings')]
    refit.batch_aug=torch.zeros(B,1,1,dtype=torch.bool)
    refit.batch_aug[::3]=True
    v,a=augment(batch,rate,real,bg)
    loss,metrics=objective(model,v,a,torch.full((B,1,1,1),float(rate)),.165)
    loss.backward()
    print('loss',loss.item(),metrics,'gradient',torch.nn.utils.clip_grad_norm_(model.parameters(),1.))
    print('ok')
