"""Check the binaries and measurement set before packaging the experiment."""
import sys,csv,shutil,hashlib,re
from pathlib import Path
import numpy as np
from zipfile import ZipFile,ZIP_DEFLATED
d=Path('release')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):
    with p.open(encoding='utf8') as f:
        rows=list(csv.reader(f))[1:]
    values=np.asarray([r[3:] for r in rows],float)
    assert len(rows)==171 and np.isfinite(values).all()
    return [r[:3] for r in rows],values
def report():
    keys,a=load(d/'Zieve_02.csv')
    keys2,b=load(d/'Zieve_03.csv')
    keys3,h=load(d/'Half.csv')
    assert keys==keys2==keys3
    orig=load(Path('../highs/release/next_measurements.csv'))[1]
    print('baseline delta',abs(orig[:,:12]-a[:,:12]).max())
    assert abs(orig[:,:12]-a[:,:12]).max()<.01
    groups={'Big 6x estimates (100)':list(range(100)),'Genre remixes (46)':list(range(100,146)),'Electronic (12)':[i for i,k in enumerate(keys) if k[0]=='Electronica'],'F9 (23)':list(range(148,171)),'Studio 44.1 kHz':[146],'Studio 48 kHz':[147]}
    table=['| Set | Full-band dip | Treble dip | Vocal attenuation | Residual |','|---|---:|---:|---:|---:|']
    with (d/'summary.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['set','model','residual','vocal_attenuation','dip90','jump90','pct_over_3','hf_dip90','hf_jump90','hf_pct_over_3','hf_vocal_attenuation','backing_error','peak'])
        for g,idx in groups.items():
            medals=[]
            for model,y in [('Zieve_02 Full',a),('Half fill',h),('Zieve_03',b)]:
                z=np.median(y[idx],axis=0)
                w.writerow([g,model,z[0],-z[1],*z[2:8],-z[10],z[16],y[idx,17].max()])
                medals.append(z)
            u,v=medals[0],medals[-1]
            parts=[f'{k*u[j]:.2f} → {k*v[j]:.2f}' for j,k in [(2,1),(5,1),(1,-1),(0,1)]]
            table.append('| '+g+' | '+' | '.join(parts)+' |')
            print(table[-1])
    print('peak',a[:,17].max(),b[:,17].max(),'max rms',b[:,-1].max())
    n=int(np.sum(b[:,2]<a[:,2]));nh=int(np.sum(b[:,5]<a[:,5]));nr=int(np.sum(b[:,0]<a[:,0]))
    print(n,nh,nr)
    verdict=f'Full fill reduced the measured full-band dip on {n} of 171 cases and the treble dip on {nh}. Waveform residual improved on {nr}. The benefit is modest and there is a measurable cost in vocal suppression. Listen to the added signal before deciding whether the trade-off is worthwhile.'
    s=Path('notes.md').read_text(encoding='utf8').replace('TABLE_HERE','Each cell compares Zieve_02 Full → Zieve_03.\n\n'+'\n'.join(table)).replace('CONCLUSION_HERE',verdict).replace('ROUND_HERE',f'{np.ceil(b[:,-1].max()*100)/100:.2f}')
    (d/'README.md').write_text(s,encoding='utf8')
def package(src):
    report()
    out=Path('Zieve_03');out.mkdir(exist_ok=True)
    assets=src/'build/artifacts/Zieve_03';code=src/'model/karaoke/Zieve_03'
    for dest in [assets,code]:dest.mkdir(exist_ok=True)
    files=['ZieveCompare.exe','zboard_01-Zieve_03.bin','Zieve_03.html','Zieve_02.csv','Half.csv','Zieve_03.csv','summary.csv','README.md']
    text=(d/'runtime/stereo.inc').read_text()
    params=np.array([float(a) for a in re.findall(r'([-0-9.]+e[-+][0-9]+)f',text.split('gen_w2[]={')[1].split('};')[0])],'<f4')
    assert params.size==1536
    for name in files[:2]:
        binary=(d/name).read_bytes()
        assert binary.count(params.tobytes())==1 and binary.count((d/'w8.bin').read_bytes())==1
    for name in files:shutil.copyfile(d/name,out/name)
    lab=[*Path('.').glob('*.py'),Path('notes.md'),Path('guard9.pt'),Path('fill.inc'),Path('firmware.ps1'),Path('harmony.csv')]
    with ZipFile(out/'Zieve_03-research.zip','w',compression=ZIP_DEFLATED,compresslevel=4) as z:
        for p in lab:z.write(p,'research/'+p.name)
        for f in ['info.log','verify.log','restore.log','guard.log','calibrate.log','tune.log']:z.write(f,'research/'+f)
        for path in Path('settings').glob('*.csv'):z.write(path,'research/settings/'+path.name)
        for f in files[3:]:z.write(d/f,f)
        for f in ['ZieveCompare.cpp','audio.hpp','mix.hpp','route.hpp','build.cmd','switch_test.cpp','wide.c','wide.rc','selection.json','w8.bin','w8.json']:
            z.write(d/f,'player/'+f)
        for sub in ['runtime','wide']:
            for name in ['separator.c','separator.h','quant.inc','offsets.h','delayed_weights.h','infer.c','stereo.inc']:
                z.write(d/sub/name,'player/'+sub+'/'+name)
        z.write('../karaoke/stable/stage_int8.py','research/stage_int8.py')
    with ZipFile(out/'Zieve_03-research.zip') as z:assert z.testzip() is None
    sums=out/'SHA256SUMS.txt'
    sums.write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(out.iterdir()) if p!=sums))
    for p in out.iterdir():
        if p.suffix=='.html' or p==sums:continue
        shutil.copyfile(p,assets/p.name)
        assert digest(p)==digest(assets/p.name)
    (assets/sums.name).write_text(''.join(line for line in sums.read_text().splitlines(True) if not line.rstrip().endswith('.html')))
    for f in [*lab,d/'README.md',d/'summary.csv',d/'selection.json']:shutil.copyfile(f,code/f.name)
    print('release verified')
if __name__=='__main__':
    if len(sys.argv)>1:package(Path(sys.argv[1]))
    else:report()
