import sys,csv,numpy as np
from pathlib import Path
rows=[r for name in sys.argv[1:] for r in csv.DictReader(open(name+'-quality.csv'))]
groups=['all','Electronica','F9']
with open('statistics.csv','w',newline='') as out:
    w=csv.writer(out)
    w.writerow(['model','group','n','agreement_db_median','agreement_db_p05','absolute_level_change_median_db','voice_projection_median_db','voice_projection_p95_db','treble_rms_median_db','treble_rms_p95_db','treble_level_median_db'])
    for g in groups:
        for model in sorted(set(r['model'] for r in rows)):
            a=np.array([[float(r[k]) for k in list(r)[5:]] for r in rows if r['model']==model and (g=='all' or r['group']==g)])
            if len(a)==0:continue
            assert np.isfinite(a).all()
            med=np.median(a,0)
            metrics=[med[0],np.percentile(a[:,0],5),np.median(abs(a[:,1])),med[2],np.percentile(a[:,2],95),med[3],np.percentile(a[:,3],95),med[4]]
            w.writerow([model,g,len(a)]+metrics)
            print(model,g,len(a),*np.round(metrics,3))
