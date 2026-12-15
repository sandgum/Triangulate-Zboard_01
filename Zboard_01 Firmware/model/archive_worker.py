"""One bounded collection run. Re-running resumes from the verified ledgers."""
from pathlib import Path
import json
import os
import subprocess
import sys
import time


def main(root,folder,hours=12):
    scripts=Path(__file__).resolve().parent
    folder.mkdir(exist_ok=True,parents=True)
    pid=folder/'worker.pid'
    lock=pid.open('a+b')
    if os.name=='nt':
        import msvcrt
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()).encode())
    lock.flush()
    def status(state,**kwargs):
        print(state,kwargs,flush=True)
        (folder/'worker.json').write_text(json.dumps(dict(state=state,pid=os.getpid(),
            updated=time.strftime('%Y-%m-%d %H:%M:%S'),**kwargs),indent=2))
    marker=folder/'fetch.done'
    if marker.exists():
        marker.unlink()
    if (folder/'STOP').exists():
        status('paused')
        return
    with (folder/'fetch.log').open('a',encoding='utf8') as f, (folder/'label.log').open('a',encoding='utf8') as g:
        fetch=subprocess.Popen([sys.executable,'-u',str(scripts/'archive_fetch.py'),str(folder),
            '--limit','2500','--gib','20','--hours',str(hours)],stdout=f,stderr=subprocess.STDOUT)
        label=subprocess.Popen([sys.executable,'-u',str(scripts/'archive_label.py'),str(root),
            str(folder),'--wait',str(int(hours*3600)+300)],stdout=g,stderr=subprocess.STDOUT)
        status('running',download=fetch.pid,separator=label.pid)
        while fetch.poll() is None:
            if label.poll() not in (0,None):
                (folder/'STOP').touch()
                break
            time.sleep(5)
        fcode=fetch.wait()
        marker.touch()
        lcode=label.wait()
        state='failed' if fcode or lcode else ('paused' if (folder/'STOP').exists() else 'finished')
        status(state,download_exit=fcode,separator_exit=lcode)
    lock.close()


if __name__=='__main__':
    hours=float(sys.argv[3]) if len(sys.argv)>3 else 12
    if not 0<hours<=12:
        raise ValueError('Expected a positive collection window up to 12 hours')
    main(Path(sys.argv[1]),Path(sys.argv[2]),hours)
