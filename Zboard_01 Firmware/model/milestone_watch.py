"""Event-driven retraining for a running local collection, with no chat polling."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from prune_rejected import prune,rows


def save(path,obj):
    draft=path.with_suffix('.tmp')
    draft.write_text(json.dumps(obj,indent=2),encoding='utf8')
    draft.replace(path)


def snapshot(target,records):
    if target.exists():
        if [r['sha1'] for r in rows(target)]!=[r['sha1'] for r in records]:
            raise RuntimeError('Accepted ledger changed order')
        return
    draft=target.with_suffix('.tmp')
    with draft.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    draft.replace(target)


def schedule(n,first,finished):
    return [k for k in range(first,n+1,100) if k not in finished]


def summary(dest):
    results=sorted((json.loads(p.read_text()) for p in dest.glob('batch-*/result.json')),
                   key=lambda x:x['songs'])
    if results:
        save(dest/'latest.json',results[-1])
        tmp=dest/'scores.tmp'
        with tmp.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(results[0]))
            writer.writeheader()
            writer.writerows(results)
        tmp.replace(dest/'scores.csv')
    return {r['songs'] for r in results}


def watch(lib,root,first):
    import msvcrt
    dest=lib/'automation'
    dest.mkdir(exist_ok=True)
    lock=(dest/'watch.lock').open('a+b')
    lock.seek(0)
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    state=dest/'status.json'
    finished=summary(dest)
    child=active=None
    retries={}
    failures=set()
    previous=None
    while True:
        try:
            worker=json.loads((lib/'worker.json').read_text())['state']
            ended=worker in ('paused','finished','failed')
            accepted=rows(lib/'training.csv')
            n=len(accepted)
            if n!=len({r['sha1'] for r in accepted}) or any(r['status']!='accepted' for r in accepted):
                raise ValueError('Invalid training ledger')
            checkpoint=lib/'.state'/'screening.csv'
            screened=(checkpoint if checkpoint.exists() else lib/'screening.csv').stat().st_mtime_ns
            if previous!=screened:
                count,total=prune(lib,commit=True)
                if count:
                    print('Deleted',count,'rejected songs',total,'bytes',flush=True)
                previous=screened
            if child is not None and child.poll() is not None:
                finished=summary(dest)
                if active not in finished:
                    retries[active]=retries.get(active,0)+1
                    print('Failed',active,'exit',child.returncode,flush=True)
                    if retries[active]>=3:
                        failures.add(active)
                child=active=None
            queued=schedule(n,first,finished|failures|{active})
            stop=(dest/'STOP').exists()
            if queued and child is None and not stop:
                active=queued.pop(0)
                out=dest/('batch-%04d'%active)
                out.mkdir(exist_ok=True)
                snapshot(out/'accepted.csv',accepted[:active])
                with (out/'run.log').open('a',encoding='utf-8') as log:
                    child=subprocess.Popen([sys.executable,'-u',str(Path(__file__).with_name('milestone_train.py')),
                                            str(lib),str(root),str(out)],stdout=log,stderr=subprocess.STDOUT,
                                            cwd=dest,creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                print('Started',active,child.pid,flush=True)
            done=child is None and (stop or ended and not queued)
            phase=('stopped' if stop else 'finished') if done else ('training or scoring' if child else 'waiting')
            save(state,dict(state=phase,accepted=n,active=active,queued=queued,completed=sorted(finished),
                            failed=sorted(failures),next_trigger=max(first,100*(n//100+1)) if not done else None,
                            collection=worker,updated=time.strftime('%Y-%m-%d %H:%M:%S')))
            if done:
                break
        except Exception:
            traceback.print_exc()
        time.sleep(15)
    lock.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library',type=Path)
    parser.add_argument('root',type=Path)
    parser.add_argument('--first',type=int,default=300)
    args=parser.parse_args()
    watch(args.library.resolve(),args.root.resolve(),args.first)
