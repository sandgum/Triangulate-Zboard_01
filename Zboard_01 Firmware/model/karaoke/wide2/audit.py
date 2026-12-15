"""Reconstruct original waveforms, then compare teacher decisions by track and 1s block."""
from relabel import *
from concurrent.futures import ThreadPoolExecutor
def one(item):
    source,p,seconds,genre=item
    with np.load(p,allow_pickle=False) as d:
        v=d['voice'].astype('f')
        x=d['backing'].astype('f')+v
    v2=np.load(Path('labels')/(p.stem+'.npy')).astype('f')
    assert np.isfinite(v2).all()
    power=lambda a:np.mean(a.reshape(seconds,-1)**2,axis=1,dtype=np.float64)
    px,pv,p2=map(power,[x,v,v2])
    rms=lambda e:np.sqrt(e.mean()/max(px.mean(),1.e-10))
    act=px>.02*px.mean()
    old=act&(pv>.075*px)
    new=act&(p2>.075*px)
    verylow=act&(p2<.0025*px)
    return [p.stem,source,genre,seconds,rms(pv),rms(p2),rms(power(v2-v)),int(old.sum()),int(new.sum()),int((old&verylow).sum()),int((new&(pv<.0025*px)).sum())]
def main(work,root):
    data=ledger(work,root)
    with ThreadPoolExecutor(3) as threads:
        rows=list(threads.map(one,data))
    with open('audit.csv','w',newline='') as fp:
        writer=csv.writer(fp)
        writer.writerow('id source group seconds old_voice_rms_ratio new_voice_rms_ratio disagreement_rms_ratio old_active_seconds new_active_seconds old_on_new_quiet new_on_old_quiet'.split())
        writer.writerows(rows)
    for g in ['all','electronic','song','vocal','pilot','finished']:
        a=np.asarray([r[3:] for r in rows if g=='all' or r[2]==g])
        print(g,len(a),'seconds',a[:,0].sum(),'rms ratios',np.median(a[:,1:4],axis=0).round(3),'active plus disagreements',a[:,4:].sum(axis=0),'new under .05',sum(a[:,2]<.05),flush=True)
if __name__=='__main__':main(*map(Path,sys.argv[1:3]))
