"""Probe known instrumental material alone, then add an independent singer."""
from teacher import *
import csv,json
from fractions import Fraction
from demucs.apply import apply_model
from demucs.htdemucs import HTDemucs
from safetensors.torch import load_file
from scipy.signal import butter,sosfilt

def old_teacher(root):
    config=root/'teacher.json';weights=root/'teacher.safetensors'
    assert hashlib.sha256(config.read_bytes()).hexdigest()=='12540373de858920b60002ebfbe17738860dbf2e89df625dc3b7875af2d28491'
    assert hashlib.sha256(weights.read_bytes()).hexdigest()=='d9fa14133cfcc034a6758923bb3a8ca9f8dfd0b582134643bbf83f72c17576dd'
    kw=json.loads(json.loads(config.read_text())['kwargs'])
    kw['segment']=Fraction(kw['segment']['numerator'],kw['segment']['denominator'])
    m=HTDemucs(**kw).eval().cuda()
    m.load_state_dict(load_file(str(weights)))
    def run(x):
        z=torch.from_numpy(x.T.copy())
        ref=z.mean(0)
        raw=apply_model(m,((z-ref.mean())/ref.std().clamp_min(1e-7))[None],shifts=0,overlap=.25,device='cuda',split=True)
        return raw[0,m.sources.index('vocals')].cpu().numpy().T*ref.std().item()
    return run

@torch.inference_mode()
def main(root,k):
    old=old_teacher(root)
    new=Teacher()
    rows=[]
    high=lambda x:sosfilt(butter(4,[4000,15000],fs=44100,btype='bandpass',output='sos'),x,axis=0)
    db=lambda x:10*np.log10(max(1e-12,x))
    energy=lambda x:np.mean(x*x)
    for i,path in enumerate(sorted(k.glob('stress*.npz'))):
        with np.load(path) as d:
            genre=str(d['genre']);name=str(d['name'])
            a,v=[d[s][88200:88200+CHUNK].copy() for s in ('backing','voice')]
        mixed=a+v
        x=torch.tensor(np.stack([a.T,mixed.T]),device='cuda')
        y=new(x).transpose(-1,-2).cpu().numpy()
        for key,pure,voice in [('HTDemucs',old(a),old(mixed)),('Big6x',*y)]:
            # Remnant with a real singer, plus false removal without a singer.
            r=v-voice
            rows.append([key,genre,name,db(energy(pure)/energy(a)),db(energy(high(pure))/energy(high(a))),
                         db(energy(r)/energy(a)),db(energy(high(r))/energy(high(a))),db(energy(r)/energy(v))])
        if i%10==0:print(i,flush=True)
    with open('teacher_check.csv','w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['teacher','genre','track','false_removal_db','false_high_removal_db','mixed_error_db','mixed_high_error_db','remaining_vs_voice_db']);w.writerows(rows)
    for key in ['HTDemucs','Big6x']:
        for genre in ['all','Electronica']:
            selected=[r[3:] for r in rows if r[0]==key and (genre=='all' or r[1]==genre)]
            print(key,genre,len(selected),np.median(selected,0).round(2),flush=True)
if __name__=='__main__':main(*map(Path,sys.argv[1:3]))
