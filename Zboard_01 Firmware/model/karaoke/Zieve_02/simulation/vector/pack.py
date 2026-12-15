"""Run from the simulation directory. Input is the original Wide 2 W8 export."""
from pathlib import Path
import hashlib, json, sys
import numpy as np

base=Path(sys.argv[1])
original=(base/'w8.bin').read_bytes()
if hashlib.sha256(original).hexdigest()!='cbc9fda0cce2e45723115367b462157084c739dd14081891824d47ab7c855ee1':
    raise ValueError('Expected the Zieve_02 Wide 2 INT8 export matching offsets.h')
weights=bytearray(original)
widths={16,32,64,96}
end=0
for info in json.loads((base/'w8.json').read_text())['layers'].values():
    co,ci,t,k=info['shape']
    width=ci*k
    start,stop=info['weight'],info['scale']
    assert start==end and start%16==width%16==0 and info['bias']==stop+4*co
    end=info['bias']+4*co
    widths.add(width)
    src=np.frombuffer(weights,np.int8,stop-start,start).reshape(t,width,co)
    rows=src.transpose(0,2,1).copy()
    weights[start:stop]=rows.tobytes()
    assert rows.transpose(0,2,1).tobytes()==original[start:stop]
assert end==len(weights)
if hashlib.sha256(weights).hexdigest()!='612e8d9513dfbfe9cd1ae7d9323f69c84503523e2e0be09ef06f76b24d637549':
    raise ValueError('Unexpected layer layout for this kernel')
Path('main/w8v.bin').write_bytes(weights)

# a0=input, a1=matrix of signed rows, a2=outputs, a3=row count.
# All widths are multiples of 16. No speculative load past the final row.
asm=['.text']
header=['#pragma once','#include <stdint.h>']
switch=[]
for n,bits in [(n,8) for n in sorted(widths)]+[(n,16) for n in [32,64,128,192]]:
    name=f'z_dot{bits}_{n}'
    header.append(f'extern void {name}(const int{bits}_t *,const int{bits}_t *,int32_t *,int);')
    if bits==8: switch.append(f'case {n}: {name}(x,w,r,rows);break;')
    count=n//16
    asm+=['.balign 4',f'.global {name}',f'.type {name},@function',name+':']
    if count<=6:
        asm += [f'esp.vld.128.ip q{i},a0,16' for i in range(count)]
    asm += ['1:', 'esp.zero.xacc','esp.vld.128.ip q6,a1,16']
    for i in range(count):
        if count>6: asm+=['esp.vld.128.ip q0,a0,16']
        pair=f'q{i if count<=6 else 0},q{6+i%2}'
        asm += [f'esp.vmulas.s{bits}.xacc.ld.ip q{7-i%2},a1,16,{pair}' if i<count-1 else f'esp.vmulas.s{bits}.xacc '+pair]
    if count>6: asm+=[f'addi a0,a0,-{n}']
    asm+=['esp.movx.r.xacc.l a4','sw a4,0(a2)','addi a2,a2,4','addi a3,a3,-1','bnez a3,1b','ret',f'.size {name},.-{name}']
header+=['static inline void rows8(const int8_t *x,const int8_t *w,int32_t *r,int rows,int n){',
         'switch(n){',*switch,'default: __builtin_trap();','}}']
Path('main/zvec.S').write_text('\n'.join(asm)+'\n')
Path('main/zvec.h').write_text('\n'.join(header)+'\n')
print('Packed',len(weights),'bytes. SIMD widths',sorted(widths))
