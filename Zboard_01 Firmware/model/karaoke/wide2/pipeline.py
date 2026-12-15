"""Autonomous local runner. Wait for a complete manifest and release GPU between jobs."""
import sys,json,subprocess,time,csv
from pathlib import Path
work,root=map(Path,sys.argv[1:3])
def run(name,cmd):
    print('starting',name,time.ctime(),flush=True)
    with open(name+'.log','a',encoding='utf8') as f:
        subprocess.run([sys.executable,'-u',*cmd],stdout=f,stderr=subprocess.STDOUT,check=True)
    print('finished',name,time.ctime(),flush=True)
def wait():
    while True:
        if Path("PAUSE").exists():raise SystemExit('Paused')
        status=json.loads(Path('progress.json').read_text())
        if status['done']==status['total']==1443 and Path('labels.csv').exists():
            with open('labels.csv') as f:rows=list(csv.DictReader(f))
            if len(set(x['id'] for x in rows))==1443:
                assert sum(int(x['seconds']) for x in rows)==86910
                break
        if time.time()-Path('progress.json').stat().st_mtime>600:raise RuntimeError('Relabelling stalled')
        time.sleep(15)
    time.sleep(6)
wait()
run('training',['refit.py',work,root])
run('recheck',['recheck.py',root])
run('benchmark',['benchmark.py',work,root])
print('complete',flush=True)
