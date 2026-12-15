"""Summarise only compiled paths, across matched cases. Fail on missing or nonfinite data."""
from pathlib import Path
import csv,json,sys
import numpy as np
def report(d):
    def read(name):
        with (d/(name+'_measurements.csv')).open(encoding='utf8') as f:
            w=csv.reader(f);header=next(w);r=list(w)
        assert len(r)==148
        return header,[x[:3] for x in r],np.array([x[3:] for x in r],float)
    fields,meta,x=read('wide');_,m,y=read('next')
    assert m==meta and np.isfinite(x).all() and np.isfinite(y).all()
    assert x[:,-1].max()<2 and y[:,-1].max()<2
    groups={'100 teacher estimates':list(range(100)),'46 genre remixes':list(range(100,146)),'12 electronic remixes':[i for i,t in enumerate(m) if t[0]=='Electronica'],'Studio 44.1 kHz':[146],'Studio 48 kHz':[147]}
    assert len(groups['12 electronic remixes'])==12
    table=['| Material | Model | Vocal attenuation | Treble dip | Sudden dip | Over 3 dB | Residual | Treble vocal attenuation |','|---|---|---:|---:|---:|---:|---:|---:|']
    with (d/'comparison.csv').open('w',encoding='utf8',newline='') as f:
        wr=csv.writer(f)
        wr.writerow(['group','version',*fields[3:]])
        for g,ids in groups.items():
            for key,data in [('Wide',x),('Wide 2',y)]:
                z=np.median(data[ids],axis=0)
                wr.writerow([g,key,*z])
                table.append(f'| {g} | {key} | {-z[1]:.2f} | {z[5]:.2f} | {z[6]:.2f} | {z[7]:.1f}% | {z[0]:.2f} | {-z[10]:.2f} |')
            if len(ids)>1:print(g,'wins for residual, vocal, HF, jump',np.sum(y[ids]<x[ids],axis=0)[[0,1,5,6]])
    print('max rms',x[:,-1].max(),y[:,-1].max())
    print(*table,sep='\n')
    (d/'README.md').write_text(Path('notes.md').read_text(encoding='utf8').replace('TABLE_HERE','\n'.join(table)),encoding='utf8')
if __name__=='__main__':report(Path(sys.argv[1]))
