// Standalone ESP-IDF timing probe. Uses the firmware's unchanged DSP and separator.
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
enum { HOPS=56, N=128 };
typedef struct {int16_t in[2], ref[2];} sample_t;
extern const sample_t samples[] asm("_binary_music_bin_start");
static int16_t pcm[HOP][2];
static inline uint32_t cyc(void) {
    uint32_t a; asm volatile("csrr %0, mcycle":"=r"(a)::"memory"); return a;
}
static inline uint32_t ins(void) {
    uint32_t a; asm volatile("csrr %0, minstret":"=r"(a)::"memory"); return a;
}
static void run(void *arg){
    dsp_t *d=heap_caps_calloc(1,sizeof *d,MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    printf("ZCONFIG core=%u psram=%u state=%u dsp=%u delay=%u\n",(unsigned)xPortGetCoreID(),
        (unsigned)esp_psram_get_size(),(unsigned)sizeof(separator_t),(unsigned)sizeof *d,(unsigned)MUSIC_DELAY);
    assert(d);
    uint32_t a=cyc(),i=ins();
    asm volatile(".rept 4096\n addi zero,zero,0\n .endr":::"memory");
    uint32_t j=ins(),b=cyc();
    printf("ZCAL nops=4096 cycles=%"PRIu32" instructions=%"PRIu32"\n",b-a,j-i);
    for(int test=0;test<2;test++){
        int rate=test?44100:48000;
        const sample_t *base=samples+test*HOPS*HOP;
        for(int k=-1;k<HOPS;k++){
            if(k<1){
                mix_t mix={.rate=rate,.active=true,.stem=k<0?ORIGINAL:BACKING};
                dsp_setup(d,&mix);
            }
            const sample_t *in=base+(k<0?0:k*HOP);
            for(int f=0;f<HOP;f++)memcpy(pcm[f],in[f].in,4);
            uint32_t endblock=0;
            int64_t start=esp_timer_get_time();
            a=cyc();i=ins();
            for(int f=0;f<HOP;f+=N){
                if(f==HOP-N)endblock=cyc();
                dsp_process(d,pcm[f],NULL,N);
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
            vTaskDelay(1);
        }
    }
    puts("ZBENCH_DONE");
    vTaskDelete(NULL);
}
void app_main(void){
    puts("ZBENCH_BEGIN");
    BaseType_t ok=xTaskCreatePinnedToCore(run,"render",8192,NULL,8,NULL,1);
    assert(ok==pdPASS);
}
