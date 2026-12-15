// Standalone ESP-IDF test of the vector separator with optional system pressure.
#include "dsp.h"
#include "esp_psram.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdio.h>
#include <string.h>
#include <inttypes.h>
#include <math.h>
enum { HOPS=192, N=128 };
typedef struct {int16_t in[2], ref[2];} sample_t;
extern const sample_t samples[] asm("_binary_music_bin_start");
static int16_t pcm[HOP][2];
static inline uint32_t cyc(void) {
    uint32_t a; asm volatile("csrr %0, mcycle":"=r"(a)::"memory"); return a;
}
static inline uint32_t ins(void) {
    uint32_t a; asm volatile("csrr %0, minstret":"=r"(a)::"memory"); return a;
}
#include "stress.inc"
static void run(void *arg){
    dsp_t *d=heap_caps_aligned_alloc(64,sizeof *d,MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    printf("ZCONFIG core=%u psram=%u state=%u dsp=%u delay=%u\n",(unsigned)xPortGetCoreID(),
        (unsigned)esp_psram_get_size(),(unsigned)sizeof(separator_t),(unsigned)sizeof *d,(unsigned)MUSIC_DELAY);
    assert(d);
    snapshot("running");
    for(int f=0;f<N*2;f++)mic[f]=(f%64-32)*65536*16;
    uint32_t a=cyc(),i=ins();
    asm volatile(".rept 4096\n addi zero,zero,0\n .endr":::"memory");
    uint32_t j=ins(),b=cyc();
    printf("ZCAL nops=4096 cycles=%"PRIu32" instructions=%"PRIu32"\n",b-a,j-i);
    for(int loaded=0;loaded<2;loaded++){
    printf("ZPASS loaded=%d\n",loaded);
    if(loaded){
        reserve_system();
        BaseType_t ok=xTaskCreatePinnedToCore(radio,"load",4096,NULL,5,NULL,0);
        assert(ok==pdPASS);
        snapshot("pressure");
    }
    int64_t wall=esp_timer_get_time();
    unsigned before=atomic_load(&busy);
    for(int test=0;test<2;test++){
        int rate=test?44100:48000;
        const sample_t *base=samples+test*HOPS*HOP;
        for(int k=-1;k<HOPS;k++){
            if(k<1){
                mix_t mix={.rate=rate,.active=true,.stem=k<0?ORIGINAL:BACKING};
                if(loaded){
                int eq[]={1,-2,3,-2,1};
                memcpy(mix.eq,eq,sizeof(eq));
                mix.mic=65;mix.correction.n=8;mix.correction.pre=-3;
                for(int j=0;j<8;j++)mix.correction.peak[j]=(peak_t){65<<j,1.1f,j%2?2:-2};
                }
                dsp_setup(d,&mix);
                if(d->count!=(loaded?13:0))abort();
            }
            const sample_t *in=base+(k<0?0:k*HOP);
            for(int f=0;f<HOP;f++)memcpy(pcm[f],in[f].in,4);
            uint32_t endblock=0;
            int64_t start=esp_timer_get_time();
            a=cyc();i=ins();
            for(int f=0;f<HOP;f+=N){
                if(f==HOP-N)endblock=cyc();
                dsp_process(d,pcm[f],loaded?mic:NULL,N);
            }
            j=ins();b=cyc();
            int us=(int)(esp_timer_get_time()-start);
            double err=0,ref=0,energy=0;
            for(int f=0;f<HOP;f++)for(int c=0;c<2;c++){
                double y=pcm[f][c],x=k<0?in[f].in[c]:k*HOP+f<MUSIC_DELAY?0:base[k*HOP+f-MUSIC_DELAY].ref[c];
                err+=(x-y)*(x-y);ref+=x*x;energy+=y*y;
            }
            printf("ZHOP rate=%d hop=%d cycles=%"PRIu32" instructions=%"PRIu32" last128=%"PRIu32" us=%d err=%.4f expected=%.4f rms=%.4f stack=%u\n",
                rate,k,b-a,j-i,b-endblock,us,sqrt(err/(2*HOP)),sqrt(ref/(2*HOP)),sqrt(energy/(2*HOP)),(unsigned)uxTaskGetStackHighWaterMark(NULL));
            extern unsigned zcenter,zwide,zhigh;
            if(k>=0)printf("ZCOST rate=%d hop=%d center=%u wide=%u highs=%u\n",rate,k,zcenter,zwide,zhigh);
            vTaskDelay(1);
        }
    }
    printf("ZLOAD elapsed_us=%u busy_us=%u periods=%u\n",(unsigned)(esp_timer_get_time()-wall),atomic_load(&busy)-before,atomic_load(&periods));
    }
    snapshot("done");
    puts("ZBENCH_DONE");
    vTaskDelete(NULL);
}
void app_main(void){
    puts("ZBENCH_BEGIN");
    static int8_t __attribute__((aligned(16))) a[32], b[32];
    int expect=0;
    for(int i=0;i<32;i++){a[i]=i-16;b[i]=5-i;expect+=a[i]*b[i];}
    int8_t *x=a,*y=b;
    int res;
    asm volatile("esp.zero.xacc\n esp.vld.128.ip q0,%1,16\n esp.vld.128.ip q1,%2,16\n"
                 "esp.vmulas.s8.xacc.ld.ip q2,%1,16,q0,q1\n esp.vld.128.ip q3,%2,16\n"
                 "esp.vmulas.s8.xacc q2,q3\n esp.movx.r.xacc.l %0\n"
                 :"=r"(res),"+&r"(x),"+&r"(y)::"memory");
    printf("ZISA expect=%d result=%d\n",expect,res);
    assert(res==expect);
    verify();
    snapshot("start");
    bool prepared=zieve_prepare();
    assert(prepared);
    snapshot("weights");
    BaseType_t ok=xTaskCreatePinnedToCore(run,"render",8192,NULL,8,NULL,1);
    assert(ok==pdPASS);
}
