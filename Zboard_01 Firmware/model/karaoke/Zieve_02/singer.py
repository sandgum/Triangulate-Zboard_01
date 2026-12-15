"""Recover only complete, CRC-checked PCM clips from the existing partial VocalSet download."""
import subprocess,sys,io,os,shutil,hashlib
from pathlib import Path
from scipy.signal import resample_poly
import numpy as np
root=Path(sys.argv[1])
f=root/'vocalset.zip'
data=f.read_bytes()
print(hashlib.sha256(data).hexdigest())
result=subprocess.run([shutil.which('node'),'--permission','--max-old-space-size=128','-e',Path('vocalset.cjs').read_text()],input=data,env={'SystemRoot':os.environ['SystemRoot']},capture_output=True,timeout=25)
if result.returncode:raise ValueError(result.stderr[:250])
out=io.BytesIO(result.stdout)
clips={}
while line:=out.readline(100):
    name,rate,n=line.decode().split()
    assert 0<int(n)<6000000 and name.startswith('f9_') and name.endswith('.wav')
    x=np.frombuffer(out.read(int(n)*4),'<f4')
    assert len(x)==int(n) and np.isfinite(x).all() and abs(x).max()<=1
    if int(rate)==48000:x=resample_poly(x,147,160)
    clips[name[:-4]]=x
print(len(clips),sum(map(len,clips.values()))/44100)
assert len(clips)>10
np.savez('f9.npz',**clips)
