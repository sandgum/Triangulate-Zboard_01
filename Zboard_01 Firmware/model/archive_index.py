"""Build a diverse, auditable local queue of Internet Archive albums."""
from pathlib import Path
import csv
import hashlib
import json
import re
import sys
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode

LICENSE=re.compile(r'https?://creativecommons\.org/(?:licenses/by/[1-4]\.0|licenses/by/2\.5|publicdomain/zero/1\.0)/?$',re.I)
SYNTH={'electropop','synthpop','synthwave','synthrock','electrorock','synth','synthesizer',
       'edm','electrohouse','trance','house','eurodance','dance','disco','electro','electronic','electronica','techno','dubstep','drumandbass'}
SING={'vocals','vocal','singing','vocalist','femalevocal','malevocal','singersongwriter','femalevocals','malevocals','singer','songwriter','voix','cancion','chanson','chant','voz','canto','sung'}
SONG={'rap','hiphop','rnb','indie','pop','soul','rock','indierock','poprock','country','reggae','reggaeton','folk','blues','funk','metal','punk','alternativerock','alternative','gospel','latin','acoustic','ballad','ska','jazz','afrobeat','dancehall'}
SKIP={'instrumental','instrumentals','karaoke','spokenword','audiobook','meditation','podcast','speech','fieldrecording','soundeffects','acapella','acappella','backingtrack','beats','samples','loops','interview','publicdomainmusic'}
COLUMNS=['identifier','creator','title','licenseurl','group','tags']


def key(x):
    return re.sub(r'[\W_]+','',str(x).casefold())


def one(x):
    if isinstance(x,list):
        return x[0] if len(x)==1 else ''
    return str(x or '').strip()


def request(url):
    for i in range(3):
        try:
            req=Request(url,headers={'User-Agent':'ZboardAudioCorpus/1.0 (local music separation research)'})
            with urlopen(req,timeout=40) as f:
                return json.load(f)
        except Exception:
            if i==2:
                raise
            time.sleep(3*(i+1))


def search(folder,name,query):
    page=1
    # Advanced Search limits one query to its first 10,000 results.
    while page<=10:
        cache=folder/f'{name}-{page}.json'
        if not cache.exists():
            params={'q':query,'fl[]':'identifier,creator,title,licenseurl,subject','sort[]':'identifier asc',
                    'rows':1000,'page':page,'output':'json'}
            result=request('https://archive.org/advancedsearch.php?'+urlencode(params))
            if 'response' not in result:
                raise RuntimeError(str(result)[:400])
            data=result['response']
            cache.write_text(json.dumps(data),encoding='utf8')
            time.sleep(1)
        else:
            data=json.loads(cache.read_text(encoding='utf8'))
        print(name,page,len(data['docs']),data['numFound'],flush=True)
        yield from data['docs']
        if page*1000>=data['numFound'] or not data['docs']:
            break
        page+=1


def index(folder):
    folder.mkdir(exist_ok=True,parents=True)
    old=list(csv.DictReader(Path(__file__).with_name('candidates.csv').read_text(encoding='utf-8-sig').splitlines()))
    seen={row['identifier'] for row in old}
    artists={key(row['artist']) for row in old}|{'joshwoodward','onair','onairmusic','kevinmacleod','holiznacc0'}
    terms=['licenses/by/'+ver for ver in ['1.0','2.0','2.5','3.0','4.0']]+['publicdomain/zero/1.0']
    lic='('+' OR '.join('licenseurl:"'+scheme+'://creativecommons.org/'+term+'/"'
                        for term in terms for scheme in ['http','https'])+')'
    tags=' OR '.join('subject:"'+t+'"' for t in sorted(SING|{'electropop','synthpop','synthwave'}))
    jam='collection:jamendo-albums AND '+lic
    queries={'jam':jam,'other':'mediatype:audio AND NOT collection:jamendo-albums AND '+lic+' AND ('+tags+')'}
    tail=folder/'jam-10.json'
    if tail.exists():
        last=json.loads(tail.read_text(encoding='utf8'))['docs'][-1]['identifier']
        if re.fullmatch('jamendo-[0-9]+',last):
            queries['tail']=jam+' AND identifier:['+last+' TO *]'
    records=[]
    for name,query in queries.items():
        try:
            for doc in search(folder,name,query):
                ident=doc['identifier']
                if ident in seen or not re.fullmatch(r'[a-zA-Z0-9_-][\w.-]*',ident):
                    continue
                artist=one(doc.get('creator'))
                title=one(doc.get('title'))
                license_url=one(doc.get('licenseurl'))
                if not artist or key(artist) in artists or not LICENSE.fullmatch(license_url):
                    continue
                subjects=doc.get('subject',[])
                if not isinstance(subjects,list):
                    subjects=[subjects]
                labels={key(t) for text in subjects for t in re.split('[,;|]',text)}
                labels-={'','album','single','ep'}
                if labels&SKIP or re.search(r'\b(instrumental|karaoke|podcast|acapella|lecture|audiobook|free beat|sermon|sound effects)\b',title,re.I):
                    continue
                if labels&SYNTH:
                    group='electronic'
                elif labels&SONG:
                    group='song'
                elif labels&SING:
                    group='vocal'
                else:
                    continue
                rank=0 if labels&SING else 1 if labels&{'electropop','synthpop','synthrock','pop','rap','hiphop','reggae','rock','soul','rnb','country','punk','indie'} else 2
                if name=='other' and (not labels&(SYNTH|SONG) or len(labels)>18 or
                        re.search('mixset|dj set|podcast|radio show|remix pack|top hits|compilation|bootleg',title,re.I)):
                    continue
                seen.add(ident)
                records.append((rank,[ident,artist,title,license_url,group,'|'.join(sorted(labels))]))
            if name=='jam' and 'tail' not in queries and tail.exists():
                # Repeat once to include the remaining identifier range.
                last=json.loads(tail.read_text(encoding='utf8'))['docs'][-1]['identifier']
                if re.fullmatch('jamendo-[0-9]+',last):
                    return index(folder)
        except Exception as error:
            print(name,repr(error),flush=True)
    records.sort(key=lambda x:(x[0],hashlib.sha1(x[1][0].encode()).hexdigest()))
    buckets={g:[] for g in ('electronic','vocal','song','repeat')}
    for rank,row in records:
        artist=key(row[1])
        if artist in artists:
            buckets['repeat'].append(row)
        else:
            buckets[row[4]].append(row)
        artists.add(artist)
    print({k:len(v) for k,v in buckets.items()},flush=True)
    if not records:
        raise ValueError('No eligible albums')
    rows=[]
    for i in range(max(map(len,buckets.values()))):
        for g in ('electronic','vocal','song'):
            rows+=buckets[g][i:i+1]
    rows+=buckets['repeat']
    with (folder/'albums.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(rows)


if __name__=='__main__':
    index(Path(sys.argv[1]))
