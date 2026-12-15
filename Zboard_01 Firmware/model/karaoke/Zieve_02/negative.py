"""Instrument-only controls, simulated via quantized neural layers."""
from guard import *
@torch.inference_mode()
def main(root):
    cfg=json.loads(Path('release/selection.json').read_text())
    m=getnet(cfg['name'])
    net=wide();fn=legacy()
    records=[]
    for item in bench.items(work,root)[100:146]:
        _,a=audio(item)
        v,a,zv,z=bench.prepare(net,np.zeros_like(a),a,44100,'cuda')
        prior=fn(z,44100)
        mask=combined(net,z,44100,prior)
        x=feat(z,zv,prior,mask,44100)
        pred=m(x[None])
        corr=guarded(pred,z,44100,cfg['power'],3)
        raw=net.synth(z*mask)
        y=net.synth(z*mask*corr)
        old=bench.high(net,raw,44100);new=bench.high(net,y,44100)
        ratio=bench.db(old)-bench.db(new)
        active=old>old.mean()*.03
        records.append([item[0],item[1],float(bench.db(old.mean()/new.mean())),float(torch.quantile(ratio[active],.90)),float((ratio[active]>3).float().mean()*100)])
    with open('instrumental.csv','w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(['group','track','hf_loss','hf_loss90','above3']);w.writerows(records)
    x=np.array([r[2:] for r in records],float)
    print('median',np.median(x,axis=0),'worst',x.max(0))
if __name__=='__main__':main(Path(sys.argv[1]))
