"""Render time-aligned firmware listening tests with reference vocals."""
import base64
import ctypes as ct
import io
from pathlib import Path
import sys
import numpy as np
import soundfile as sf
from genres import clips


def separate(lib,mix):
    run=ct.CDLL(str(lib.resolve())).run
    run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_int]
    src=np.ascontiguousarray(np.rint(mix*30000),dtype='i2')
    y=np.empty(src.shape,dtype='f')
    if run(src.ctypes.data,y.ctypes.data,len(src),44100,2)<=0 or not np.isfinite(y).all():
        raise ValueError(f'Invalid separator output from {lib}')
    return y/30000


def render(folder,title,subtitle,credits,source,reference,models,electronic):
    options=[('Original','Full mix',source),('Reference vocal',
            'Isolated source' if electronic else 'Desktop HTDemucs',reference)]
    for label,vocal in models.items():
        options.append((label+' · Vocals','A cappella',vocal))
        options.append((label+' · Backing','Karaoke',source-vocal))
    data=[]
    controls=[]
    gain=.87/max(np.abs(x).max() for _,_,x in options)
    for i,(label,kind,x) in enumerate(options):
        stream=io.BytesIO()
        sf.write(stream,x*gain,44100,format='WAV',subtype='PCM_16')
        data.append(base64.b64encode(stream.getvalue()).decode())
        pressed='true' if i==0 else 'false'
        controls.append(f'<button aria-pressed="{pressed}">{label}<small>{kind}</small></button>')
    page=Path(__file__).with_name('listen.html').read_text(encoding='utf8')
    page=page[:page.index('<h1>')]+f'<h1>{title}</h1><p>{subtitle} · 16 seconds · 44.1 kHz</p><div class="grid">'+''.join(controls)+'</div>'+page[page.index('<canvas'):]
    page=page[:page.index('</section>')]+'''</section>
<p>Switch between tracks as you listen. The timing and gain are matched. All models were rendered on this PC using the firmware code.</p>
<footer>'''+credits+'</footer></main>'+page[page.index('<script>'):]
    page=page.replace("['@mix@','@backing@','@voice@','@truth@']",str(data))
    page=page.replace('</style>','''button{padding:10px 14px}canvas{height:82px}
main{padding:15px 6px;width:min(780px,92vw)} h1{font-size:32px}footer{margin-top:8px}
@media(max-width:580px){button{font-size:13px;padding:9px} .grid{gap:6px}section{gap:8px} #play{min-width:65px}}
</style>''')
    (folder/('Electronic.html' if electronic else 'Here-Lies.html')).write_text(page,encoding='utf8')


if __name__=='__main__':
    work,root,out=map(Path,sys.argv[1:4])
    candidates=[('Quality',sys.argv[4]),('Lightweight',sys.argv[5])]
    if len(sys.argv)>6:
        candidates.append(('Remix refinement',sys.argv[6]))
    target=out/'demo'
    target.mkdir(exist_ok=True)
    # Previously verified renders already include the model's complete history.
    read=lambda d,name:sf.read(d/(name+'.wav'),dtype='float32')[0]
    old=work/'more/delayed'
    mix=read(old,'mix')
    models={}
    for label,folder in [(label,out/name) for label,name in candidates]+[('Previous lookahead',old)]:
        assert np.array_equal(read(folder,'mix'),mix)
        models[label]=read(folder,'voice')
    render(target,'Here Lies','Josh Woodward · Sung passage',
        '“Here Lies” by <a href="https://www.joshwoodward.com/">Josh Woodward</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Excerpted and separated. The desktop vocal is an estimate.',
        mix,read(old,'truth'),models,False)
    for row,digest,a,v in clips(work/'genre',root/'heldout',isolated=True):
        if row['title']!='Blippy Trance':
            continue
        gain=.95/np.abs(a+v).max()
        y=(a+v)*gain
        models={}
        libs=[(label,out/name/(name+'.dll')) for label,name in candidates]
        for label,lib in libs+[('Previous lookahead',old/'delayed.dll')]:
            models[label]=separate(lib,y)
        render(target,'Blippy Trance × Under My Skin','Synth backing with an isolated vocal added at −5 dB RMS',
            'Test remix of “Blippy Trance” by <a href="https://incompetech.com/">Kevin MacLeod</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>) and “Under My Skin” vocals from <a href="https://github.com/sevagh/OnAir-Music-Dataset">OnAir Music v4</a>. Excerpted, mixed and separated under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>.',
            y,v*gain,models,True)
        break
    else:
        raise ValueError('Missing electronic test recording')
