"""Desktop parity harness. Substitute scalar integer products for XACC only."""
from pathlib import Path
import re,shutil,subprocess,sys
name=sys.argv[1]
src=Path('main')
build=Path(name+'-native')
build.mkdir(exist_ok=True)
for file in ['separator.c','separator.h','stereo.inc','quant.inc','offsets.h','vector.inc','delayed_weights.h','student.h']:
    if not (src/file).exists():continue
    s=(src/file).read_text().replace('__attribute__((aligned(16)))','').replace('__attribute__((always_inline))','').replace('restrict ','__restrict ')
    s=s.replace('_Pragma("GCC unroll 8")','').replace('#pragma GCC unroll 8','').replace('#pragma GCC unroll 4','')
    s=s.replace('#include "esp_heap_caps.h"', '''#include <stdlib.h>
#define heap_caps_aligned_alloc(al,n,cap) malloc(n)
#define heap_caps_free free''')
    s=re.sub(r'float v; asm\("fmax.s.*','return fmaxf(a,b);',s)
    s=re.sub(r'float v; asm\("fmin.s.*','return fminf(a,b);',s)
    s=re.sub(r'asm\("fcvt.*?"=r"\((\w+)\):"f"\((\w+)\)\);',r'\1=(int)nearbyintf(\2);',s)
    s=re.sub(r'unsigned now; asm volatile.*','return 0;',s)
    s=re.sub('extern const uint8_t zbin.*','static const uint8_t *zbin,*zend;',s)
    s=re.sub('extern const uint8_t zend.*','',s)
    (build/file).write_text(s)
header='#include <stdint.h>\n#define __builtin_trap abort\n'
for bits,sizes in [(8,[16,32,64,96,128,144,192,320,768]),(16,[32,64,96,128,192])]:
    for width in sizes:
        n=width*8//bits
        stride=96 if bits==16 and width==96 else n
        header+=f'''static inline void z_dot{bits}_{width}(const int{bits}_t *x,const int{bits}_t *w,int32_t *r,int rows){{
        for(int i=0;i<rows;i++,w+={stride}){{int v=0;
        for(int k=0;k<{n};k++)v+=x[k]*w[k]; r[i]=v;}}
        }}
        '''
z=(src/'zvec.h').read_text()
(build/'zvec.h').write_text(header+z[z.index('static inline void rows8'):].split('extern void')[0])
s=(build/'separator.c').read_text()+'''
__declspec(dllexport) int bind_model(const uint8_t *p,unsigned size){
    zbin=p;zend=p+size;return zieve_prepare();
}
'''+(Path('../highs/release/runtime/infer.c').read_text())
(build/'separator.c').write_text(s)
(build/'compile.cmd').write_text(r'''@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
cl /nologo /O2 /MT /fp:fast /arch:AVX2 /std:c11 /DSTEM_KARAOKE /DSTEM_DELAYED /DSTEM_REFINED /LD separator.c /Fe:test.dll
''')
subprocess.run(['cmd.exe','/d','/c','compile.cmd'],cwd=build,check=True)
