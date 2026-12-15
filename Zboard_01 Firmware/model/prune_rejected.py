"""Delete only verified, explicitly rejected downloads. Keep their ledger entries."""
import csv
import hashlib
import io
from pathlib import Path
import re
import sys

REJECTED={'weak','silent','duplicate','invalid','format'}


def rows(path):
    # Hold Windows file handles briefly so the producer can replace its snapshot.
    private=path.parent/'.state'/path.name
    if private.exists():
        path=private
    return list(csv.DictReader(io.StringIO(path.read_bytes().decode('utf-8-sig'))))


def remove(folder,records,keep,log,commit):
    folder=folder.resolve(strict=True)
    count=total=0
    for row in records:
        digest=row['sha1']
        if digest in keep or not re.fullmatch('[a-f0-9]{40}',digest):
            continue
        song=folder/(digest+'.mp3')
        if not song.is_file() or song.is_symlink() or song.resolve().parent!=folder:
            continue
        with song.open('rb') as f:
            if hashlib.file_digest(f,'sha1').hexdigest()!=digest:
                print('Retained checksum mismatch',digest,flush=True)
                continue
        paths=[song]
        pair=folder/(digest+'.npz')
        if pair.is_file() and not pair.is_symlink() and pair.resolve().parent==folder:
            paths.insert(0,pair)
        for path in paths:
            size=path.stat().st_size
            if commit:
                path.unlink()
                with log.open('a',encoding='utf8',newline='') as f:
                    csv.writer(f).writerow([folder.name,path.name,row['status'],size])
            total+=size
        count+=1
    return count,total


def prune(folder,commit=False,prior=False):
    lib=folder.resolve(strict=True)
    screen=rows(lib/'screening.csv')
    verified={r['sha1'] for r in rows(lib/'verified.csv')}
    keep={r['sha1'] for r in screen if r['status'] not in REJECTED}
    keep.update(r['sha1'] for r in rows(lib/'training.csv'))
    model=Path(__file__).resolve().parent
    keep.update(r['sha1'] for r in rows(model/'training-songs.csv'))
    rejected=[r for r in screen if r['status'] in REJECTED and r['sha1'] in verified]
    log=lib/'deleted.csv'
    n,size=remove(lib,rejected,keep,log,commit)
    if prior:
        # The original 50-track pilot has a final, reviewed 38-song manifest.
        pilot=rows(model/'candidates.csv')
        excluded=[dict(r,status='pilot-excluded') for r in pilot if r['sha1'] not in keep]
        if len(pilot)!=50 or len(excluded)!=12:
            raise ValueError('Pilot manifests changed, leave pilot files untouched')
        more=lib.parent/'more'
        if more.resolve().parent!=lib.parent or more.is_symlink():
            raise ValueError('Unexpected pilot folder')
        m,extra=remove(more,excluded,keep,log,commit)
        n+=m
        size+=extra
    return n,size


if __name__=='__main__':
    print(prune(Path(sys.argv[1]),commit='--delete' in sys.argv,prior='--pilot' in sys.argv))
