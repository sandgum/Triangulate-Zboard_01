"""Export the small post-filter as fused FP32 layers and stage a separate comparison build."""
from pathlib import Path
import shutil,sys,json
import torch,numpy as np
from hfnet import Treble
from features import old,work
def weights(name,scale,power):
    net=Treble().eval()
    net.load_state_dict(torch.load(name+'.pt',map_location='cpu',weights_only=True))
    params=[]
    with torch.no_grad():
        for i,layer in enumerate([net.enc,*net.layers]):
            conv=torch.nn.utils.fusion.fuse_conv_bn_eval(layer[0],layer[1])
            w=conv.weight.detach().numpy().transpose(2,3,1,0)
            b=conv.bias.detach().numpy()
            if i==0:
                norm=net.scale
                gain=(norm.weight/(norm.running_var+norm.eps).sqrt()).numpy()
                bias=norm.bias.numpy()-norm.running_mean.numpy()*gain
                b=b+bias@w[0,0]
                w=w*gain[None,None,:,None]
            params.extend([(f'hf_w{i}',w),(f'hf_b{i}',b)])
        params.extend([('hf_w5',net.out.weight.detach().numpy()),('hf_b5',net.out.bias.detach().numpy())])
    text=f'#define HF_SCALE {scale:.8f}f\n#define HF_POWER {power:.8f}f\n'
    for k,v in params:
        data=v.flatten()
        text+='static const float '+k+'[]={\n'
        for j in range(0,len(data),12):text+=','.join(f'{x:.9e}f' for x in data[j:j+12])+',\n'
        text+='};\n'
    print('post-filter coefficient bytes',sum(v.size for _,v in params)*4)
    return text
def change(x,a,b):
    assert a in x,a
    return x.replace(a,b)
