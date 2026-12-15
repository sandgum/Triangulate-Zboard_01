"""Summarise matched tests. Run in the karaoke scratch folder with the quantization folder as argument."""
import csv,sys
from pathlib import Path
import numpy as np
d=Path('stable')
q=Path(sys.argv[1])
def load(path):
    with path.open(encoding='utf-8-sig') as f:
        data=list(csv.reader(f))[1:]
    assert len(data)==148
    return [r[:3] for r in data],np.array([r[3:] for r in data],float)
def summary():
    pairs=[('Balanced','balanced.csv','balanced'),('Steady','steady.csv','steady'),
           ('Wide INT8',q/'c_scores.csv','int8'),('Strong','strong.csv','strong')]
    keys,old=load(d/'guard-balanced.csv')
    sets={'HTDemucs':range(100),'Genre':range(100,146),'Electronic':[i for i,r in enumerate(keys) if r[0]=='Electronica'],
          'True stems 44.1':[146],'True stems 48':[147]}
    assert len(sets['Electronic'])==12
    with (d/'comparison.csv').open('w',newline='') as out:
        w=csv.writer(out)
        w.writerow(['model','set','n','backing_loss_90th_db','sudden_drop_90th_db','windows_down_over_3dB_pct',
                    'surviving_vocal_db','compiled_residual_db','fewer_deep_dips_tracks','smaller_abrupt_drop_tracks'])
        for mode,compiled,mask in pairs:
            k1,v=load(d/('guard-'+mask+'.csv'))
            k2,c=load(Path(compiled))
            assert keys==k1==k2
            error=np.abs(c[:,0]-v[:,0])
            print(mode,'resynthesis abs dB median/max',np.round([np.median(error),error.max()],4))
            for name,indices in sets.items():
                m=v[indices];b=old[indices]
                vals=np.median(m,axis=0)
                w.writerow([mode,name,len(m),*np.round(vals[[2,4,5,1]],3),
                            round(np.median(c[indices,0]),3),int((m[:,5]<b[:,5]).sum()),int((m[:,4]<b[:,4]).sum())])
if __name__=='__main__':summary()

