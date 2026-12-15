#include "buttons.h"
#include "dsp.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static buttons_t buttons;
static uint32_t now = UINT32_MAX-100;
static action_t sample(bool plus, bool minus, int ms)
{
    action_t result = NONE;
    for (int i=0; i<ms; i++,now++) {
        action_t a = buttons_sample(&buttons,now,plus,minus);
        if (a != NONE) {
            assert(result == NONE); // no repeated events during a hold
            result = a;
        }
    }
    return result;
}

static void gestures(void)
{
    assert(sample(1,0,10) == NONE);
    assert(sample(0,0,400) == NONE);
    assert(sample(1,0,80) == NONE);
    assert(sample(0,0,300) == NONE);
    assert(sample(0,0,100) == LOUDER);
    assert(sample(1,0,60) == NONE);
    assert(sample(0,0,120) == NONE);
    assert(sample(1,0,90) == NONE);
    assert(sample(0,0,600) == TOGGLE);
    assert(sample(1,0,5000) == POWER);
    assert(sample(0,0,600) == NONE);
    assert(sample(0,1,80) == NONE);
    assert(sample(0,0,70) == QUIETER);
    assert(sample(0,1,1700) == INPUT);
    assert(sample(0,0,70) == NONE);
    assert(sample(1,1,5000) == ARM_UPDATE);
    assert(sample(0,1,200) == NONE);
    assert(sample(0,0,600) == NONE);
    assert(sample(1,1,500) == NONE);
    assert(sample(0,0,600) == NONE);
}

static void audio(void)
{
    static dsp_t d;
    mix_t mix = {.rate=48000,.active=true};
    int16_t x[] = {32000,-32000,16000,16000};
    dsp_setup(&d,&mix);
    dsp_process(&d,x,NULL,2);
    assert(x[0]==32000 && x[1]==-32000 && x[2]==16000 && x[3]==16000);
    mix.stem = BACKING;
    dsp_setup(&d,&mix);
    dsp_process(&d,x,NULL,2);
    assert(!x[0] && !x[1]);
    mix.mic = 70;
    dsp_update(&d,&mix);
    assert(d.separator.pos==2);
    int32_t input[]={655360000,655360000};
    for (int i=0;i<2048;i++) {
        x[0]=x[1]=0;
        dsp_process(&d,x,input,1);
    }
    assert(x[0]>9990 && x[1]==x[0]);
    assert(mic_pga(0)==0 && mic_pga(70)==0 && mic_pga(100)==60);
    mix.stem = ORIGINAL;
    mix.line = true;
    dsp_setup(&d,&mix);
    x[0]=x[1]=0;
    dsp_process(&d,x,input,1);
    assert(!x[0] && !x[1]);
    mix.line=false;
    mix.mic=0;
    mix.mono = true;
    x[0] = 32000;
    x[1] = -16000;
    dsp_setup(&d,&mix);
    dsp_process(&d,x,NULL,1);
    assert(x[0]==8000 && x[1]==8000);
    mix.eq[2] = 6;
    mix.correction.n = 8;
    for (int i=0; i<8; i++) mix.correction.peak[i] = (peak_t){80+i*120,1,-3};
    dsp_setup(&d,&mix);
    assert(d.count==9);
    mix.measure = 2;
    dsp_setup(&d,&mix);
    assert(d.count==8);
    mix.correction.n = 0;
    mix.measure = 1;
    dsp_setup(&d,&mix);
    assert(!d.count);
    for (int i=0; i<mix.rate * SWEEP_SECONDS; i++) {
        dsp_process(&d,x,input,1);
        assert(x[0]==x[1] && fabs(x[0])<=8192);
        if (!i) assert(!x[0]);
    }
    assert(fabs(d.delta * mix.rate / 6.2831853 - 20000) < 1);
    dsp_process(&d,x,NULL,1);
    assert(!x[0] && !x[1]);
}

int main(void)
{
    gestures();
    audio();
    puts("Gesture and DSP checks passed");
}
