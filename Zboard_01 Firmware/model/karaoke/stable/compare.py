from duck import *
class Curve(nn.Module):
    def __init__(self,m,p,g,s,t):super().__init__();self.params=m,p,g,s,t
    def forward(self,x,f):
        m,p,g,s,t=self.params
        a,b,c=x.unbind(2)
        k=(1-m)*a+m*b
        # Avoid boosting during passages that need no attenuation.
        act=((1-f[...,12])*5).clamp(0,1)
        return torch.stack((k**p*(1+(g-1)*act),c**s*(1+(t-1)*act)),2)
@torch.no_grad()
def go(root):
    cfg=[(.35,1.75,1.17,1.,1.12),(.35,2.,1.22,1.3,1.13),(.4,1.85,1.25,1.,1.2),(.35,1.75,1.2,.8,1.25),(.4,1.9,1.32,1.,1.24),(.35,2.1,1.33,1.3,1.22)]
    models={str(i):Curve(*p) for i,p in enumerate(cfg)}
    records={k:[] for k in ['balanced','strong',*models]}
    for i,task in enumerate(cases(root)):
        metrics=evaluate(task,i,models)
        for name,data in zip(records,metrics):records[name].append([*task[:2],task[-1],*data])
    for k in models:print(k,cfg[int(k)])
    summary(records)
if __name__=='__main__':go(Path(sys.argv[1]))
