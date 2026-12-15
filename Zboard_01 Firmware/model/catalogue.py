"""Fetch only selected CC BY mixes and locally estimate aligned stems."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import shutil
from urllib.parse import quote
from urllib.request import urlopen
import time


def rows(path):
    for row in csv.DictReader(path.read_text(encoding='utf-8-sig').splitlines()):
        if not re.fullmatch(r'https?://creativecommons.org/licenses/by/[1-4]\.0/?',row['license'].strip()):
            continue
        if not re.fullmatch('[a-fA-F0-9]{40}',row['sha1']) or not re.fullmatch(r'[\w.-]+',row['identifier']):
            continue
        if row['filename'].lower().endswith('.mp3') and row['identifier'] not in ('.','..'):
            yield row


def download(folder,row):
    path=folder/(row['sha1']+'.mp3')
    if path.is_file():
        return
    url='https://archive.org/download/'+row['identifier']+'/'+quote(row['filename'],safe='')
    tmp=path.with_suffix('.part')
    try:
        with urlopen(url,timeout=45) as response, tmp.open('wb') as f:
            shutil.copyfileobj(response,f)
        with tmp.open('rb') as f:
            if hashlib.file_digest(f,'sha1').hexdigest()!=row['sha1']:
                raise ValueError('hash mismatch')
        tmp.replace(path)
        print('Verified',row['title'],flush=True)
    except Exception as exc:
        print('Skipped',row['identifier'],exc,flush=True)


def separate(root,folder,items,wait):
    import numpy as np
    from scipy.signal import resample_poly
    from isolated_audio import read_verified
    from teacher import load_teacher
    predict=load_teacher(root)
    pending={x['sha1']:x for x in items}
    deadline=time.monotonic()+wait
    while pending:
        for key,row in list(pending.items()):
            path=folder/(key+'.mp3')
            dest=folder/(key+'.npz')
            if dest.exists():
                del pending[key]
                continue
            if not path.exists():
                continue
            del pending[key]
            try:
                x,rate=read_verified(folder,row)
            except ValueError as exc:
                print('Skipped',key,str(exc),flush=True)
                continue
            if rate!=44100:
                x=resample_poly(x,44100,rate,axis=0)
            if x.shape[1]==1:
                x=np.repeat(x,2,axis=1)
            if len(x)<12*44100 or x.std()<.001:
                continue
            pred=predict(x)
            v=pred['vocals']
            ratio=v.std()/x.std()
            if not np.isfinite(ratio) or ratio<.09 or (x-v).std()/x.std()<.15:
                print('Weak or absent stem',row['title'],round(ratio,3),flush=True)
                continue
            np.savez(dest,voice=v.astype('f2'),backing=(x-v).astype('f2'))
            print('Paired',row['title'],round(ratio,3),flush=True)
        if time.monotonic()>=deadline or not pending:
            break
        time.sleep(3)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('folder',type=Path)
    ap.add_argument('manifest',type=Path)
    ap.add_argument('--fetch',action='store_true')
    ap.add_argument('--wait',type=int,default=0)
    a=ap.parse_args()
    a.folder.mkdir(exist_ok=True,parents=True)
    items=list({x['sha1']:x for x in rows(a.manifest)}.values())
    if a.fetch:
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda row:download(a.folder,row),items))
    else:
        separate(a.root,a.folder,items,a.wait)
