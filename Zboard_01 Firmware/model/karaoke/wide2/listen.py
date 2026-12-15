"""Two local, level-matched listening tests. No network requests or live audio changes."""
from pathlib import Path
import io,base64,subprocess,html,re,sys,ctypes as ct,csv
import numpy as np,soundfile as sf
from score import dll,metrics
from relabel import ledger,mix
def bind(folder):
    path=folder/'runtime/wide.dll'
    lib=ct.CDLL(str(path.resolve()))
    buf=np.fromfile(folder/'w8.bin','u1')
    lib.bind_model.argtypes=[ct.c_void_p,ct.c_uint]
    assert lib.bind_model(buf.ctypes.data,len(buf))>0
    return dll(path),lib,buf
def main(work,root,directory):
    template=(work/'karaoke/stable/Electronic.html').read_text(encoding='utf8')
    old,lib1,b1=bind(work/'quantize')
    new,lib2,b2=bind(directory)
    def render(x,a,previous,title,credit,stem,description):
        assert len(x)==44100*16
        clips=[('Original','Mix with vocals',x),('Target',description,a)]
        for label,y in [('Wide INT8',old(x,44100)),('Wide 2 INT8',new(x,44100)),('Steady' if stem=='Remix' else 'HTDemucs',previous)]:
            db=metrics(x-a,a,y)[0]
            clips.extend([(label,'Instrumental',y),(label+' difference',f'Output minus target · {db:.1f} dB',y-a)])
        gain=.91/max(np.max(abs(t[2])) for t in clips)
        buttons=[];waves=[]
        for i,(name,desc,data) in enumerate(clips):
            buttons.append(f'<button aria-pressed="{str(i==0).lower()}">{name}<small>{desc}</small></button>')
            buffer=io.BytesIO(); sf.write(buffer,data*gain,44100,format='WAV',subtype='PCM_16')
            waves.append(base64.b64encode(buffer.getvalue()).decode())
        page=template[:template.index('<h1>')]+f'<h1>{html.escape(title)}</h1><p>16 seconds · Same gain and playhead for every track</p><div class="grid">'+''.join(buttons)+'</div>'+template[template.index('<canvas'):]
        page=page[:page.index('</section>')]+'</section><p>Switch during a phrase to hear what happens to the high notes and percussion. The difference tracks reveal remaining voice and missing instruments.</p><footer>'+credit+'</footer></main>'+page[page.index('<script>'):]
        page=page[:page.index('const sources=')]+f'const sources={waves};\n'+page[page.index('let selected='):]
        page=re.sub('<title>.*?</title>','<title>Wide INT8 vs Wide 2</title>',page)
        decoded=[sf.read(io.BytesIO(base64.b64decode(s)),dtype='int16')[0].astype(int) for s in waves]
        assert all(abs(decoded[i]-decoded[1]-decoded[i+1]).max()<=1 for i in [2,4,6])
        subprocess.run(['node','--check'],input=page.split('<script>')[1].split('</script>')[0].encode(),check=True)
        (directory/(stem+'.html')).write_text(page,encoding='utf8')
        print(stem,title)
    for p in sorted((work/'karaoke').glob('stress*.npz')):
        with np.load(p) as d:
            if str(d['name'])!='Blippy Trance':continue
            a,v=d['backing'],d['voice']
            x=a+v
            break
    # For the known remix, use the prior Steady model as another comparison.
    steady=dll(work/'karaoke/stable/steady.dll')
    render(x,a,steady(x,44100),'Blippy Trance × Under My Skin',
        'Known instrumental and held-out singer. “Blippy Trance” by <a href="https://incompetech.com/">Kevin MacLeod</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>) and “Under My Skin” vocals from <a href="https://github.com/sevagh/OnAir-Music-Dataset">OnAir Music v4</a>. Excerpted, remixed and separated under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>.','Remix','Known backing')
    info={r['sha1']:r for r in csv.DictReader((work/'library/automation/final/accepted.csv').read_text(encoding='utf-8-sig').splitlines())}
    for item in ledger(work,root):
        p=item[1]
        if not p.stem.startswith('30357b44'):continue
        r=info[p.stem]
        x=mix(item)
        with np.load(p) as z:y1=z['voice'].astype('f')
        y2=np.load(Path('labels')/(p.stem+'.npy')).astype('f')
        rms=lambda a:np.mean(a.reshape(60,-1)**2,axis=1)
        po,pn,px=map(rms,[y1,y2,x])
        # Seek a passage that includes a disagreement AND shared detected voice.
        score=((po>.075*px)&(pn<.0025*px))*.9+((pn>.075*px)&(po>.075*px))*.75
        start=int(np.argmax(np.convolve(score,np.ones(16),'valid')))
        span=slice(start*44100,(start+16)*44100)
        title=r['title']
        credit=f'Training excerpt, starting at {start} s. The target is a Big 6x estimate. Neither desktop model is ground truth. Excerpted and separated from <a href="https://archive.org/details/{html.escape(r["identifier"])}">{html.escape(title)}</a> by {html.escape(r["artist"])} under <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>.'
        render(x[span],(x-y2)[span],(x-y1)[span],title,credit,'Teacher','Big 6x estimate')
if __name__=='__main__':main(*map(Path,sys.argv[1:4]))
