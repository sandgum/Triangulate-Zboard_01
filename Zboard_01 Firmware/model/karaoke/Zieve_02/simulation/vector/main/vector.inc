#include "esp_heap_caps.h"
#include "offsets.h"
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
extern const uint8_t zbin[] asm("_binary_w8v_bin_start");
extern const uint8_t zend[] asm("_binary_w8v_bin_end");
static uint8_t *packed_model;

// Keep enough guard bits for the full signed sum in XACC.L even on correlated inputs.
_Static_assert(96*4095*4095 < INT32_MAX,"centre accumulator range");
typedef struct {
    int16_t __attribute__((aligned(16))) m0[96*64],m1[64*96],m2[32*64],m3[16*32],r0[16*32],r1[8*16];
    float s0[96],s1[64],s2[32],s3[16],t0[16],t1[8];
} centre_t;
static centre_t *ct;
static inline float quant16(const float *x,int n,int16_t *out){
    float top=1e-12f;
    for(int j=0;j<n;j++) top=fmaxf(top,fabsf(x[j]));
    float inv=4095.f/top;
    for(int j=0;j<n;j++){
        int a;
        float v=x[j]*inv;
        asm("fcvt.w.s %0,%1,rne":"=r"(a):"f"(v));
        out[j]=a;
    }
    return top*(1.f/4095.f);
}
// Single caller before starting the render task. No allocations in the sample loop.
bool zieve_prepare(void){
    if(packed_model)return true;
    if((uintptr_t)zend-(uintptr_t)zbin!=QUANTIZED_SIZE)return false;
    uint8_t *m=heap_caps_aligned_alloc(64,QUANTIZED_SIZE,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    if(!m)return false;
    memcpy(m,zbin,QUANTIZED_SIZE);
    if(memcmp(m,zbin,QUANTIZED_SIZE)){heap_caps_free(m);return false;}
    ct=heap_caps_aligned_alloc(64,sizeof(*ct),MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    if(!ct){heap_caps_free(m);return false;}
#define PACK(w,d,s,n,r) for(int i=0;i<r;i++)ct->s[i]=quant16(w+i*n,n,ct->d+i*n)
    PACK(w0,m0,s0,64,96);
    PACK(w1,m1,s1,96,64);
    PACK(w2,m2,s2,64,32);
    PACK(w3,m3,s3,32,16);
    PACK(refine_w0,r0,t0,32,16);
    PACK(refine_w1,r1,t1,16,8);
#undef PACK
    packed_model=m;
    return true;
}
#define DENSE(x,w,b,s,y,n,r,fn) do { \
    int16_t __attribute__((aligned(16))) inq[n]; \
    int32_t sum[r]; \
    float sx=quant16(x,n,inq); \
    fn(inq,ct->w,sum,r); \
    for(int i=0;i<r;i++) y[i]=fmaxf(0.f,b[i]+sum[i]*sx*ct->s[i]); \
}while(0)
