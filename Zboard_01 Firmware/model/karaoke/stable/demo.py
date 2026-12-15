"""Self-contained, time-aligned audition of backing waveforms and subtraction residuals."""
import sys,io,base64,subprocess
from pathlib import Path
import numpy as np, soundfile as sf
sys.path.insert(0,str(Path.cwd()))
from score import dll,metrics
prior,template=map(Path,sys.argv[1:3])
import ctypes as ct
q=Path(sys.argv[3])
runtime=ct.CDLL(str(q/'runtime/wide.dll'))
buf=np.fromfile(q/'w8.bin','u1')
runtime.bind_model.argtypes=[ct.c_void_p,ct.c_uint]
assert runtime.bind_model(buf.ctypes.data,len(buf))>0
models={'Balanced':dll(Path('balanced.dll')), 'Steady':dll(Path('stable/steady.dll')), 'Wide INT8':dll(q/'runtime/wide.dll')}
def render(x,a,filename,title,reference,credit):
    tracks=[('Original','Mix with vocals',x),('Target',reference,a)]
    for label,model in models.items():
        y=model(x,44100)
        r=y-a
        err=metrics(x-a,a,y)[0]
        tracks.extend([(label,'Karaoke',y),(label+' · remainder',f'Compared with target  ·  {err:.2f} dB',r)])
    gain=.92/max(abs(t[2]).max() for t in tracks)
    page=template.read_text(encoding='utf8')
    buttons=[];waves=[]
    for i,(name,description,wave) in enumerate(tracks):
        buttons.append(f'<button aria-pressed="{str(i==0).lower()}">{name}<small>{description}</small></button>')
        buffer=io.BytesIO()
        sf.write(buffer,wave*gain,44100,format='WAV',subtype='PCM_16')
        waves.append(base64.b64encode(buffer.getvalue()).decode())
    page=page[:page.index('<h1>')]+f'<h1>{title}</h1><p>16 seconds · Same gain and playhead on all tracks</p><div class="grid">'+''.join(buttons)+'</div>'+page[page.index('<canvas'):]
    page=page[:page.index('</section>')]+'''</section>
<p>Each remainder is the karaoke output minus the target. Listen for words that are still audible and instruments that went missing. A perfect match would be silent.</p>
<footer>'''+credit+'</footer></main>'+page[page.index('<script>'):]
    page=page.replace("['@mix@','@backing@','@voice@','@truth@']",str(waves))
    page=page.replace('</style>','button{padding:10px}canvas{height:75px}main{padding:12px}footer{margin-top:8px}h1{font-size:32px}</style>')
    assert len(waves)==len(set(waves))==8 and waves[0] in page
    decoded=[sf.read(io.BytesIO(base64.b64decode(w)),dtype='int16')[0].astype(int) for w in waves]
    assert all(abs(decoded[i]-decoded[1]-decoded[i+1]).max()<=1 for i in [2,4,6])
    subprocess.run(['node','--check'],input=page.split('<script>')[1].split('</script>')[0].encode(),check=True)
    Path('stable',filename+'.html').write_text(page,encoding='utf8')
    print(filename,[(name,desc) for name,desc,_ in tracks if 'remainder' in name])
read=lambda key:sf.read(prior/'full_mix_refined'/(key+'.wav'),dtype='float32')[0]
x=read('mix')
render(x,x-read('truth'),'Here-Lies','Here Lies','HTDemucs backing',
       '“Here Lies” by <a href="https://www.joshwoodward.com/">Josh Woodward</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Excerpted and separated. The desktop backing is an estimate.')
for f in Path('.').glob('stress*.npz'):
    with np.load(f) as d:
        if str(d['name'])!='Blippy Trance':continue
        a,v=d['backing'],d['voice']
        render(a+v,a,'Electronic','Blippy Trance × Under My Skin','Original instrumental',
        'Test remix of “Blippy Trance” by <a href="https://incompetech.com/">Kevin MacLeod</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>) and “Under My Skin” vocals from <a href="https://github.com/sevagh/OnAir-Music-Dataset">OnAir Music v4</a>. Excerpted, mixed and separated under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>.')
        break
else:raise ValueError('Missing electronic example')

