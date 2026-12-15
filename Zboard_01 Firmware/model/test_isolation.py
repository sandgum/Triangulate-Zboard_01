"""Exercise the restricted host on harmless access probes and actual audio."""
import csv
import json
from pathlib import Path
import sys
import time
import numpy as np
from isolated_audio import decode, read_verified, restricted


def test_permissions(paths):
    # Check both the permission query and enforcement. No file contents returned.
    probe=r"""
    const fs=require('node:fs');
    const net=require('node:net');
    const assert=require('node:assert/strict');
    const paths=JSON.parse(fs.readFileSync(0,'utf8'));
    for (const name of paths) {
      assert.equal(process.permission.has('fs.read',name),false);
      assert.equal(process.permission.has('fs.write',name),false);
      assert.throws(()=>fs.openSync(name,'r'),{code:'ERR_ACCESS_DENIED'});
    }
    for (const k of ['child','net','addons','wasi','ffi','worker'])
      assert.equal(process.permission.has(k),false);
    const denied=e=>{assert.equal(e.code,'ERR_ACCESS_DENIED'); console.log('access denied');};
    try {
      const s=net.connect({host:'127.0.0.1',port:9});
      s.on('error',denied);
      s.on('connect',()=>{s.destroy();process.exitCode=1;});
    } catch(e) {denied(e);}
    """
    result=restricted(probe,json.dumps([str(p) for p in paths]).encode())
    if result.returncode or result.stdout.strip()!=b'access denied':
        raise RuntimeError(result.stderr.decode(errors='replace')[:600])
    print('Host file and loopback probes denied',flush=True)


if __name__=='__main__':
    folder=Path(sys.argv[1])
    test_permissions([Path.home()/'Documents'/'decoder-probe.txt',folder/'worker.json',
                      Path(__file__).resolve(),Path(sys.argv[2])])
    try:
        decode(b'not an MP3')
        raise AssertionError('Decoded malformed file')
    except ValueError:
        print('Malformed clip rejected')
    with (folder/'verified.csv').open(encoding='utf8') as f:
        rows=[r for r in csv.DictReader(f) if (folder/(r['sha1']+'.mp3')).is_file()]
    if len(rows)<3:
        raise ValueError('Need three available verified songs')
    start=time.monotonic()
    for r in (rows[0],rows[len(rows)//2],rows[-1]):
        x,rate=read_verified(folder,r)
        assert x.shape[0]==60*rate and np.isfinite(x).all() and x.std()>.001
        print(rate,x.shape,round(float(x.std()),4))
    print('Seconds for 3 clips',round(time.monotonic()-start,2))
