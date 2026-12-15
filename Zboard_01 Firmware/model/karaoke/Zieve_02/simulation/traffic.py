"""Re-run the same stimulus through instrumented host C, counting unique pointwise reads.
Count only 1-position global layers. No timing measurements use the host processor."""
from pathlib import Path
import subprocess,shutil,sys,csv
src=Path(sys.argv[1])/'runtime'
d=Path('traffic');d.mkdir(exist_ok=True)
for name in ['separator.c','separator.h','offsets.h','delayed_weights.h','stereo.inc']:shutil.copy(src/name,d/name)
s=(src/'quant.inc').read_text()
before='if(q) for(int j=0;j<co;j++)acc[j]+=q*(int)w[j];'
assert s.count(before)==1
(d/'quant.inc').write_text('unsigned mac_count,bytes_unique;\n'+s.replace(before,'''if(q){
                    mac_count+=co;
                    if(n==1)bytes_unique+=co;
                    for(int j=0;j<co;j++)acc[j]+=q*(int)w[j];
                }'''))
(d/'count.c').write_text('''#include <stdio.h>
#include <stdlib.h>
#include "separator.h"
#include "offsets.h"
extern int bind_model(const uint8_t*,unsigned);
extern unsigned mac_count,bytes_unique;
int main(int argc,char **argv){
    FILE *weights=fopen(argv[1],"rb"),*pcm=fopen(argv[2],"rb");
    uint8_t *w=malloc(QUANTIZED_SIZE);
    separator_t *s=malloc(sizeof *s);
    if (!weights||!pcm||!w||!s||fread(w,1,QUANTIZED_SIZE,weights)!=QUANTIZED_SIZE||bind_model(w,QUANTIZED_SIZE)<=0) return 1;
    puts("rate,hop,nonzero_int8_macs,unique_global_weight_bytes");
    for(int i=0;i<2;i++){
        int rate=i==0?48000:44100;
        separator_init(s,rate);
        for(int k=0;k<56;k++){
            mac_count=bytes_unique=0;
            for(int j=0;j<1024;j++){
                int16_t f[4];if(fread(f,2,4,pcm)!=4)return 2;
                float a=f[0],b=f[1];separator_sample(s,BACKING,&a,&b);
            }
            printf("%d,%d,%u,%u\\n",rate,k,mac_count,bytes_unique);
        }
    }
}''')
(d/'make.cmd').write_text('@echo off\ncall "C:\\Program Files\\Microsoft Visual Studio\\2022\\Community\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul\ncl /nologo /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_KARAOKE /DSTEM_DELAYED /DSTEM_REFINED separator.c count.c /Fe:count.exe\n')
subprocess.run(['cmd.exe','/d','/c','make.cmd'],check=True,cwd=d)
with open('traffic.csv','w') as f:subprocess.run([str((d/'count.exe').resolve()),str(src.parent/'w8.bin'),'main/music.bin'],stdout=f,check=True)
