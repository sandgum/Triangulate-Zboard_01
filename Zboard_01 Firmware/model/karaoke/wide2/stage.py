"""Build a separate Wide vs Wide 2 player without touching the existing Windows player."""
import sys,shutil,json,os
from pathlib import Path
from benchmark import PROFILES
def rep(text,a,b):
    assert a in text,a
    return text.replace(a,b)
def stage(work,choice,dest):
    live=work/'live-wide'
    q=work/'quantize'
    name,profile=choice.split('-')
    if Path('profiles.json').exists():PROFILES.update(json.loads(Path('profiles.json').read_text()))
    lo,p1,hi,p2,side,*curve=PROFILES[profile]
    dest.mkdir(exist_ok=True)
    for file in ['audio.hpp','route.hpp','switch_test.cpp']:
        shutil.copy(live/file,dest/file)
    for sub in ['runtime','wide']:
        d=dest/sub;d.mkdir(exist_ok=True)
        for f in ['separator.c','separator.h','stereo.inc','quant.inc','delayed_weights.h','offsets.h','infer.c']:
            shutil.copy(q/'runtime'/f,d/f)
    assert Path(name+'.json').read_bytes()==(q/'w8.json').read_bytes()
    shutil.copy(q/'w8.bin',dest/'wide/w8.bin')
    shutil.copy(name+'.bin',dest/'w8.bin')
    shutil.copy(name+'.json',dest/'w8.json')
    text=(q/'runtime/stereo.inc').read_text()
    text=rep(text,'float side=s->strong?powf(s->mask[2*i+1],1.7f):s->mask[2*i+1];','float side0=s->mask[2*i+1];')
    text=rep(text,'float mid=powf(.65f*prior+.35f*s->mask[2*i],s->strong?2.3f:1.45f);',f'''// Treble transition is in hertz at either sample rate.
            float h=fminf(1.f,fmaxf(0.f,(k*s->rate*(1.f/FFT_N)-3000.f)*.0005f));
            float w={lo:.6f}f+({hi-lo:.6f}f)*h;
            float power={p1:.6f}f+({p2-p1:.6f}f)*h;
            float mid=powf(fminf(1.f,fmaxf(0.f,(1.f-w)*prior+w*s->mask[2*i])),s->strong?2.3f:power);
            float side=powf(side0,s->strong?1.7f:1.f+({side-1:.6f}f)*h);''')
    if curve:
        text=rep(text,'float side=powf(side0',f'mid *= 1.f - {curve[0]:.5f}f*h*(1.f-mid)*(1.f-mid);\n            float side=powf(side0')
    (dest/'runtime/stereo.inc').write_text(text)
    # Old Wide is linked using the default separator entry points.
    (dest/'wide.c').write_text('#define bind_model bind_next\n'+(live/'wide.c').read_text().replace('"wide/','"runtime/'))
    (dest/'wide.rc').write_text('101 RCDATA "wide\\\\w8.bin"\n102 RCDATA "w8.bin"\n')
    audio=(live/'audio.hpp').read_text()
    audio=rep(audio,'"separator.h"','"wide/separator.h"')
    audio=rep(audio,'Mode::Steady','Mode::Next')
    (dest/'audio.hpp').write_text(audio)
    m=(live/'mix.hpp').read_text()
    m=rep(m,'int bind_model','int bind_next(const uint8_t *, unsigned);\nint bind_model')
    m=rep(m,'Balanced=2, Strong=7, Steady=8, Wide=9','Wide=8, Next=9')
    m=rep(m,'auto exe=GetModuleHandleW(nullptr);','auto exe=GetModuleHandleW(nullptr);\n        for(int id:{101,102}){')
    m=rep(m,'MAKEINTRESOURCEW(101)','MAKEINTRESOURCEW(id)')
    m=rep(m,'int n=bind_model(weights,SizeofResource(exe,info));','int n=(id==101?bind_model:bind_next)(weights,SizeofResource(exe,info));')
    m=rep(m,'if(n<=0) throw E_FAIL;\n        return n;','if(n!=sizeof(separator_t)) throw E_FAIL;\n        }\n        return int(sizeof(separator_t));')
    m=m[:m.index('        int next=')]+'        int next=mode==Mode::Original?0:mode==Mode::Next?2:1;\n'+m[m.index('        separator_sample('):]
    m=m.replace('Original, stereo student, W8A8','Original, Wide, Wide 2')
    (dest/'mix.hpp').write_text(m)
    t=(live/'switch_test.cpp').read_text().replace('Mode::Steady:target==2?Mode::Wide','Mode::Wide:target==2?Mode::Next')
    (dest/'switch_test.cpp').write_text(t)
    ui=(live/'ZboardLive.cpp').read_text(encoding='utf-8-sig')
    ui=rep(ui,'Switch between Steady and Wide INT8 as you listen.','Compare both INT8 models at the same volume.')
    ui=rep(ui,'Steady + Wide INT8','Wide INT8 vs Wide 2')
    ui=rep(ui,'dry,wet,strong,steady,wide','dry,firstWide,secondWide')
    ui=rep(ui,'90:86','90:148')
    ui=rep(ui,'30+(column*187)/2,145,86','30+column*156,145,148')
    ui=ui[:ui.index('        steady=choice')]+'''        firstWide=choice(L"Wide INT8",Mode::Wide,1);
        secondWide=choice(L"Wide 2 INT8",Mode::Next,2);
'''+ui[ui.index('        outputs=child'):]
    ui=rep(ui,'||LOWORD(wp)==2||LOWORD(wp)==7','')
    (dest/'ZboardCompare.cpp').write_text(ui,encoding='utf-8')
    cmd=(live/'build.cmd').read_text()
    cmd=rep(cmd,'/c separator.c','/c wide\\separator.c').replace('/DSTEM_STEADY ','')
    cmd=rep(cmd,'rc.exe /nologo','cl /nologo /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_KARAOKE /DSTEM_DELAYED /DSTEM_REFINED /LD runtime\\separator.c runtime\\infer.c /Fe:runtime\\wide.dll || exit /b 1\nrc.exe /nologo')
    (dest/'build.cmd').write_text(cmd)
    (dest/'selection.txt').write_text(choice)
if __name__=='__main__':stage(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
