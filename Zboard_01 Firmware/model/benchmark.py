"""Compare compiled student outputs with cached HTDemucs outputs, never train on these."""
import argparse
import ctypes as ct
import csv
import os
from pathlib import Path
import subprocess
import tempfile
from contextlib import nullcontext
from threading import Lock
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import soundfile as sf
import io
import zipfile


def isolated_drums(folder, funcs, output):
    """A separate real-recording check. Zero output is ideal for these inputs."""
    archive = folder.parent/'onair.zip'
    if not archive.is_file():
        return
    with zipfile.ZipFile(archive) as z, output.with_suffix('.drums.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['model','drum','leakage_db'])
        for name in ['Kick','Snare','Break Drums','Build Drums']:
            path, = [n for n in z.namelist() if '/Under My Skin -' in n and n.endswith('/'+name+'.wav')]
            x,fs=sf.read(io.BytesIO(z.read(path)),dtype='float32',always_2d=True)
            src=np.ascontiguousarray(np.rint(x*(30000/np.abs(x).max())),dtype='i2')
            for model,run in funcs.items():
                y=np.empty(src.shape,dtype='f')
                run(src.ctypes.data,y.ctypes.data,len(src),fs,2)
                leak=10*np.log10((np.sum(y*y,dtype='d')+1e-12)/np.sum(src.astype('f')**2,dtype='d'))
                writer.writerow([model,name,round(float(leak),2)])


def compile_student(weights, directory, blend=False, baseline=None, *, vectorize=False):
    main = Path(__file__).resolve().parents[1]/'main'
    header = weights.read_bytes()
    gru = header.startswith(b'// STEM_GRU')
    delayed = header.startswith(b'// STEM_DELAYED')
    options = ['-DSTEM_GRU'] if gru else []
    if blend:
        options.append('-DSTEM_BLEND')
    if delayed:
        options.append('-DSTEM_DELAYED')
        if b'#define REFINE_MASK 1' in header:
            options.append('-DSTEM_REFINED')
    for f in ['separator.c','separator.h'] + (['recurrent.h'] if gru else []):
        (directory/f).write_bytes((main/f).read_bytes())
    if gru:
        (directory/'gru_weights.h').write_bytes(weights.read_bytes())
        weights = baseline or main/'stem_weights.h'
    (directory/('delayed_weights.h' if delayed else 'stem_weights.h')).write_bytes(weights.read_bytes())
    sources = [*options,'separator.c',str(main.parent/'tests/infer.c')]
    if os.name=='nt':
        if vectorize:
            sources=['/arch:AVX2','/fp:fast',*sources]
        cmd = ['cl','/nologo','/LD','/O2','/std:c11','/I.',*sources,'/Fe:student.dll']
    else:
        cmd = ['cc','-O3','-std=c11','-shared','-fPIC','-I.',*sources,'-lm','-o','student.so']
    subprocess.run(cmd,cwd=directory,check=True)
    return directory/('student.dll' if os.name=='nt' else 'student.so')


def benchmark(folder, libraries, output, *, independent=False):
    funcs = {}
    locks = {}
    for path in libraries:
        run = ct.CDLL(str(path.resolve())).run
        run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
        funcs[path.stem]=run
        # Archived DLLs share state. Enable concurrency only for new per-call kernels.
        locks[path.stem]=nullcontext() if independent else Lock()

    def score(path):
        with np.load(path) as data:
            mix,v,d,b = (data[k].astype('f') for k in ['mix','vocals','drums','bass'])
        scale=30000/max(.001,np.abs(mix).max())
        src=np.ascontiguousarray(np.rint(mix*scale),dtype='i2')
        def energy(x):
            return np.sum(x*x,dtype='d')+1e-12
        # Orthogonalize drum reference against vocals, bass and residual before
        # measuring its projection in the estimated voice. Report amplitude in dB.
        refs=np.stack([x.reshape(-1) for x in (v,d,b,mix-v-d-b)])
        gram=refs@refs.T
        inv=np.linalg.pinv(gram,rcond=1e-6)
        from scipy.signal import butter, sosfilt
        bp = butter(4,[4000,10000],fs=44100,output='sos',btype='bandpass')
        # Treble agreement includes the penalty for high-frequency drum bleed.
        treble = lambda x: sosfilt(bp,x.mean(axis=1))
        detail = treble(v)
        rows=[]
        for name,run in funcs.items():
            y=np.empty_like(mix,order='C')
            with locks[name]:
                if run(src.ctypes.data,y.ctypes.data,len(src),44100,2)<=0:
                    raise RuntimeError('Failed to allocate streaming state')
            y/=scale
            if not np.isfinite(y).all() or np.max(np.abs(y)) > 10:
                raise ValueError(path)
            err=energy(y-v)
            gain=inv@(refs@y.reshape(-1))
            rows.append([name,path.stem,10*np.log10(energy(v)/err),
                         10*np.log10(energy(mix-v)/err),
                         20*np.log10(max(1e-6,abs(gain[1]))),
                         20*np.log10(max(1e-6,abs(gain[0]))),
                         10*np.log10(energy(detail)/energy(detail-treble(y)))])
        return rows

    paths=sorted(folder.glob('mvsep_*.npz'))
    if len(paths)!=100:
        raise ValueError('Generate all 100 HTDemucs references with teacher.py --benchmark first')
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=[r for batch in pool.map(score,paths) for r in batch]
    with output.open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['model','track','voice_snr_db','backing_snr_db','drum_transfer_db','voice_transfer_db','treble_snr_db'])
        writer.writerows(rows)
    isolated_drums(folder,funcs,output)
    for name in funcs:
        values=np.array([r[2:] for r in rows if r[0]==name])
        print(name,len(values),'median dB (voice SNR, backing SNR, drum transfer, voice transfer, treble SNR)',
              np.median(values,axis=0).round(2),flush=True)


def evaluate(weights,root):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        lib=compile_student(weights,Path(tmp))
        benchmark(root/'references',[lib],weights.with_suffix('.scores.csv'))


def musdb(directory,library,out):
    """Optional evaluation of authorized MUSDB18 compressed test files only."""
    run=ct.CDLL(str(library.resolve())).run
    run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
    tracks=sorted((directory/'test').glob('*.stem.mp4'))
    if not tracks:
        raise ValueError('Expected test/*.stem.mp4')
    with out.open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['track','voice_snr_db','backing_snr_db'])
        for track in tracks:
            def stream(i):
                raw=subprocess.check_output(['ffmpeg','-loglevel','error','-i',str(track),
                    '-map',f'0:a:{i}','-ar','44100','-ac','2','-f','f32le','-'])
                return np.frombuffer(raw,dtype='<f4').reshape(-1,2)
            x,v=stream(0),stream(4)
            n=min(len(x),len(v))
            scale=30000/max(.001,np.abs(x).max())
            src=np.rint(x[:n]*scale).astype('i2')
            y=np.empty((n,2),dtype='f')
            run(src.ctypes.data,y.ctypes.data,n,44100,2)
            err=np.sum((y/scale-v[:n])**2,dtype='d')+1e-12
            writer.writerow([track.stem]+[10*np.log10((np.sum(r*r,dtype='d')+1e-12)/err)
                                          for r in (v[:n],x[:n]-v[:n])])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('libraries',type=Path,nargs='+')
    ap.add_argument('--musdb',action='store_true')
    a=ap.parse_args()
    if a.musdb:
        musdb(a.folder,a.libraries[0],a.output)
    else:
        benchmark(a.folder,a.libraries,a.output)
