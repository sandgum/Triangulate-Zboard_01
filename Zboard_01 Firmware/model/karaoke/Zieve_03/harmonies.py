"""Probe whether synthetic harmony stacks remain audible under a fixed mixture analysis."""
from measure import *
from tune import mod,options
from scipy.signal import resample_poly
def raise_voice(x):
    # Phase vocoder followed by a 5:4 pitch shift. This is a synthetic harmony.
    x=torch.from_numpy(x.copy()).cuda()
    win=torch.hann_window(2048,device='cuda')
    z=torch.stft(x,2048,256,window=win,return_complex=True)
    at=torch.arange(0,z.shape[1]-1,.8,device='cuda')
    k=at.long();w=at-k
    mag=(1-w)*z[:,k].abs()+w*z[:,k+1].abs()
    angle=(z[:,k+1]*z[:,k].conj()).angle()
    theta=torch.cat([z[:,:1].angle(),angle[:,:-1]],1).cumsum(1)
    y=torch.istft(torch.polar(mag,theta),2048,256,window=win,length=round(len(x)*1.25))
    return resample_poly(y.cpu().numpy(),4,5)[:len(x)]
@torch.inference_mode()
def main():
    torch.set_num_threads(2)
    net,process=backbone()
    model=loadfill('guard9')
    rows=[]
    for i,(name,v,a) in enumerate(female()):
        if i>=6:break
        shifted=raise_voice(v[:,0])
        for pan in [False,True]:
            b=np.stack([shifted,np.roll(shifted,799) if pan else shifted],1)
            b*=.55*v.std()/b.std()
            r=44100
            vv,aa,_,_=bench.prepare(net,v,a+b,r,'cuda')
            gain=float(30000/32768/abs(v+(a+b)).max())
            def spec(x):
                z=ms(torch.from_numpy(x.T.copy()[None]).cuda()*gain)
                return net.spec(F.pad(z,(H,H+(-len(x))%H)))
            lead,harmony,inst=map(spec,(v,b,a))
            mix=lead+harmony+inst
            mask=process(mix,r)
            x,op=synthesis(mix,mask,r)
            op,g=mod(mask,op,model(x[None])[0],options()['sustain'])
            def level(z):
                power=lambda x:net.synth(x).square().mean()
                return float(bench.db(power(render(z,mask,op,g))/power(z*mask)))
            rows.append([name,'wide' if pan else 'center',level(lead),level(harmony),level(inst)])
    with open('harmony.csv','w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(['recording','panning','lead_change_db','harmony_change_db','backing_change_db']);w.writerows(rows)
    print('median change lead harmony backing',np.median(np.array([r[2:] for r in rows]),0))
if __name__=='__main__':main()
