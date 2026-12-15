"""Log the masks actually used by C. Check the reconstructed mix against the real time-domain output."""
import ctypes as ct,sys,os,shutil,subprocess,csv,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import torch,numpy as np
from pitch_eval import female,pitchscore,extra,audio
from benchmark import prepare,measure,items,summary,FIELDS
def get(t):
    return t[2] if t[0]=='F9' else audio(t)
from karaoke import Karaoke,H
from scipy.signal import resample_poly
def build(directory):
    commands=['@echo off','call "C:\\Program Files\\Microsoft Visual Studio\\2022\\Community\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul']
    for src in ['wide','runtime']:
        base=directory/src
        s=(base/'stereo.inc').read_text()
        assert s.count('float p=.5f*(mid+side)')==1
        s=s.replace('float p=.5f*(mid+side)','if(trace && t>=STEREO_AHEAD && t-STEREO_AHEAD < capacity){unsigned offset=(t-STEREO_AHEAD)*2048; trace[offset+k]=mid;trace[offset+1024+k]=side;}\n            float p=.5f*(mid+side)')
        src_text=(base/'separator.c').read_text().replace('#include "stereo.inc"',s)
        traced='static __declspec(thread) float *trace;\nstatic __declspec(thread) unsigned capacity;\n'+src_text+'\n'+(base/'infer.c').read_text()+'''
__declspec(dllexport) int traced(const int16_t* x,float* out,int frames,int rate,float* masks,unsigned n){
    trace=masks;capacity=n;
    int r=run(x,out,frames,rate,1);
    trace=NULL;return r;
}
'''
        (base/'trace.c').write_text(traced)
        commands.append(f'cl /nologo /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_KARAOKE /DSTEM_DELAYED /DSTEM_REFINED /LD {src}\\trace.c /Fe:{src}\\trace.dll || exit /b 1')
    (directory/'trace.cmd').write_text('\n'.join(commands))
    subprocess.run(['cmd.exe','/d','/c','trace.cmd'],check=True,cwd=directory)
class Processor:
    def __init__(self,base,path):
        self.lib=ct.CDLL(str((base/'trace.dll').resolve()))
        self.w=np.fromfile(path,'u1')
        self.lib.bind_model.argtypes=[ct.c_void_p,ct.c_uint]
        assert self.lib.bind_model(self.w.ctypes.data,len(self.w))>0
        self.lib.traced.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_void_p,ct.c_uint]
    def __call__(self,pcm,rate):
        y=np.empty(pcm.shape,'f')
        masks=np.full(((len(pcm)+H-1)//H+1,2,1024),np.nan,'f')
        assert self.lib.traced(pcm.ctypes.data,y.ctypes.data,len(y),rate,masks.ctypes.data,len(masks))>0
        assert np.isfinite(y).all() and np.isfinite(masks).all()
        return y/32768,torch.nn.functional.pad(torch.from_numpy(masks).transpose(0,1)[None],(0,1),value=1)
def test(work,root,directory,smoke):
    torch.set_num_threads(1)
    build(directory)
    procs=[Processor(directory/'wide',directory/'wide/w8.bin'),Processor(directory/'runtime',directory/'w8.bin')]
    records=items(work,root)
    records.extend(('F9',k,(v,a),44100) for k,v,a in female())
    v,a=get(records[100])
    for rate in [44100,48000]:
        x=(v+a)[:44100*6]
        if rate!=44100:x=resample_poly(x,160,147,axis=0)
        pcm=np.ascontiguousarray((x*(30000/np.max(abs(x)))).round(),dtype='i2')
        refs=np.stack([pcm.astype('f')/32768]+[p(pcm,rate)[0] for p in procs],axis=1)
        assert np.mean((refs[:,1]-refs[:,2])**2)>1.e-10
        refs.tofile(directory/f'pair{rate}.pcm')
    subprocess.run(['cmd.exe','/d','/c','build.cmd switch_test'],cwd=directory,check=True)
    subprocess.run([str((directory/'switch_test.exe').resolve())],cwd=directory,check=True)
    net=Karaoke().eval()
    @torch.inference_mode()
    def one(task):
        v,a=get(task)
        x=v+a
        rate=task[3]
        pcm=np.ascontiguousarray(np.rint(x*(30000/np.max(abs(x)))),dtype='i2')
        v,a,zv,za=prepare(net,v,a,rate,'cpu')
        rows=[]
        for proc in procs:
            y,m=proc(pcm,rate)
            ya,yv=net.synth(za*m),net.synth(zv*m)
            pitch=pitchscore(net,v,yv) if task[0]=='F9' else torch.zeros(1,2)
            metrics=torch.cat([measure(net,rate,v,a,yv,ya),extra(net,rate,a,v,ya,yv),pitch],1).numpy()[0]
            mix=ya+yv
            rec=torch.stack([mix[0,0]+mix[0,1],mix[0,0]-mix[0,1]],1).numpy()[:len(y)]
            err=(np.mean((y-rec)**2)**.5)*32768
            assert err<2,(err,task)
            rows.append([task[0] if task[0]!='HTDemucs' else 'Big6x',task[1],rate,*metrics,err])
        return rows
    start=time.monotonic()
    if smoke:records=records[100:103]
    result=[]
    with ThreadPoolExecutor(4) as pool:
        for i,rows in enumerate(pool.map(one,records)):
            result.append(rows)
            if i%20==0:print('completed',i+1,round(time.monotonic()-start,2),flush=True)
    for name,rows in zip(['wide','next'],zip(*result)):
        with (directory/(name+'_measurements.csv')).open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(['group','track','rate',*FIELDS,'v8','a8','res8','highpitch','frames','reconstruction_pcm_rms']);w.writerows(rows)
        if not smoke:
            for g,r in summary(rows).items():print(name,g,r.round(3))
        else:print(rows[0])
if __name__=='__main__':test(*map(Path,sys.argv[1:4]),'--smoke' in sys.argv)
