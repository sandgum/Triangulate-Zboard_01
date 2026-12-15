"""Summarise captured ESP-EMU output, distinguishing CPU-work estimates from silicon timing."""
from pathlib import Path
from statistics import mean
import re,csv,json,math
def read(log,kind):
    rows=[]
    text=Path(log+'.log').read_text()
    assert 'ZBENCH_DONE' in text and 'ZCONFIG core=1 psram=16777216' in text
    for line in text.splitlines():
        if line.startswith(kind+' '):
            rows.append({k:float(v) for k,v in re.findall(r'(\w+)=([-.\d]+)',line)})
    return rows
def save(name,rows):
    with open(name+'.csv','w',newline='') as file:
        w=csv.DictWriter(file,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
rows=read('bench','ZHOP')
assert len(rows)==114
save('hops',rows)
summary=[]
for rate in [44100,48000]:
    r=[x for x in rows if x['rate']==rate]
    assert [x['hop'] for x in r]==list(range(-1,56))
    # The overlapping first analysis window can produce nonzero output at hop
    # 21. The stored desktop references start at the nominal 22-hop alignment.
    assert all(x['expected']==x['rms']==0 for x in r[1:22])
    print('pre-roll hop 21',rate,r[22]['rms'])
    a=r[45:];b=r[23:]
    avg=lambda key:mean(x[key] for x in a)
    ms=1024*1000/rate
    sim=avg('us')/1000
    snr=10*math.log10(sum(x['expected']**2 for x in b)/sum(x['err']**2 for x in b))
    assert len(a)==12 and snr>40 and r[0]['err']==0
    summary.append(dict(rate=rate,deadline_ms=ms,cycle_budget=ms*320000,instructions=avg('instructions'),mean_ms=sim,
        peak_ms=max(x['us'] for x in a)/1000,mean_ratio=sim/ms,over_budget=sum(x['us']>ms*1000 for x in a),
        original_ms=r[0]['us']/1000,last128_pct=100*avg('last128')/avg('cycles'),desktop_agreement_db=snr,
        stack_margin=min(x['stack'] for x in r)))
save('summary',summary)
pr=read('profile','ZHOP')
cost=read('profile','ZCOST')
assert len(cost)==56 and len(pr)==57
assert all(abs(x['rms']-y['rms'])<.01 for x,y in zip(pr,rows[:57]))
for q,x in zip(cost,pr[1:]):
    q['other']=x['cycles']-sum(q[k] for k in ['wide','highs','center'])
    q['cycles']=x['cycles']
save('profile',cost)
avg=lambda k:mean(x[k] for x in cost[-12:])
stats={k:avg(k) for k in cost[0] if k!='hop'}
stats.update({k+'_pct':100*avg(k)/avg('cycles') for k in ['center','wide','highs','other']})
stats['ideal_mb_s']=(avg('global_bytes')-65536)*48000/1024/1e6
stats['profile_pct_difference']=100*(avg('cycles')/(summary[-1]['mean_ms']*320000)-1)
Path('components.json').write_text(json.dumps(stats,indent=2))
print(*[{k:round(v,3) for k,v in r.items()} for r in summary],sep='\n')
print({k:round(v,3) for k,v in stats.items()})
