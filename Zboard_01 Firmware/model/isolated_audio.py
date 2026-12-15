"""Decode only bytes, with no WASI, absolute input paths or inherited environment."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import numpy as np

BASE=Path(__file__).resolve().parent/'decoder'
NODE=Path('C:/Program Files/nodejs/node.exe')
DIGEST='0f6e047db81ed50a2c78a0be17332d5d274565c3f88a8446eecd6b145a860669'
MAX_SIZE=16*1024**2


def restricted(code,data):
    proc=subprocess.run([str(NODE),'--permission','--no-addons','--no-warnings',
                         '--max-old-space-size=96','-e',code],
        cwd=BASE,env={'SystemRoot':os.environ['SystemRoot']},close_fds=True,
        input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=25)
    return proc


def decode(payload):
    if not 0<len(payload)<=MAX_SIZE:
        raise ValueError('Out-of-range MP3 size')
    module=(BASE/'decode.wasm').read_bytes()
    if hashlib.sha256(module).hexdigest()!=DIGEST:
        raise RuntimeError('Decoder module integrity failure')
    host=(BASE/'host.cjs').read_text(encoding='utf-8')
    try:
        result=restricted(host,struct.pack('<I',len(module))+module+payload)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Decoder time limit exceeded') from exc
    if result.returncode==2:
        raise ValueError('Unsupported audio')
    if result.returncode!=0 or len(result.stdout)<8:
        raise RuntimeError('Restricted decoder failed, no native fallback')
    rate,channels=struct.unpack_from('<II',result.stdout)
    if rate not in (22050,32000,44100,48000) or channels not in (1,2):
        raise ValueError('Bad decoder output format')
    if len(result.stdout)!=8+rate*60*channels*2:
        raise ValueError('Bad decoder output length')
    x=np.frombuffer(result.stdout,dtype='<i2',offset=8).reshape(-1,channels)
    return x.astype('f')*(1/32768.),rate


def read_verified(folder,row):
    digest=row['sha1']
    if len(digest)!=40 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Invalid track identifier')
    path=folder/(digest+'.mp3')
    if path.is_symlink():
        raise ValueError('Unexpected file link')
    with path.open('rb') as f:
        payload=f.read(MAX_SIZE+1)
    if len(payload)!=int(row.get('size',len(payload))) or hashlib.sha1(payload).hexdigest()!=digest:
        raise ValueError('Recording integrity failure')
    return decode(payload)
