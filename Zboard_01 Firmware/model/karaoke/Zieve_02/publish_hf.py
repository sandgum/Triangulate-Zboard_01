"""Validate the local results and release the separate Zieve_02 experiment."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import sys,numpy as np,csv,hashlib,json,shutil,re
d=Path('release')
def load(n):
    with (d/(n+'_measurements.csv')).open(encoding='utf8') as fp:
        data=list(csv.reader(fp))[1:]
    assert len(data)==171
    keys=[r[:3] for r in data]
    a=np.asarray([row[3:] for row in data],float)
    assert np.isfinite(a).all() and a[:,-1].max()<2
    return keys,a
def report():
    keys,x=load('wide');meta,y=load('next')
    assert keys==meta and x[148:,16].min()>30
    assert len(list(d.glob('*.html')))==1
    print('max reconstruction rms',x[:,-1].max(),y[:,-1].max())
    groups={'100 Big 6x comparisons':range(100),'46 genre mixes':range(100,146),'12 electronic mixes':[i for i,k in enumerate(keys) if k[0]=='Electronica'],'Studio 44.1 kHz':[146],'Studio 48 kHz':[147],'23 F9 performances':range(148,171)}
    table=['| Test | Voice attenuation, 4–15 kHz | Voice attenuation, 8–16 kHz | Treble dip | Sudden dip |','|---|---:|---:|---:|---:|']
    with (d/'summary.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['group','model','residual','surviving_voice','hf_loss90','hf_jump90','dip_pct','surviving_voice_hf','surviving_voice_8k','backing_8k','residual_8k','high_note_voice_if_F9'])
        for g,ids in groups.items():
            u,v=[np.median(z[list(ids)],axis=0) for z in (x,y)]
            for tag,r in [('Wide 2',u),('Zieve_02',v)]:
                w.writerow([g,tag,*r[[0,1,5,6,7,10,12,13,14]],r[15] if 'F9' in g else ''])
            parts=[f'{k*u[j]:.2f} → {k*v[j]:.2f}' for j,k in [(10,-1),(12,-1),(5,1),(6,1)]]
            table.append('| '+g+' | '+' | '.join(parts)+' |')
            print(table[-1],flush=True)
    s=Path('release_notes.md').read_text(encoding='utf8').replace('TABLE','\n'.join(table))
    s=s.replace('PITCH_RESULT',f'For F9, median full-band voice attenuation during detected high notes moved from {-u[15]:.2f} to {-v[15]:.2f} dB. The biggest change is in the treble. Median backing energy in the 8–16 kHz band changed by {v[13]-u[13]:+.2f} dB relative to the old result.')
    controls=np.loadtxt('instrumental.csv',skiprows=1,delimiter=',',usecols=2)
    s=s.replace('CONTROL_RESULT',f'In the 46 instrumental-only simulations the median extra treble loss was {np.median(controls):.2f} dB. The largest track-level loss was {controls.max():.2f} dB.')
    (d/'README.md').write_text(s,encoding='utf8')
    print('f9 medians',u.round(3),v.round(3))
    # Check all previous Wide 2 control values and the GPU vs C estimate.
    with (Path('../teacher2/release/next_measurements.csv')).open(encoding='utf8') as f:ref=np.array([r[3:-1] for r in list(csv.reader(f))[1:]],float)
    print('wide2 delta',abs(ref-x[:148,:12]).max())
    assert abs(ref-x[:148,:12]).max()<.01
    with open('scores/guard_pitch2-1.5-3.csv',encoding='utf8') as f:r=np.array([row[1:] for row in list(csv.reader(f))[1:]],float)
    print('median GPU vs C error',np.median(abs(r-np.concatenate([y[:146,:15],y[148:,:15]])),axis=0).round(3))
def digest(p):
    with p.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def publish(src):
    out=Path('Zieve_02');out.mkdir(exist_ok=True)
    target=src/'build/artifacts/Zieve_02'
    code=src/'model/karaoke/Zieve_02'
    target.mkdir(exist_ok=True)
    code.mkdir(exist_ok=True)
    files=['ZieveCompare.exe','zboard_01-Zieve_02.bin','summary.csv','README.md','wide_measurements.csv','next_measurements.csv','Zieve_02.html']
    for name in files:shutil.copyfile(d/name,out/name)
    aux=[*Path().glob('*.py'),Path('hf.inc'),Path('vocalset.cjs'),Path('release_notes.md'),Path('instrumental.csv'),Path('firmware.ps1')]
    with ZipFile(out/'Zieve_02-research.zip','w',compression=ZIP_DEFLATED,compresslevel=4) as z:
        for a in aux:z.write(a,'research/'+a.name)
        for name in ['pitch2.pt','fit.log','fit_pitch.log','guard.log','negative.log','verify.log','info.log','halftest.log','half.log','scores/guard_Wide2.csv','scores/guard_pitch2-half.csv']:z.write(name,'research/'+name)
        for name in ['summary.csv','README.md','wide_measurements.csv','next_measurements.csv']:z.write(d/name,name)
        for name in ['ZieveCompare.cpp','audio.hpp','mix.hpp','route.hpp','build.cmd','switch_test.cpp','wide.c','wide.rc','selection.json','w8.bin','w8.json']:
            z.write(d/name,'player/'+name)
        for sub in ['runtime','wide']:
            for name in ['separator.c','separator.h','quant.inc','offsets.h','delayed_weights.h','infer.c','stereo.inc']:
                z.write(d/sub/name,'player/'+sub+'/'+name)
        z.write('../karaoke/stable/stage_int8.py','research/stage_int8.py')
    with ZipFile(out/'Zieve_02-research.zip') as z:assert z.testzip() is None
    sums=out/'SHA256SUMS.txt'
    sums.write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(out.iterdir()) if p!=sums))
    for f in out.iterdir():
        if f.suffix=='.html':continue # Listening copy stays on the PC.
        shutil.copyfile(f,target/f.name)
        assert digest(target/f.name)==digest(f)
    for f in [*aux,d/'summary.csv',d/'README.md',d/'selection.json',Path('pitch2.pt'),Path('fit_pitch.log'),Path('guard.log')]:
        shutil.copyfile(f,code/f.name)
    print('verified release',len(list(out.iterdir())))
if __name__=='__main__':
    report()
    if len(sys.argv)>1:publish(Path(sys.argv[1]))
