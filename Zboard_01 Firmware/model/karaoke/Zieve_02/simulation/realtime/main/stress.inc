#include "zvec.h"
#include <stdatomic.h>
#define EXT (MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)
#define INTMEM (MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)
#define DMA (MALLOC_CAP_DMA|MALLOC_CAP_INTERNAL)
static int32_t mic[N*2];
static _Atomic unsigned busy,periods;
static volatile uint32_t *packets;
static void snapshot(const char *stage){
    printf("ZMEM phase=%s external=%u internal=%u dma=%u largest_int=%u largest_ext=%u low_int=%u low_ext=%u\n",stage,
        (unsigned)heap_caps_get_free_size(EXT),(unsigned)heap_caps_get_free_size(INTMEM),
        (unsigned)heap_caps_get_free_size(DMA),(unsigned)heap_caps_get_largest_free_block(INTMEM),
        (unsigned)heap_caps_get_largest_free_block(EXT),(unsigned)heap_caps_get_minimum_free_size(INTMEM),
        (unsigned)heap_caps_get_minimum_free_size(EXT));
}
static void *reserve(size_t n,unsigned caps){
    void *p=heap_caps_aligned_alloc(64,n,caps);
    if(!p){snapshot("failed");abort();}
    memset(p,0,n);
    return p;
}
static void reserve_system(void){
    // Keep every reservation live. These are allowances, not protocol measurements.
    reserve(8*N*4+8*N*8+2048,DMA); // 8 TX, 8 RX and descriptors
    reserve(32*1024+1,EXT);          // A2DP stream buffer
    for(int k=0;k<12;k++)reserve(8192,INTMEM); // Classic/controller 80 KiB, BLE 16
    for(int k=0;k<8;k++)reserve(8192,INTMEM);  // Wi-Fi (limited active buffers)
    for(int k=0;k<4;k++)reserve(8192,INTMEM);  // service stacks and OTA
    packets=reserve(1024*1024,EXT); // shared packet/audio staging
    reserve(1024*1024,EXT); // future network backlog
    reserve(1024*1024,EXT); // OTA, app and transient storage
    reserve(512*1024,EXT);  // optional audio queue
    snapshot("reserved");
}
static void radio(void *arg){
    TickType_t next=xTaskGetTickCount();
    unsigned cursor=0;
    for(;;){
        int64_t t=esp_timer_get_time();
        // 16 KiB read + 16 KiB write / 10 ms across a rolling PSRAM window.
        for(int i=0;i<4096;i++,cursor++){
            unsigned j=cursor&262143;
            packets[j]=packets[j]+cursor+1;
        }
        while(esp_timer_get_time()-t<7500){
            asm volatile(".rept 128\n addi zero,zero,0\n .endr":::"memory");
        }
        atomic_fetch_add(&busy,(unsigned)(esp_timer_get_time()-t));
        atomic_fetch_add(&periods,1);
        xTaskDelayUntil(&next,pdMS_TO_TICKS(10));
    }
}
static void verify(void){
    static int8_t __attribute__((aligned(16))) x[768], w[4*768];
    static int16_t __attribute__((aligned(16))) a[96], b[4*96];
    int32_t r[4];
    unsigned rng=2345;
    for(int i=0;i<4*768;i++){
        rng=rng*1664525+1013904223;
        if(i<768)x[i]=rng>>16;
        w[i]=rng>>24;
        if(i<96)a[i]=4095-i;
        if(i<384)b[i]=(i%7)?4095:-4095;
    }
    int sizes[]={16,32,64,96,128,144,192,320,768};
    for(int i=0;i<9;i++){
        int n=sizes[i];
        rows8(x,w,r,4,n);
        for(int j=0;j<4;j++){
            int ref=0;for(int k=0;k<n;k++)ref+=x[k]*w[j*n+k];
            if(ref!=r[j])abort();
        }
    }
#define CHECK16(n,fn) do {fn(a,b,r,4);for(int j=0;j<4;j++){ \
    int ref=0;for(int k=0;k<n;k++)ref+=a[k]*b[j*n+k];if(ref!=r[j])abort();}}while(0)
    CHECK16(16,z_dot16_32);CHECK16(32,z_dot16_64);CHECK16(64,z_dot16_128);CHECK16(96,z_dot16_192);
    // The treble convolution uses 48 of the 96 elements in each row.
    for(int shift=0;shift<=48;shift+=48){
        z_dot16_96(a,b+shift,r,4);
        for(int j=0;j<4;j++){
            int ref=0;for(int k=0;k<48;k++)ref+=a[k]*b[96*j+shift+k];
            if(ref!=r[j])abort();
        }
    }
    puts("ZCHECK kernels=14 rows=60");
}
