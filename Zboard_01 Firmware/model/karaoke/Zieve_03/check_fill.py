"""Measure the compiled generator with its mixture-conditioned coefficients frozen."""
from measure import *
from tune import mod,options
from abcheck import get
from karaoke import Karaoke
from scipy.signal import resample_poly
from concurrent.futures import ThreadPoolExecutor
import subprocess,ctypes as ct
def build(d):
    src=d/'runtime'
    s=(src/'stereo.inc').read_text()
    insert='''    if(trace && t-STEREO_AHEAD < capacity){
        float *q=trace+6400*(t-STEREO_AHEAD);
        memcpy(q,s->hf_mid,4096);memcpy(q+1024,s->hf_side,4096);
        memcpy(q+2048,s->gen_gain,1024);
    }
'''
    s=s.replace('    const zz_t phases[4]',insert+'    const zz_t phases[4]')
    marker='        s->gen_c[k]=ztimes(stereo,qd*qd);'
    assert marker in s
    s=s.replace(marker,'''        if(trace && t-STEREO_AHEAD<capacity){
            float *dest=trace+6400*(t-STEREO_AHEAD)+2304+4*k;
            zz_t sc=ztimes(u,hole*qd*qd),st=ztimes(osc,hole*cap*qp*qp);
            dest[0]=sc.re;dest[1]=sc.im;dest[2]=st.re;dest[3]=st.im;
        }
'''+marker)
    code='static __declspec(thread) float *trace;\nstatic __declspec(thread) unsigned capacity;\n'+(src/'separator.c').read_text().replace('#include "stereo.inc"',s)+'\n'+(src/'infer.c').read_text()+'''
__declspec(dllexport) int capture(const int16_t* x,float* out,int frames,int rate,float* data,unsigned n){
    trace=data;capacity=n;
    int size=run(x,out,frames,rate,1);
    trace=NULL;return size;
}
'''
    (src/'trace.c').write_text(code)
    (d/'trace.cmd').write_text('@echo off\ncall "C:\\Program Files\\Microsoft Visual Studio\\2022\\Community\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\ncl /nologo /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_KARAOKE /DSTEM_DELAYED /DSTEM_REFINED /LD runtime\\trace.c /Fe:runtime\\trace.dll\n')
    (d/'trace.cmd').write_text((d/'trace.cmd').read_text().replace('trace.dll','exact.dll'))
    subprocess.run(['cmd.exe','/d','/c','trace.cmd'],check=True,cwd=d)
class Kernel:
    def __init__(self,folder,trace):
        self.lib=ct.CDLL(str((folder/'runtime'/('exact.dll' if trace else 'wide.dll')).resolve()))
        self.buf=np.fromfile(folder/'w8.bin','u1')
        self.lib.bind_model.argtypes=[ct.c_void_p,ct.c_uint]
        self.size=self.lib.bind_model(self.buf.ctypes.data,len(self.buf))
        assert self.size>0
        self.trace=trace
        self.run=self.lib.capture if trace else self.lib.run
        self.run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int]+([ct.c_void_p,ct.c_uint] if trace else [ct.c_int])
    def __call__(self,x,rate):
        y=np.empty(x.shape,'f')
        args=(x.ctypes.data,y.ctypes.data,len(x),rate)
        if self.trace:
            data=np.full(((len(x)+1023)//1024+1,6400),np.nan,'f')
            assert self.run(*args,data.ctypes.data,len(data))>0
            assert np.isfinite(data).all()
            return y/32768,torch.from_numpy(data)
        assert self.run(*args,1)>0
        return y/32768
def main(d,root):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    if not (d/'runtime/exact.dll').exists():build(d)
    gen=Kernel(d,True);prior=Kernel(hf/'release',False)
    print('state sizes',prior.size,gen.size,flush=True)
    cases=bench.items(work,root)+[('F9',k,(v,a),44100) for k,v,a in female()]
    net=Karaoke().eval()
    @torch.inference_mode()
    def check(task):
        info=(task[0] if task[0]!='HTDemucs' else 'Big6x',task[1],task[3])
        r=task[3]
        v,a=get(task);x=v+a
        pcm=np.ascontiguousarray(np.rint(x*(30000/np.max(abs(x)))),dtype='i2')
        y,params=gen(pcm,r)
        v,a,zv,za=bench.prepare(net,v,a,r,'cpu')
        mask=F.pad(params[:,:2048].reshape(-1,2,1024).transpose(0,1)[None],(0,1),value=1)
        gains=params[:,2048:2304].reshape(-1,64,4).clone()
        gains[...,2]=gains[...,3]*1.25
        m,s=mask[0,:,:,:1024]
        c,t=torch.view_as_complex(params[:,2304:].reshape(-1,1024,2,2)).unbind(-1)
        f=torch.arange(1024)*r/2048
        hole=(1-m)*(f/400).clamp(0,1)
        op=c,t,hole*(.5+.5*s)*s**4,hole*((f-2500)/1800).clamp(0,1)*s**4
        ay=net.synth(render(za,mask,op,gains));vy=net.synth(render(zv,mask,op,gains))
        a0,v0=net.synth(za*mask),net.synth(zv*mask)
        mixed=ay+vy
        rec=torch.stack([mixed[0,0]+mixed[0,1],mixed[0,0]-mixed[0,1]],-1).numpy()[:len(y)]
        err=float(np.mean((y-rec)**2)**.5*32768)
        assert np.isfinite(err) and err<4,(info,'reconstruction',err)
        out=[]
        for frac in (0,.5,1):
            ya=a0+frac*(ay-a0);yv=v0+frac*(vy-v0)
            result=metrics(net,r,v,a,yv,ya)[0].numpy()
            out.append([*info,*result,err])
        return out
    v,a=get(cases[100]);x=(v+a)[:6*44100]
    for r in (44100,48000):
        u=x if r==44100 else resample_poly(x,160,147,axis=0)
        pcm=np.ascontiguousarray(np.rint(u*(30000/np.max(abs(u)))),dtype='i2')
        refs=np.stack((pcm.astype('f')/32768,prior(pcm,r),gen(pcm,r)[0]),1)
        assert np.isfinite(refs).all() and abs(refs[:,1]-refs[:,2]).max()>.0001
        refs.tofile(d/f'pair{r}.pcm')
    print('reconstruction smoke',check(cases[26])[-1][-1],flush=True)
    if not (d/'switch_test.exe').exists():subprocess.run(['cmd.exe','/d','/c','build.cmd switch_test'],cwd=d,check=True)
    subprocess.run([str((d/'switch_test.exe').resolve())],cwd=d,check=True)
    start=time.monotonic()
    out=[]
    with ThreadPoolExecutor(3) as pool:
        for i,item in enumerate(pool.map(check,cases)):
            out.append(item)
            if i%25==0:print('completed',i+1,round(time.monotonic()-start,1),flush=True)
    for name,rows in zip(('Zieve_02','Half','Zieve_03'),zip(*out)):
        with (d/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(['group','track','rate',*fields,'mix_reconstruction_rms']);w.writerows(rows)
    print('all verified')
if __name__=='__main__':main(Path('release'),Path(sys.argv[1]))
