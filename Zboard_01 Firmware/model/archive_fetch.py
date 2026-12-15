"""Bounded Internet Archive music downloader. Only verified Jamendo originals."""
import argparse
import csv
import hashlib
import json
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import io
import os
from track_timeout import DeadlineWorker
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from archive_index import LICENSE, key, one, request

FIELDS='artist title identifier filename sha1 license group tags size'.split()
CAP=16*1024**2
RESERVE=45*1024**3


def save_csv(path,keys,records):
    # The private checkpoint remains authoritative even if a sheet viewer
    # holds the user-facing CSV open and Windows refuses atomic replacement.
    private=path.parent/'.state'
    private.mkdir(exist_ok=True)
    buf=io.StringIO(newline='')
    w=csv.DictWriter(buf,fieldnames=keys,extrasaction='ignore')
    w.writeheader()
    w.writerows(records)
    data=buf.getvalue().encode('utf8')
    for dest in (private/path.name,path):
        tmp=dest.with_suffix('.writing')
        for attempt in range(6):
            try:
                tmp.write_bytes(data)
                tmp.replace(dest)
                break
            except PermissionError:
                if dest==path:
                    print('CSV locked, public copy deferred',path.name,flush=True)
                    break
                if attempt==5:
                    raise
                time.sleep(.1*2**attempt)


def read_csv(path):
    private=path.parent/'.state'/path.name
    data=(private if private.exists() else path).read_bytes()
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def track(row):
    ident=row['identifier']
    if not re.fullmatch('jamendo-[0-9]+',ident):
        return
    data=request('https://archive.org/metadata/'+ident)
    meta=data['metadata']
    lic=one(meta.get('licenseurl'))
    if (meta.get('identifier')!=ident or 'jamendo-albums' not in [meta.get('collection')] and
            'jamendo-albums' not in (meta.get('collection') or []) or not LICENSE.fullmatch(lic)
            or lic!=row['licenseurl'] or data.get('is_dark') or meta.get('access-restricted-item')):
        return
    choices=[]
    for f in data['files']:
        name=f['name']
        if f.get('private') or not name.lower().endswith('.mp3') or '/' in name or '\\' in name:
            continue
        if 'licenseurl' in f and one(f['licenseurl'])!=lic:
            continue
        if not re.fullmatch('[0-9a-f]{40}',f.get('sha1','')):
            continue
        if not 450000<int(f.get('size',0))<=CAP:
            continue
        try:
            length=float(f.get('length',180))
        except (TypeError,ValueError):
            continue
        if not 80<=length<=480:
            continue
        artist=one(f.get('artist')) or row['creator']
        title=one(f.get('title')) or row['title']
        if key(artist) in {'onair','onairmusic','joshwoodward','kevinmacleod','holiznacc0'}:
            continue
        if re.search(r'instrumental|karaoke|free beat|a ?capp?ella|meditation|podcast|intro\b|outro\b|backing track|under my skin|here lies',name+' '+title,re.I):
            continue
        choices.append((abs(length-210),name,dict(artist=artist,title=title,identifier=ident,
            filename=name,sha1=f['sha1'],license=lic,group=row['group'],tags=row['tags'],size=int(f['size']))))
    if choices:
        return min(choices,key=lambda c:c[:2])[2]


def fetch(folder,row):
    path=folder/(row['sha1']+'.mp3')
    def valid(p):
        with p.open('rb') as f:
            return p.stat().st_size==row['size'] and hashlib.file_digest(f,'sha1').hexdigest()==row['sha1']
    if path.exists() and valid(path):
        return
    url='https://archive.org/download/'+row['identifier']+'/'+quote(row['filename'],safe='')
    tmp=path.with_suffix('.'+row['identifier']+'.part')
    req=Request(url,headers={'User-Agent':'ZboardAudioCorpus/1.0 (local music separation research)'})
    with urlopen(req,timeout=20) as response,tmp.open('wb') as out:
        remaining=row['size']+1
        while remaining>0:
            chunk=response.read(min(262144,remaining))
            if not chunk:
                break
            out.write(chunk)
            remaining-=len(chunk)
    if not valid(tmp):
        raise ValueError('size or SHA-1 mismatch')
    tmp.replace(path)


def network_worker(folder):
    def handle(item):
        action,row=item
        if action=='metadata':
            return track(row)
        fetch(folder,row)
        return True
    return handle


def run(folder,limit,budget,hours):
    stop=time.monotonic()+hours*3600
    folder.mkdir(parents=True,exist_ok=True)
    prior=read_csv(Path(__file__).with_name('candidates.csv'))
    out=folder/'verified.csv'
    good=read_csv(out) if out.exists() else []
    total=sum(int(r['size']) for r in good)
    known={r['sha1'] for r in good+prior}
    titles={(key(r['artist']),key(r['title'])) for r in good+prior}
    done={r['identifier'] for r in good+prior}
    todo=[r for r in read_csv(folder/'albums.csv') if r['identifier'] not in done and
          re.fullmatch('jamendo-[0-9]+',r['identifier'])]
    # Only three requests in flight. Each completion frees its own slot.
    workers=[DeadlineWorker(network_worker,folder) for _ in range(3)]
    active={}
    todo=iter(todo)
    exhausted=False
    checked=0
    reserved=0
    save_csv(out,FIELDS,good)
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            while True:
                stopping=(time.monotonic()>=stop or (folder/'STOP').exists() or
                          shutil.disk_usage(folder).free<RESERVE+6*CAP)
                for worker in workers:
                    if stopping or exhausted or len(good)+len(active)>=limit or total+CAP>budget:
                        break
                    if any(job[0] is worker for job in active.values()):
                        continue
                    row=next(todo,None)
                    if row is None:
                        exhausted=True
                        break
                    active[pool.submit(worker.call,('metadata',row),30)]=(worker,'metadata',row)
                    time.sleep(.15)
                if not active:
                    break
                ready,_=wait(active,return_when=FIRST_COMPLETED)
                for task in ready:
                    worker,phase,row=active.pop(task)
                    if phase=='audio':
                        reserved-=int(row['size'])
                    try:
                        value=task.result()
                    except Exception as exc:
                        print('Skipped',phase,row['identifier'],str(exc)[:200],flush=True)
                        if phase=='audio':
                            part=folder/(row['sha1']+'.'+row['identifier']+'.part')
                            if part.is_file() and not part.is_symlink():
                                try:
                                    part.unlink()
                                except OSError:
                                    pass
                        continue
                    if phase=='metadata':
                        checked+=1
                        if stopping or not value or value['sha1'] in known:
                            continue
                        pair=(key(value['artist']),key(value['title']))
                        if pair in titles or total+reserved+value['size']>budget:
                            continue
                        known.add(value['sha1'])
                        titles.add(pair)
                        reserved+=value['size']
                        active[pool.submit(worker.call,('audio',value),90)]=(worker,'audio',value)
                    else:
                        total+=int(row['size'])
                        good.append(row)
                        save_csv(out,FIELDS,good)
                        print('verified',len(good),'checked',checked,'MiB',total//2**20,flush=True)
    finally:
        for worker in workers:
            worker.close()
    print('Finished',len(good),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--limit',type=int,default=2500)
    p.add_argument('--gib',type=float,default=20)
    p.add_argument('--hours',type=float,default=12)
    a=p.parse_args()
    run(a.folder,a.limit,int(a.gib*2**30),a.hours)
