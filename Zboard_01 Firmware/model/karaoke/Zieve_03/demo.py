"""Local synchronised A/B with known backing and an isolated difference."""
from signals import old,work,hf
from listen import bind
from pitch_eval import highframes
from pathlib import Path
import io,base64,subprocess,html,re,sys,torch
import numpy as np,soundfile as sf
from scipy.signal import butter,sosfilt
def render(directory):
    template=(old/'release/Remix.html').read_text(encoding='utf8')
    first,lib1,b1=bind(hf/'release')
    second,lib2,b2=bind(directory)
    for p in sorted((work/'karaoke').glob('stress*.npz')):
        with np.load(p) as d:
            if str(d['name'])=='Cloud Dancer':
                a=d['backing'].astype('f')
                break
    with np.load('f9.npz') as f:
        s=f['f9_caro_vibrato'][44100:17*44100]
    s*=a.std()/s.std()*10**(-5/20)
    x=a+s[:,None]
    print('high note frames',int(highframes(torch.from_numpy(s[None,None])).sum()))
    y1,y2=first(x,44100),second(x,44100)
    hp=lambda y:sosfilt(butter(4,4000,fs=44100,btype='highpass',output='sos'),y,axis=0)
    clips=[('Original','Female voice and synths',x),('Known backing','Instrumental only',a),
         ('Zieve_02 Full','Reference',y1),('Zieve_03','With reconstruction',y2),
         ('Zieve_02 highs','Above 4 kHz',hp(y1)),('Zieve_03 highs','Above 4 kHz',hp(y2)),
         ('Added sound','Zieve_03 minus Zieve_02',y2-y1),('Half fill','50% of the new stage',(y1+y2)*.5)]
    gain=.91/max(np.max(abs(t[2])) for t in clips)
    buttons=[];waves=[]
    for i,(name,desc,data) in enumerate(clips):
        buttons.append(f'<button aria-pressed="{str(i==0).lower()}">{name}<small>{desc}</small></button>')
        buffer=io.BytesIO(); sf.write(buffer,data*gain,44100,format='WAV',subtype='PCM_16')
        waves.append(base64.b64encode(buffer.getvalue()).decode())
    credit='Local stress test. “Blippy Trance” by <a href="https://incompetech.com/">Kevin MacLeod</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>), mixed with 16 seconds of F9 Caro vibrato from VocalSet by Wilkins, Seetharaman, Wahl and Pardo. The sources are independent. This is an artificial test mix.'
    credit=credit.replace('Blippy Trance','Cloud Dancer')
    page=template[:template.index('<h1>')]+'<h1>Zieve_03 · Instrumental fill</h1><p>16 seconds · Same level and playhead across all eight tracks</p><div class="grid">'+''.join(buttons)+'</div>'+template[template.index('<canvas'):]
    page=page[:page.index('</section>')]+'</section><p>Switch between Wide 2 and Zieve_02 while the singer holds a note. Choose What changed to hear the voice and instruments removed by the second stage.</p><footer>'+credit+'</footer></main>'+page[page.index('<script>'):]
    page=page[:page.index('const sources=')]+f'const sources={waves};\\n'.replace('\\n',chr(10))+page[page.index('let selected='):]
    page=page.replace('Switch between Wide 2 and Zieve_02 while the singer holds a note. Choose What changed to hear the voice and instruments removed by the second stage.', 'Compare Zieve_02 Full with Zieve_03 during a sustained note. Added sound isolates the new stage. Listen for music that returns and any vocal fragments that come with it.')
    page=re.sub('<title>.*?</title>','<title>Zieve_03 · Instrumental fill</title>',page)
    decoded=[sf.read(io.BytesIO(base64.b64decode(s)),dtype='int16')[0].astype(int) for s in waves]
    assert abs(decoded[3]-decoded[2]-decoded[6]).max()<=1 and abs(decoded[6]).max()>100
    subprocess.run(['node','--check'],input=page.split('<script>')[1].split('</script>')[0].encode(),check=True)
    assert abs(2*decoded[7]-decoded[2]-decoded[3]).max()<=2
    (directory/'Zieve_03.html').write_text(page.replace('from VocalSet by','from <a href="https://zenodo.org/records/1193957">VocalSet</a> by'),encoding='utf8')
    print('peak difference',abs(decoded[6]).max())
if __name__=='__main__':render(Path(sys.argv[1]))
