"""Make an optional, isolated diagnostic build. Only run in the bench directory."""
from pathlib import Path
import sys
sim=Path(__file__).resolve().parent
src=sim/'main'
assert 'project(zieve_bench)' in (sim/'CMakeLists.txt').read_text()
files=['stereo.inc','bench.c','quant.inc']
stock=sim/'uninstrumented'
def patch(f,before,after):
    p=src/f;s=p.read_text()
    assert s.count(before)==1,(f,before)
    p.write_text(s.replace(before,after))
if sys.argv[1]=='on':
    stock.mkdir(exist_ok=True)
    for name in files:
        assert not (stock/name).exists()
        (stock/name).write_bytes((src/name).read_bytes())
    patch('quant.inc','static void qconv(','''unsigned global_bytes,active_macs;
static void qconv(''')
    patch('quant.inc','if(q) for(int j=0;j<co;j++)acc[j]+=q*(int)w[j];','''if(q){
                active_macs+=co;
                if(n==1)global_bytes+=co;
                for(int j=0;j<co;j++)acc[j]+=q*(int)w[j];
                }''')
    patch('stereo.inc','static void frame(separator_t *s)','''unsigned zcenter,zwide,zhigh;
static inline unsigned ticks(void){
    unsigned now; asm volatile("csrr %0, mcycle":"=r"(now)::"memory");return now;
}
static void frame(separator_t *s)''')
    patch('stereo.inc','    estimate(s);','''    unsigned start=ticks();
    estimate(s);
    zcenter=ticks()-start;''')
    patch('stereo.inc','    model_step(s,t);','''    global_bytes=0;
    active_macs=0;
    start=ticks();
    model_step(s,t);
    zwide=ticks()-start;''')
    patch('stereo.inc','    if(t>=STEREO_AHEAD)hf_step(s,t,x);','''    start=ticks();
    if(t>=STEREO_AHEAD)hf_step(s,t,x);
    zhigh=ticks()-start;''')
    patch('bench.c','    for(int test=0;test<2;test++){','    for(int test=0;test<1;test++){')
    patch('bench.c','            vTaskDelay(1);',r'''            extern unsigned global_bytes,active_macs,zcenter,zwide,zhigh;
            if(k>=0)printf("ZCOST hop=%d center=%u wide=%u highs=%u global_bytes=%u int8_macs=%u\n",k,zcenter,zwide,zhigh,global_bytes,active_macs);
            vTaskDelay(1);''')
elif sys.argv[1]=='off':
    for name in files:
        (src/name).write_bytes((stock/name).read_bytes())
        (stock/name).unlink()
else:raise ValueError('expected on or off')
