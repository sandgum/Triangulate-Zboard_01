"""Standalone Zieve_02 Full vs Zieve_03 runtime and Windows comparison build."""
from measure import *
import shutil,stage_hf
def write_player(dst):
    source=hf/'release'
    for sub in ('wide','runtime'):
        folder=dst/sub;folder.mkdir(exist_ok=True)
        for name in ['separator.h','separator.c','stereo.inc','quant.inc','delayed_weights.h','offsets.h','infer.c']:
            shutil.copyfile(source/'runtime'/name,folder/name)
    for name in ['wide.c','wide.rc','w8.bin','w8.json','mix.hpp','build.cmd','switch_test.cpp','route.hpp']:
        shutil.copyfile(source/name,dst/name)
    text=(source/'audio.hpp').read_text().replace('mode{Mode::Half}','mode{Mode::Wide}')
    (dst/'audio.hpp').write_text(text)
    ui=(source/'ZieveCompare.cpp').read_text(encoding='utf8')
    ui=ui.replace('Wide 2 vs Zieve_02','Zieve_02 vs Zieve_03')
    ui=ui.replace('Zieve_02 applies the treble filter at half or full strength.','Zieve_03 adds a reconstruction pass to Zieve_02 Full.')
    ui=ui.replace('L"Wide 2 INT8"','L"Zieve_02"').replace('L"Half"','L"Half fill"').replace('L"Full"','L"Zieve_03"')
    (dst/'ZieveCompare.cpp').write_text(ui,encoding='utf8')
def stage(dst,model,levels):
    dst.mkdir(exist_ok=True)
    write_player(dst)
    root=dst/'runtime'
    stage_hf.Treble=Fill
    w=stage_hf.weights(model,1.,1.)
    w=w[w.index('static const'):].replace('hf_','gen_')
    limits=[a*b for a,b in zip(levels,[1.2,.90,.48,.88])]
    w+='static const float gen_limit[4]={'+','.join(f'{f:.7f}f' for f in limits)+'};\n'
    h=(root/'separator.h').read_text().replace('    unsigned frame;','''    unsigned frame;
    float gen_input[64][20],gen_hist[19][64][16],gen_last[64][16],gen_gain[64][4];
    complex_pair_t prev_y[4][1024],prev_w[4][1024],gen_c[1024],gen_t[1024];
    float gen_e[1024],gen_r[1024],gen_prev_mask[1024];''')
    (root/'separator.h').write_text(h)
    s=(root/'stereo.inc').read_text()
    chunk=s[s.index('    int base=0;'):s.index('    for(int j=0;j<36;j++)for(int c=0;c<2;c++){')]
    chunk=chunk.replace('hf_','gen_').replace('gen_add','hf_add').replace('36','64')
    impl=Path('fill.inc').read_text().replace('    // TEMPORAL_LAYERS',chunk)
    insert=s.index('static void frame(separator_t *s)')
    s=s[:insert]+w+'\n'+impl+'\n'+s[insert:]
    lo=s.index('            float p=.5f*(mid+side)')
    hi=s.index('    fft(s,1);',lo)
    s=s[:lo]+'''            s->hf_mid[k]=mid;s->hf_side[k]=side;
    }
    if(t>=STEREO_AHEAD)fill_step(s,t,x);
'''+s[hi:]
    (root/'stereo.inc').write_text(s)
    (dst/'selection.json').write_text(json.dumps(dict(model=model,levels=levels,profile='sustain',width_from_texture=1.25)))
if __name__=='__main__':stage(Path(sys.argv[1]),sys.argv[2],list(map(float,sys.argv[3:7])))