def stage(dest,name,scale,power):
    ref=old/'release'
    dest.mkdir(exist_ok=True)
    for folder in ['runtime','wide']:
        (dest/folder).mkdir(exist_ok=True)
        for f in ['separator.c','infer.c','separator.h','stereo.inc','quant.inc','offsets.h','delayed_weights.h']:
            shutil.copy(ref/'runtime'/f,dest/folder/f)
    for f in ['w8.bin','w8.json','wide.c','audio.hpp','route.hpp','switch_test.cpp','build.cmd']:
        shutil.copy(ref/f,dest/f)
    shutil.copy(ref/'w8.bin',dest/'wide/w8.bin')
    head=(ref/'runtime/separator.h').read_text()
    head=change(head,'    unsigned frame;', '''    unsigned frame;
    float hf_hist[19][36][16],hf_input[36][20],hf_last[36][16],hf_cut[36][2];
    float hf_mid[1024],hf_side[1024];''')
    (dest/'runtime/separator.h').write_text(head)
    text=(ref/'runtime/stereo.inc').read_text()
    text=change(text,'static void frame(separator_t *s)',weights(name,scale,power)+'\n'+Path('hf.inc').read_text()+'\nstatic void frame(separator_t *s)')
    text=change(text,'            float p=.5f*(mid+side),q=.5f*(mid-side);','''            s->hf_mid[k]=mid;s->hf_side[k]=side;
        }
    }
    if(t>=STEREO_AHEAD)hf_step(s,t,x);
    for(int k=0;k<1024;k++){
            float mid=s->hf_mid[k],side=s->hf_side[k];
            if(k>=160){
                float h=fminf(1.f,fmaxf(0.f,(k*s->rate*(1.f/FFT_N)-3650.f)/1400.f));
                float *cut=s->hf_cut[(k-160)/24];
                complex_pair_t left=x[k],right=x[FFT_N-k];
                float mr=.5f*(left.re+right.re),mi=.5f*(left.im-right.im);
                float sr=.5f*(left.im+right.im),si=.5f*(right.re-left.re);
                float pm=mr*mr+mi*mi,ps=sr*sr+si*si;
                float protect=.18f+.82f*pm/(pm+3.f*ps+1.e-8f);
                mid*=1.f-h*cut[0]*protect;
                side*=1.f-h*cut[1]*.30f;
            }
            float p=.5f*(mid+side),q=.5f*(mid-side);''')
    text=change(text,'        }\n    }\n    fft(s,1);','    }\n    fft(s,1);')
    (dest/'runtime/stereo.inc').write_text(text)
    (dest/'wide.rc').write_text('101 RCDATA "w8.bin"\n')
    m=(ref/'mix.hpp').read_text()
    m=change(m,'for(int id:{101,102}){','{')
    m=change(m,'MAKEINTRESOURCEW(id)','MAKEINTRESOURCEW(101)')
    m=change(m,'int n=(id==101?bind_model:bind_next)(weights,SizeofResource(exe,info));','int n=bind_model(weights,SizeofResource(exe,info));')
    m=change(m,'}\n        return int(sizeof(separator_t));','''int next=bind_next(weights,SizeofResource(exe,info));
        if(next<=0)throw E_FAIL;
        return next;
        }''')
    m=change(m,'Wide=8, Next=9','Wide=8, Next=9, Half=10')
    m=change(m,'mode==Mode::Next?2:1','mode==Mode::Next?2:mode==Mode::Half?3:1')
    m=change(m,'(i==target?1.f-old:0.f)','(1.f-old)*(target==3?(i?0.5f:0.f):(i==target?1.f:0.f))')
    (dest/'mix.hpp').write_text(m.replace('Original, Wide, Wide 2','Original, Wide 2, Zieve_02'))
    test=(dest/'switch_test.cpp').read_text()
    test=change(test,'{1,2,1,2,0,2}','{1,3,2,3,0,2}')
    test=change(test,'?Mode::Next:Mode::Original','?Mode::Next:target==3?Mode::Half:Mode::Original')
    test=change(test,'Pair prev=reference[3*frame+from],next=reference[3*frame+target];','''auto sample=[&](int n){
                if(n!=3)return reference[3*frame+n];
                auto a=reference[3*frame+1],r=reference[3*frame+2];
                return Pair{(a.l+r.l)*.5f,(a.r+r.r)*.5f};
            };
            Pair prev=sample(from),next=sample(target);''')
    (dest/'switch_test.cpp').write_text(test)
    ui=(ref/'ZboardCompare.cpp').read_text(encoding='utf8')
    ui=change(ui,'Wide INT8 vs Wide 2','Wide 2 vs Zieve_02')
    ui=change(ui,'L"Wide INT8"','L"Wide 2 INT8"')
    ui=change(ui,'L"Wide 2 INT8",Mode::Next','L"Zieve_02",Mode::Next')
    ui=change(ui,'Compare both INT8 models at the same volume.','Zieve_02 adds a second pass for high vocal sounds.')
    ui=change(ui,'firstWide,secondWide','firstWide,halfWide,secondWide')
    ui=change(ui,'Zieve_02 adds a second pass for high vocal sounds.','Zieve_02 applies the treble filter at half or full strength.')
    ui=change(ui,'90:148','90:109')
    ui=change(ui,'column*156,145,148','column*117,145,109')
    ui=change(ui,'secondWide=choice(L"Zieve_02",Mode::Next,2);','halfWide=choice(L"Half",Mode::Half,2);\n        secondWide=choice(L"Full",Mode::Next,3);')
    ui=change(ui,'LOWORD(wp)==9)','LOWORD(wp)==9||LOWORD(wp)==10)')
    (dest/'ZieveCompare.cpp').write_text(ui,encoding='utf8')
    header=(dest/'audio.hpp').read_text()
    (dest/'audio.hpp').write_text(change(header,'mode{Mode::Next}','mode{Mode::Half}'))
    (dest/'selection.json').write_text(json.dumps(dict(name=name,scale=scale,power=power)))
if __name__=='__main__':stage(Path(sys.argv[1]),sys.argv[2],float(sys.argv[3]),float(sys.argv[4]))
