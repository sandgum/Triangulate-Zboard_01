#include "esp_heap_caps.h"
#include "zvec.h"
#include <stdbool.h>
// Use RV32F min/max directly on the finite PCM/activation path. Avoid software
// signalling-NaN checks on each hidden unit. No global fast-math or reassociation.
static inline float zmax(float a,float b){
    float v; asm("fmax.s %0,%1,%2":"=f"(v):"f"(a),"f"(b));return v;
}
static inline float zmin(float a,float b){
    float v; asm("fmin.s %0,%1,%2":"=f"(v):"f"(a),"f"(b));return v;
}
#define fmaxf zmax
#define fminf zmin
// Inputs to zlog2 are finite positive normal values from power ratios.
// log2(m) via 2*atanh((m-1)/(m+1)), |argument| <= 1/3.
static inline float zlog2(float a){
    union {float f; uint32_t u;} x={a};
    int e=(x.u>>23)-127;
    x.u=(x.u&0x7fffff)|0x3f800000;
    float y=(x.f-1)/(x.f+1),r=y*y;
    return (float)e+y*(2.88539008f+r*(.9617967f+r*(.577078f+r*(.41220f+r*.3206f))));
}
static inline float zsigmoid(float x){
    x=fmaxf(-16,fminf(16,x));
    float t=x*(-1.44269504f);
    int n;
    asm("fcvt.w.s %0,%1,rne":"=r"(n):"f"(t));
    union {uint32_t u;float f;} scale={(uint32_t)(n+127)<<23};
    float v=(t-n)*.69314718f;
    return 1.f/(1.f+scale.f*(1+v*(1+v*(.5f+v*(.16666667f+v*(.04166667f+v*.00833333f))))));
}
// Keep enough guard bits for the full signed sum in XACC.L even on correlated inputs.
_Static_assert(96*4095*4095 < INT32_MAX,"centre accumulator range");
typedef struct {
    int8_t __attribute__((aligned(16))) m0[96*64],m1[64*96],m2[32*64],m3[16*32];
    int16_t __attribute__((aligned(16))) r0[16*32],r1[8*16];
    float s0[96],s1[64],s2[32],s3[16],t0[16],t1[8];
} centre_t;
static centre_t *ct;
static inline float quant16(const float *x,int n,int16_t *out){
    float top=1e-12f;
    #pragma GCC unroll 8
    for(int j=0;j<n;j++) top=fmaxf(top,fabsf(x[j]));
    float inv=4095.f/top;
    #pragma GCC unroll 8
    for(int j=0;j<n;j++){
        int a;
        float v=x[j]*inv;
        asm("fcvt.w.s %0,%1,rne":"=r"(a):"f"(v));
        out[j]=a;
    }
    return top*(1.f/4095.f);
}
static inline float quant8(const float *restrict x,int n,int8_t *restrict out){
    float peak=1e-8f;
    #pragma GCC unroll 8
    for(int i=0;i<n;i++)peak=fmaxf(peak,fabsf(x[i]));
    float sx=peak/127.f,inv=1.f/sx;
    #pragma GCC unroll 8
    for(int k=0;k<n;k++){
        int v;
        float y=x[k]*inv;
        asm("fcvt.w.s %0,%1,rne":"=r"(v):"f"(y));
        out[k]=v;
    }
    return sx;
}

bool zieve_prepare(void){
    if(ct)return true;
    centre_t *c=heap_caps_aligned_alloc(64,sizeof *c,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    if(!c)return false;
#define PACK(quant,w,d,s,n,r) for(int i=0;i<r;i++)c->s[i]=quant(w+i*n,n,c->d+i*n)
    PACK(quant8,w0,m0,s0,64,96);
    PACK(quant8,w1,m1,s1,96,64);
    PACK(quant8,w2,m2,s2,64,32);
    PACK(quant8,w3,m3,s3,32,16);
    PACK(quant16,refine_w0,r0,t0,32,16);
    PACK(quant16,refine_w1,r1,t1,16,8);
#undef PACK
    ct=c;
    return true;
}
#define DENSE(x,w,b,s,y,n,r,fn) do { \
    int16_t __attribute__((aligned(16))) inq[n]; \
    int32_t sum[r]; \
    float sx=quant16(x,n,inq); \
    fn(inq,ct->w,sum,r); \
    _Pragma("GCC unroll 8") \
    for(int i=0;i<r;i++) y[i]=fmaxf(0.f,b[i]+sum[i]*sx*ct->s[i]); \
}while(0)

#define BYTE(x,w,b,s,y,n,r,fn) do { \
    int8_t __attribute__((aligned(16))) inq[n]; \
    int32_t sum[r]; \
    float sx=quant8(x,n,inq); \
    fn(inq,ct->w,sum,r); \
    _Pragma("GCC unroll 8") \
    for(int i=0;i<r;i++) y[i]=fmaxf(0.f,b[i]+sum[i]*sx*ct->s[i]); \
}while(0)
