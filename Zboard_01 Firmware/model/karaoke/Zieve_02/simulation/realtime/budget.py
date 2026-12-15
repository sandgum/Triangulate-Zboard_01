"""Extract measured compute and compare with explicit system scheduling scenarios."""
from pathlib import Path
from statistics import mean
import csv,re,math

def write(name,rows):
    with open(name+'.csv','w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

def numbers(s):
    return {k:float(v) for k,v in re.findall(r'(\w+)=([-.\d]+)',s)}

text=Path('extended.log').read_text()
assert 'ZBENCH_DONE' in text and 'ZCHECK kernels=14 rows=60' in text
assert 'ZCONFIG core=1 psram=16777216' in text and 'ZISA expect=-2560 result=-2560' in text
quiet,loaded=text.split('ZPASS loaded=0')[1].split('ZPASS loaded=1')
pressure=numbers(re.search(r'ZLOAD .*',loaded).group())
cpu0=pressure['busy_us']/pressure['elapsed_us']
assert .72<cpu0<.78
mem=[dict(stage=x.split()[1].split('=')[1],**numbers(x)) for x in text.splitlines() if x.startswith('ZMEM ')]
assert mem[-1]['low_ext']>5*1024**2 and mem[-1]['low_int']>0
write('memory',mem)
rows=[];summ=[];cases=[]
baseline={int(r['rate']):r for r in csv.DictReader(open('scalar.csv'))}
for rate in (44100,48000):
    for busy,part in enumerate((quiet,loaded)):
        def get(tag):
            return [numbers(s) for s in part.splitlines() if s.startswith(tag+' rate='+str(rate)+' ')]
        run=get('ZHOP')
        assert [r['hop'] for r in run]==list(range(-1,192))
        cost=get('ZCOST')
        assert len(cost)==192
        for r,z in zip(run[1:],cost):
            assert r['hop']==z['hop']
            rows.append(dict(loaded=busy,**(r|z)))
        warm=rows[-148:]  # same warm-up as the original benchmark
        avg=lambda k:mean(r[k] for r in warm)
        deadline=1024000/rate
        sim=avg('us')/1000
        if not busy:
            assert all(x['expected']==x['rms']==0 for x in run[1:22]) and run[0]['err']==0
            snr=10*math.log10(sum(x['expected']**2 for x in run[23:])/sum(x['err']**2 for x in run[23:]))
            assert math.isfinite(snr) and snr>0
        else:
            assert run[0]['err']>0 and avg('rms')>0
        entry=dict(rate=rate,loaded=busy,core0_duty_pct=cpu0*100 if busy else 0,deadline_ms=deadline,
                   mean_ms=sim,peak_ms=max(r['us'] for r in warm)/1000,original_ms=run[0]['us']/1000,
                   last128_ms=avg('last128')/320000,seven_descriptors_ms=896000/rate,over_deadline=sum(r['us']>1000*deadline for r in run[1:]),
                   agreement_db='' if busy else snr,vs_scalar='' if busy else float(baseline[rate]['mean_ms'])/sim,
                   stack_min=min(r['stack'] for r in run),instructions=avg('instructions'))
        for k in ['center','wide','highs']:entry[k+'_ms']=avg(k)/320000
        entry['other_ms']=sim-sum(entry[k+'_ms'] for k in ('center','wide','highs'))
        summ.append(entry)
        print(rate,busy,*(f'{k}={v:.3f}' for k,v in entry.items() if isinstance(v,float) and k not in ['instructions','stack_min']))
        if busy:
            # CPU0 stays assigned to the system. Fractions below reserve time on core 1.
            for mode,spill in [('ideal',0),('A2DP+BLE',.15),('WiFi+BLE',.20),('A2DP+WiFi+BLE',.30)]:
                wait=1.0 if spill else 0
                available=deadline*(1-spill)-wait
                cases.append(dict(rate=rate,scenario=mode,reserve_pct=100*spill,yield_ms=wait,budget_ms=available,
                    render_ms=sim,all_peak_ms=max(r['us'] for r in run[1:])/1000,
                    peak_margin_ms=available-max(r['us'] for r in run[1:])/1000,
                    late=sum(r['us']>1000*available for r in run[1:]),trials=len(run)-1))
write('hops',rows)
write('timing',summ)
write('scenarios',cases)
assert all(x['late']==0 for x in cases)
