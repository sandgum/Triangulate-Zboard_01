"""Package only the release, model code and measurement tables."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import shutil,sys,hashlib
from report import report
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def publish(work,src):
    local=Path('release')
    out=Path('Wide2')
    out.mkdir(exist_ok=True)
    dest=src/'build/artifacts/wide2'
    model=src/'model/karaoke/wide2'
    assert (local/'selection.txt').read_text()=='refit3-shape34'
    assert digest(local/'w8.bin')==digest(Path('refit3.bin'))
    exe=(local/'ZboardCompare.exe').read_bytes()
    assert all(exe.count(p.read_bytes())==1 for p in [local/'w8.bin',local/'wide/w8.bin'])
    assert (local/'zboard_01-wide2.bin').read_bytes().count((local/'w8.bin').read_bytes())==1
    report(local)
    for file in ['ZboardCompare.exe','zboard_01-wide2.bin','Remix.html','Teacher.html','comparison.csv','README.md','next_measurements.csv','wide_measurements.csv']:
        shutil.copyfile(local/file,out/file)
    with ZipFile(out/'Wide2-research.zip','w',compression=ZIP_DEFLATED,compresslevel=4) as z:
        for file in ['README.md','comparison.csv','next_measurements.csv','wide_measurements.csv']:z.write(local/file,file)
        for name in ['ZboardCompare.cpp','audio.hpp','build.cmd','mix.hpp','route.hpp','wide.c','wide.rc','switch_test.cpp','w8.bin','w8.json','selection.txt','wide/w8.bin']:
            z.write(local/name,'player/'+name)
        for sub in ['wide','runtime']:
            for name in ['separator.c','separator.h','stereo.inc','delayed_weights.h','infer.c','quant.inc','offsets.h']:
                z.write(local/sub/name,'player/'+sub+'/'+name)
        for p in Path('.').glob('*.py'):z.write(p,'research/'+p.name)
        for name in ['refit3.pt','profiles.json','audit.csv','labels.csv','teacher_check.csv','training.log','verify.log','info.log','notes.md','big_beta6x.yaml','fine/ranking.csv','fine/summary.csv','scores/ranking.csv','scores/summary.csv']:
            z.write(name,'research/'+name)
        z.write(work/'library/automation/final/credits.json','research/credits.json')
        z.write(work/'karaoke/stable/stage_int8.py','research/stage_int8.py')
        z.write(work/'quantize/w8.json','player/wide/w8.json')
    with ZipFile(out/'Wide2-research.zip') as z:assert z.testzip() is None
    sums=out/'SHA256SUMS.txt'
    sums.write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(out.iterdir()) if p!=sums))
    dest.mkdir(parents=True,exist_ok=True)
    model.mkdir(parents=True,exist_ok=True)
    for p in out.iterdir():
        shutil.copyfile(p,dest/p.name)
        assert digest(p)==digest(dest/p.name)
    for p in [*Path('.').glob('*.py'),local/'README.md',local/'comparison.csv',Path('profiles.json'),Path('notes.md'),Path('audit.csv'),Path('labels.csv'),Path('training.log'),Path('verify.log'),Path('teacher_check.csv'),work/'karaoke/stable/stage_int8.py']:
        shutil.copyfile(p,model/p.name)
    print('verified',len(list(dest.iterdir())),'files')
if __name__=='__main__':publish(Path(sys.argv[1]),Path(sys.argv[2]))
