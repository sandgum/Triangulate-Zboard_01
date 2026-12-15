"""Cross-check aligned output level on the host and S31. Not a waveform equality test."""
from pathlib import Path
import ctypes as ct,csv
import numpy as np
w=np.fromfile('main/w8v.bin','u1')
rows=list(csv.DictReader(open('hops.csv')))
for name in ['smooth']:
    net=ct.CDLL(str(Path(name+'-native/test.dll').resolve()))
    net.bind_model.argtypes=[ct.c_void_p,ct.c_uint]
    net.run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
    assert net.bind_model(w.ctypes.data,len(w))
    for i,rate in enumerate([48000,44100]):
        x=np.fromfile('main/music.bin','<i2').reshape(2,-1,4)[i,:,:2].copy()
        y=np.zeros(x.shape,'f')
        assert net.run(x.ctypes.data,y.ctypes.data,len(y),rate,1)>0
        z=y.clip(-32768,32767).astype('i2').astype('d').reshape(-1,2048)
        emu=[float(r['rms']) for r in rows if float(r['rate'])==rate and r['loaded']=='0' and float(r['hop'])>=22]
        delta=np.abs(np.sqrt((z[:len(emu)]**2).mean(1))-emu)
        print(rate,len(delta),'median / maximum output RMS difference, PCM16 units',np.median(delta),delta.max())
        assert np.isfinite(delta).all() and len(delta)==170
