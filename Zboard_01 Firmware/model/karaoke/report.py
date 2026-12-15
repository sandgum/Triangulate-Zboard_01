"""Summarise the same paired trials for all compiled candidates."""
from pathlib import Path
import csv
import numpy as np
def run():
    tables={}
    with open('summary.csv','w',newline='') as f:
        w=csv.writer(f)
        for key in ('full_mix_refined','balanced','strong'):
            with open(key+'.csv',encoding='utf8') as inp:
                r=csv.reader(inp)
                header=next(r)
                rows=list(r)
            if not tables:
                w.writerow(['trial','set','count',*header[3:],'reduced_error_tracks','lower_local_voice_tracks'])
                order=[row[:3] for row in rows]
            assert len(rows)==148 and order==[row[:3] for row in rows]
            numbers=np.asarray([row[3:] for row in rows],float)
            assert np.isfinite(numbers).all()
            tables[key]=numbers
            for name,indices in [('HTDemucs',range(100)),('Genre',range(100,146)),('Electronic',[i for i,r in enumerate(rows) if r[0]=='Electronica']),('True 44.1',[146]),('True 48',[147])]:
                selected=numbers[indices]
                change=selected-tables['full_mix_refined'][indices]
                w.writerow([key,name,len(indices),*np.median(selected,axis=0).round(3),
                            sum(change[:,0]<0),sum(change[:,3]<0)])
if __name__=='__main__':run()
