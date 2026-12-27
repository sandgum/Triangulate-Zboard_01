#include "blend.h"
#include "buttons.h"
#include "chime.h"
#include "limit.h"
#include "drivers.h"
#include "dsp.h"
#include "gate.h"
#include "lights.h"
#include "usb_level.h"
#include "version.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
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
    mix.input = LINE;
    dsp_setup(&d,&mix);
    x[0]=x[1]=0;
    dsp_process(&d,x,input,1);
    assert(!x[0] && !x[1]);
    mix.input=USB;
    mix.mic=70;
    dsp_setup(&d,&mix);
    for (int i=0;i<2048;i++) { x[0]=x[1]=0; dsp_process(&d,x,input,1); }
    assert(x[0]>9990 && x[1]==x[0]); // the mic also mixes with USB
    mix.input=BLUETOOTH;
    mix.mic=0;
    mix.output = MONO;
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

// The level of a tone after everything, in dB, on one speaker or both added together.
static float tone(dsp_t *d, float hz, int speaker)
{
    double sum = 0;
    for (int i=0; i<9600; i++) {
        int16_t x[2];
        x[0] = x[1] = (int16_t)lroundf(12000*sinf(6.2831853f*hz*i/d->mix.rate));
        dsp_process(d,x,NULL,1);
        dsp_output(d,x,1);
        float y = speaker < 0 ? (float)x[0]+x[1] : x[speaker];
        if (i >= 4800) sum += y*y;
    }
    return 10*log10(sum/4800/(12000.*12000/2)+1e-9);
}

static void crossover(void)
{
    static dsp_t d;
    enum { WOOFER, TWEETER, BOTH = -1 };
    for (int rate=44100; rate<=48000; rate+=3900) for (int hz=CROSSOVER_MIN; hz<=CROSSOVER_MAX; hz*=2) {
        mix_t mix = {.rate=rate,.active=true,.output=TWO_WAY,.crossover=hz};
        dsp_setup(&d,&mix);
        assert(fabsf(tone(&d,hz,WOOFER)+6) < .3f && fabsf(tone(&d,hz,TWEETER)+6) < .3f);
        assert(tone(&d,hz/2.f,TWEETER) < -23 && tone(&d,hz/4.f,TWEETER) < -47);
        assert(fabsf(tone(&d,hz/8.f,WOOFER)) < .1f && tone(&d,60,TWEETER) < -70);
        for (float f=hz/4.f; f<17000; f*=1.5f) assert(fabsf(tone(&d,f,BOTH)) < .3f); // flat together
    }
    mix_t mix = {.rate=48000,.active=true,.output=TWO_WAY,.crossover=0}; // a missing setting is safe
    dsp_setup(&d,&mix);
    assert(tone(&d,CROSSOVER_MIN/4.f,TWEETER) < -47);

    // Half a second of the measurement sweep's bass: the tweeter must not get it.
    mix.crossover = 3000;
    mix.measure = 1;
    dsp_setup(&d,&mix);
    for (int i=0; i<24000; i++) {
        int16_t x[2] = {0};
        dsp_process(&d,x,NULL,1);
        dsp_output(&d,x,1);
        assert(abs(x[1]) <= (i < 600 ? 12 : 3)); // the fade in ends with a corner, a faint tick
    }

    // Nor may it get a thump when the mode or the frequency changes while music plays.
    mix.measure = 0;
    int peak = 0;
    for (int i=0; i<48000; i++) {
        int16_t x[2];
        x[0] = x[1] = (int16_t)lroundf(16000*sinf(6.2831853f*80*i/48000));
        if (i % 480 == 0) {
            mix.crossover = 3000 + i/480*50;
            if (!i) dsp_setup(&d,&mix); else dsp_update(&d,&mix);
        }
        dsp_process(&d,x,NULL,1);
        dsp_output(&d,x,1);
        if (i > 400 && abs(x[1]) > peak) peak = abs(x[1]); // the tone itself starts with a tick
    }
    assert(peak <= 3);

    // Stereo leaves the sound alone. Plain mono plays on the one speaker that was chosen.
    for (int s=0; s<3; s++) {
        mix.output = s < 2 ? MONO : STEREO;
        mix.speaker = s;
        dsp_setup(&d,&mix);
        int16_t x[] = {1234,-4321};
        dsp_output(&d,x,1);
        assert(x[0]==(s == 1 ? 0 : 1234) && x[1]==(s == 0 ? 0 : -4321));
    }

    // Changing speakers fades both over, without a click. The measurement stays on one too.
    mix.output = MONO;
    mix.speaker = 0;
    dsp_setup(&d,&mix);
    int last[2] = {0}, jump = 0;
    for (int i=0; i<9600; i++) {
        int16_t x[2];
        x[0] = x[1] = (int16_t)lroundf(16000*sinf(6.2831853f*110*i/48000));
        if (i == 5000) {
            mix.speaker = 1;
            dsp_update(&d,&mix);
        }
        dsp_process(&d,x,NULL,1);
        dsp_output(&d,x,1);
        for (int side=0; side<2; side++) {
            if (abs(x[side]-last[side]) > jump) jump = abs(x[side]-last[side]);
            last[side] = x[side];
        }
        if (i < 5000) assert(!x[1]);
        if (i > 5500) assert(!x[0]);
    }
    assert(jump < 300); // the tone alone moves by 230
    mix.measure = 1;
    dsp_setup(&d,&mix);
    for (int i=0; i<4800; i++) {
        int16_t x[2] = {0};
        dsp_process(&d,x,NULL,1);
        dsp_output(&d,x,1);
        assert(!x[0]);
    }
}

// Starting and stopping separation jumps in time, but not in level.
static void switching(void)
{
    static dsp_t d;
    mix_t mix = {.rate=48000,.active=true};
    dsp_setup(&d,&mix);
    int before = 0, worst = 0;
    for (int i=0; i<48000; i++) {
        int16_t x[2];
        x[0] = x[1] = (int16_t)lroundf(16000*sinf(6.2831853f*110*i/48000));
        if (i == 9930 || i == 30310) {
            mix.stem = i < 20000 ? BACKING : ORIGINAL;
            dsp_update(&d,&mix);
        }
        dsp_process(&d,x,NULL,1);
        if (i && abs(x[0]-before) > worst) worst = abs(x[0]-before);
        before = x[0];
    }
    assert(worst < 500); // the tone alone moves by 230
}

static void master_volume(void)
{
    assert(volume_level(0)==0 && volume_level(1)==7 && volume_level(100)==TOP);
    assert(volume_level(50)==TOP-20 && volume_level(25)==TOP-40); // half as loud is 10 dB
    for (int v=1; v<=100; v++) {
        assert(volume_level(v)>=volume_level(v-1));
        assert(abs(volume_percent(volume_level(v))-v)<=2); // half a decibel is 3.5% of it
    }
    assert(volume_percent(0)==0 && volume_percent(TOP)==100);
    assert(even_level(0)==0 && even_level(50)==TOP-50 && even_level(100)==TOP); // the chimes stay as they were
    // A board that restarts for this update comes back as loud as it was.
    for (int old=20; old<=100; old++) assert(abs(volume_level(volume_percent(even_level(old)))-even_level(old))<=2);

    assert(bass_boost(100,100)==0 && bass_boost(10,0)==0);
    assert(fabsf(bass_boost(50,50)-4.8f)<.01f && fabsf(bass_boost(25,50)-9.6f)<.01f);
    for (int strength=0; strength<=100; strength+=10) for (int v=1; v<=100; v++) {
        float up=bass_boost(v,strength), down=(TOP-volume_level(v))*.5f;
        assert(up>=0 && up<=BASS_MOST && up<=down); // never above the bass at full volume
        assert(bass_boost(v-1,strength)>=up); // and never less as it gets quieter
    }
}

static void computer_volume(void)
{
    level_t l = {.db=LEVEL_LEAST};
    assert(level_take(&l)==-1);
    level_report(&l,25);
    assert(level_db(&l)==-20*256 && level_take(&l)==-1);
    for (int v=4; v<=100; v++) { // every board step survives the round trip, but for what rounds
        level_t there={0}, back={0};
        level_report(&there,v);
        level_set(&back,level_db(&there));
        assert(abs(back.value-v)<=2 && back.db==there.db);
    }
    int last=-1;
    for (int db=LEVEL_LEAST; db<=0; db+=128) { // the computer reads back what it set
        level_t there={0};
        level_set(&there,db);
        assert(level_db(&there)==db);
        int v=level_take(&there);
        assert(v>=last && v-last<=4);
        last=v;
    }
    level_set(&l,0);
    assert(level_take(&l)==100 && level_take(&l)==-1);
    level_set(&l,INT16_MIN); // USB's code for silence
    assert(level_take(&l)==0);
    level_set(&l,INT16_MAX);
    assert(level_take(&l)==100);

    level_set(&l,-10*256);
    assert(level_take(&l)==50);
    level_report(&l,50);
    level_mute(&l,true);
    assert(level_take(&l)==0);
    level_report(&l,0); // the board now shows 0
    assert(l.muted && l.value==50);
    level_mute(&l,false);
    assert(level_take(&l)==50);

    level_set(&l,-50*256); // slider at the bottom, not muted
    assert(level_take(&l)==0);
    level_report(&l,0);
    level_set(&l,-20*256);
    assert(level_take(&l)==25);

    level_mute(&l,true);
    level_take(&l);
    level_report(&l,5); // a button on the board unmutes
    assert(!l.muted && l.value==5);
    level_set(&l,-10*256);
    level_report(&l,5); // too late, the computer has asked again
    assert(level_take(&l)==50);
}

// How loud a tone comes out of the EQ and the bass, in dB, played `down` dB under full scale.
static float lift(const mix_t *mix, float hz, float down, float fade, int *worst)
{
    static dsp_t d;
    dsp_setup(&d,mix);
    d.fade[0] = d.fade[1] = fade;
    double sum = 0;
    float peak = 32767*powf(10,-down/20);
    for (int i=0; i<96000; i++) {
        int16_t x[2];
        x[0] = x[1] = (int16_t)lroundf(peak*sinf(6.2831853f*fmodf(hz*i/mix->rate,1)));
        dsp_process(&d,x,NULL,1);
        if (i < 48000) continue;
        sum += (double)x[0]*x[0];
        if (worst && abs(x[0]) > *worst) *worst = abs(x[0]);
    }
    return 10*log10(sum/48000/(peak*peak/2)+1e-12);
}

static void deep_bass(void)
{
    // What ISO 226 has the ear lose as an 85 dB sound gets 20 and 33 dB quieter.
    static const float ear[][3] = {{31.5f,9.5f,15.5f},{63,7.6f,12.4f},{100,6.2f,10.1f},{200,4,6.5f},{400,1.8f,2.9f},{1000,0,0}};
    mix_t mix = {.rate=48000,.active=true};
    for (int i=0; i<6; i++) for (int k=0; k<2; k++) {
        mix.bass = bass_boost(k ? 10 : 25,50);
        assert(fabsf(lift(&mix,ear[i][0],30,1,NULL)-ear[i][k+1]) < 1.1f);
    }
    // The room it asks for is enough: nothing clips however far the bands are up.
    unsigned seed = 7;
    for (int n=0; n<60; n++) {
        for (int b=0; b<5; b++) {
            seed = seed*1664525u+1013904223u;
            mix.eq[b] = (int)((seed>>8)%25)*2-24;
        }
        mix.bass = n%3*12;
        mix.rate = n%2 ? 44100 : 48000;
        mix.correction = (correction_t){.n=2,.pre=n%4,.peak={{150,4,6},{3000,2,-5}}};
        float most = dsp_boost(&mix), hz = 25*powf(700,n/59.f);
        assert(most >= 0 && most < 24*2+24+12);
        float up = lift(&mix,hz,most+3,1,NULL); // through every filter, as it would be with room
        assert(up <= most+.3f);
    }
    mix = (mix_t){.rate=48000,.active=true,.eq={24,24,24,24,24}};
    assert(dsp_boost(&mix) > 24);
    mix = (mix_t){.rate=48000,.active=true,.eq={-24,-24,-24,-24,-24}};
    assert(dsp_boost(&mix) == 0);

    // Without room, the limiter turns a tone down instead of clipping it.
    mix = (mix_t){.rate=48000,.active=true,.eq={24}};
    int worst = 0;
    float up = lift(&mix,60,6,1,&worst);
    assert(worst <= 32768 && fabsf(up-6) < .15f);
    // The volume that makes the room comes before the limiter, so with it nothing is lost.
    worst = 0;
    up = lift(&mix,60,6,powf(10,-dsp_boost(&mix)/20),&worst);
    assert(worst < 17000 && fabsf(up) < .5f);

    // Turning the volume moves the bass without a click.
    static dsp_t d;
    mix = (mix_t){.rate=48000,.active=true};
    dsp_setup(&d,&mix);
    int before = 0, most = 0;
    for (int i=0; i<96000; i++) {
        if (i%2880 == 0 && i) { // as often as the app sends it
            mix.bass = bass_boost(100-i/2880*3,100);
            dsp_update(&d,&mix);
        }
        static int16_t x[256];
        int at = i%128;
        if (!at) {
            for (int k=0; k<128; k++) x[2*k] = x[2*k+1] = (int16_t)lroundf(1500*sinf(6.2831853f*50*fmodf((i+k)/48000.f,1)));
            dsp_process(&d,x,NULL,128);
        }
        if (i && abs(x[2*at]-before) > most) most = abs(x[2*at]-before);
        before = x[2*at];
    }
    assert(most < 1500*powf(10,BASS_MOST/20)*6.2831853f*50/48000*1.2f);
}

static lights_t lights;
static scene_t scene;
static uint32_t clock_ms = UINT32_MAX-2000; // the clock wraps during the test
static int brightest[LEDS], dimmest[LEDS], peak_at[LEDS], jump;

// Run the lights and note each LED's brightest and dimmest blue, averaged over
// the four frames that share out a quarter step.
static void shine(int ms)
{
    static int recent[LEDS][3][4], average[LEDS][3];
    for (int i=0; i<LEDS; i++) { brightest[i]=-1; dimmest[i]=9999; }
    jump = 0;
    for (int t=0; t<ms; t+=4, clock_ms+=4) {
        uint8_t rgb[LEDS][3];
        lights_frame(&lights,&scene,clock_ms,rgb);
        for (int i=0; i<LEDS; i++) for (int c=0; c<3; c++) {
            int sum = 0;
            recent[i][c][t/4%4] = rgb[i][c];
            for (int k=0; k<4; k++) sum += recent[i][c][k];
            if (t >= 16 && abs(sum-average[i][c]) > jump) jump = abs(sum-average[i][c]);
            average[i][c] = sum;
            if (c != 2 || t < 16) continue;
            if (sum > brightest[i]) { brightest[i] = sum; peak_at[i] = t; }
            if (sum < dimmest[i]) dimmest[i] = sum;
        }
    }
}

static void steady(int red, int green, int blue)
{
    for (int f=0; f<8; f++, clock_ms+=4) {
        uint8_t rgb[LEDS][3];
        lights_frame(&lights,&scene,clock_ms,rgb);
        for (int i=0; i<LEDS; i++) assert(rgb[i][0]==red && rgb[i][1]==green && rgb[i][2]==blue);
    }
}

static void animations(void)
{
    scene = (scene_t){.level=30,.volume=25};
    shine(1000);
    steady(0,0,0);

    scene.on = true; // on opens from the middle, then waits for a phone
    shine(1500);
    assert(peak_at[1] < peak_at[0] && peak_at[2] < peak_at[3] && jump < 8);
    shine(6000);
    for (int i=0; i<LEDS; i++) // a soft pulse, never dark and never full
        assert(dimmest[i] > 4*30*.1f && brightest[i] < 4*30*.7f && brightest[i] > 2*dimmest[i]);
    assert(jump <= 2);

    scene.linked = true; // brightens past its resting level, then holds still
    shine(1500);
    assert(brightest[0] > 4*30*1.3f && jump < 8);
    shine(1500);
    steady(0,0,30);

    scene.volume = 30; // louder runs to the right, quieter to the left
    shine(60);
    assert(brightest[0] < 4*30*1.1f && dimmest[3] > 4*30*.9f); // and starts softly
    shine(1500);
    for (int i=1; i<LEDS; i++) assert(peak_at[i] > peak_at[i-1]);
    assert(brightest[0] > 4*30*1.5f && dimmest[0] < 4*30*.8f);
    steady(0,0,30);
    assert(jump < 8);
    scene.volume = 25;
    shine(1500);
    for (int i=1; i<LEDS; i++) assert(peak_at[i] < peak_at[i-1]);
    for (int i=0; i<40; i++) { scene.volume++; shine(60); } // a turning wheel
    assert(lights.way == 1);
    shine(2400);
    steady(0,0,30);

    scene.playing = true; // light spreads out, shade draws in
    shine(1200);
    assert(brightest[1] > 4*30*1.7f && peak_at[1] < peak_at[0]);
    steady(0,0,30);
    scene.playing = false;
    shine(100);
    scene.playing = true; // a gap between tracks
    shine(1200);
    for (int i=0; i<LEDS; i++) assert(dimmest[i]==4*30);
    scene.playing = false;
    shine(1200);
    assert(dimmest[1] < 4*30*.4f && brightest[1]==4*30);

    scene.input = USB; // colours melt into each other
    shine(2000);
    assert(jump < 8);
    steady(15,0,30);
    scene.input = LINE;
    shine(2000);
    steady(0,30,30);
    scene.armed = true;
    shine(2000);
    steady(30,12,0);
    scene.armed = false;
    shine(2000);
    steady(0,30,30);

    scene.on = false; // the ends go out first and the middle glows once more
    shine(300);
    assert(dimmest[0] < 4*30*.6f && brightest[1] > 4*30*1.5f);
    shine(700);
    steady(0,0,0);
    scene.level = 100; // the brightest setting stays in range
    scene.on = true;
    shine(3000);
    steady(0,100,100);
}

static int16_t *drawn[CHIMES];
static const float full[2] = {1,1};

static void sounds(void)
{
    for (int chime=0; chime<CHIMES; chime++) {
        drawn[chime] = malloc(chime_frames(chime)*sizeof **drawn);
        chime_draw(chime,drawn[chime]);
        assert(chime_frames(chime) < CHIME_RATE*2);
        assert(!drawn[chime][chime_frames(chime)-1]);
    }
    for (int chime=0; chime<CHIMES; chime++) for (int r=0; r<2; r++) {
        static chimes_t c;
        int rate = r ? 44100 : 48000, peak = 0, step = 0, last = 0, end = 0;
        double sum = 0;
        chime_start(&c,chime,drawn[chime]);
        for (int i=0; i<rate*3; i+=128) {
            int16_t x[256] = {0};
            chime_mix(&c,x,128,rate,full);
            for (int k=0; k<128; k++) {
                assert(x[2*k]==x[2*k+1]);
                if (abs(x[2*k]) > peak) peak = abs(x[2*k]);
                if (abs(x[2*k]-last) > step) step = abs(x[2*k]-last);
                last = x[2*k];
                sum += last;
                if (last) end = i+k;
            }
            // The amplifier is still starting, except for the power-off sound.
            if (i+128 < rate*.14f && chime != CHIME_OFF) assert(!peak);
        }
        assert(peak > 3000 && peak < 10400);    // subtle, -10 dBFS at the most
        assert(step < 800);                     // and free of clicks
        assert(fabs(sum/(rate*3)) < 1);         // and of thumps
        assert(end < rate*2.2f);
        assert(!c.now.samples && !c.before.samples);
    }
    static chimes_t none; // asked for before it is drawn
    chime_start(&none,CHIME_POWER,NULL);
    assert(!none.now.samples);
    static chimes_t both; // the next one starts as this one makes way, without a click
    int last = 0;
    chime_start(&both,CHIME_POWER,drawn[CHIME_POWER]);
    for (int i=0; i<48000*3; i+=128) {
        int16_t x[256] = {0};
        if (i == 128*300) chime_start(&both,USB,drawn[USB]);
        chime_mix(&both,x,128,48000,full);
        for (int k=0; k<128; k++) {
            assert(abs(x[2*k]-last) < 800);
            last = x[2*k];
        }
    }
    static chimes_t busy; // full-scale music and an impatient finger
    for (int i=0; i<200; i++) {
        int16_t x[256];
        for (int k=0; k<256; k++) x[k] = k & 2 ? 32767 : -32768;
        if (i%9==0) chime_start(&busy,i%CHIMES,drawn[i%CHIMES]);
        chime_mix(&busy,x,128,48000,full);
        for (int k=0; k<256; k++) assert(k & 2 ? x[k] > 20000 : x[k] < -20000);
    }
}

// Plays blocks through a queue as the amplifier does, and checks what comes out of it.
typedef struct { int volume, chime; float music, bell; } queued_t;
static queued_t queue[PAST];
static blend_t blend;
static int depth, quietest; // blocks in the queue, and the deepest dip in the music, in half decibels
static unsigned made, played;

static float volts(int volume) { return volume ? powf(10,(volume-TOP)/40.f) : 0; }

static void block(int volume, int room, int chime)
{
    for (; (int)(made-played) >= depth; played++) { // sounds at the volume of this moment
        const float amp = volts(blend.amp), music = amp*queue[played%PAST].music, bell = amp*queue[played%PAST].bell;
        const float right = volts(queue[played%PAST].volume), ring = volts(queue[played%PAST].chime);
        assert(music <= right*1.0001f && bell <= ring*1.0001f); // never louder than it should be
        if (right) {
            int dip = lroundf(-40*log10f(music/right));
            if (dip > quietest) quietest = dip;
        }
    }
    int amp = blend_amp(&blend,volume,room,chime,made-played+1);
    assert(amp >= 0 && amp <= TOP);
    blend.amp = amp;
    // The oldest one is sounding while the register changes.
    if (made != played) assert(volts(amp)*queue[played%PAST].music <= volts(queue[played%PAST].volume)*1.0001f);
    float music[2], bell[2];
    float last = blend.music;
    blend_block(&blend,volume,room,chime,music,bell);
    assert(music[0] == last && music[1] >= 0 && music[1] <= 1 && bell[1] >= 0 && bell[1] <= 1);
    queue[made++%PAST] = (queued_t){volume,chime,music[1],bell[1]};
}

static void blending(void)
{
    static const int volumes[] = {0,7,30,65,90,120,TOP}, rooms[] = {0,13,60};
    for (int d=1; d<=8; d++) for (int v=0; v<7; v++) for (int c=0; c<7; c++) for (int r=0; r<3; r++) {
        int volume = volumes[v], chime = volumes[c], room = rooms[r];
        int alone = blend_top(volume,room,0), top = blend_top(volume,room,chime);
        assert(alone <= TOP && top >= chime && (!volume ? !alone : alone >= volume));
        depth = d;
        made = played = 0;
        assert(blend_reset(&blend,volume,room) == alone);
        for (int i=0; i<20; i++) block(volume,room,0);
        assert(blend.amp==alone && blend.cut==alone-volume);
        quietest = 0;
        for (int i=0; i<48; i++) block(volume,room,chime); // before the first sound of any chime
        assert(blend.amp==top);
        assert(fabsf(volts(blend.amp)*blend.chime-volts(chime)) < 1e-5f); // exactly its own volume
        assert(!volume || fabsf(volts(blend.amp)*blend.music-volts(volume)) < 1e-5f);
        for (int i=0; i<300; i++) block(volume,room,0);
        assert(blend.amp==alone && blend.cut==alone-volume);
        assert(!volume || fabsf(volts(blend.amp)*blend.music-volts(volume)) < 1e-5f);
        assert(quietest <= 7); // 3.5 dB, for a few blocks
    }
    // Any volume, any chime setting, any boost and any timing, all changing at once.
    unsigned seed = 1;
    int volume = 65, chime = 90, room = 0, sounding = 0;
    made = played = 0;
    blend_reset(&blend,volume,room);
    for (int i=0; i<2000000; i++) {
        seed = seed*1664525u+1013904223u;
        unsigned r = seed>>8;
        if (r%23 == 0) volume = r/23%3 ? r/69%(TOP+1) : 0;
        if (r%31 == 0) chime = r/31%(TOP+1);
        if (r%43 == 0) room = r/43%3 ? r/129%100 : 0;
        if (r%61 == 0) sounding = 60;
        if (r%7 == 0) depth = 1+r/7%8;
        if (sounding) sounding--;
        block(volume,room,sounding ? chime : 0);
    }
}

static void versions(void)
{
    assert(version_newer("0.6.1","0.6.0") && version_newer("0.7.0","0.6.9") && version_newer("1.0.0","0.99.99"));
    assert(version_newer("0.10.0","0.9.0") && version_newer("0.6.1","0.6.0-t3"));
    assert(!version_newer("0.6.0","0.6.0") && !version_newer("0.5.9","0.6.0") && !version_newer("0.6.0","0.6.0-t3"));
    static const char *const bad[] = {"","1","0.7","0.7.","0.7.0-t1","0.7.0 ","v0.7.0","0.7.-1","0.7.0.1",".7.0","9999999.0.0"};
    for (int i=0; i<sizeof bad/sizeof *bad; i++) assert(!version_newer(bad[i],"0.6.0"));
    assert(!version_newer("0.7.0","unknown"));
}

static gate_t gate;
static double gate_phase;
static int heard;

// Plays into line-in and returns the loudest output: a tone at a level in dBFS,
// or, with no frequency, bursts like those of USB traffic in an empty jack.
static int line(double hz, double db, double seconds)
{
    int peak = 0;
    heard = -1; // samples until the first sound
    for (int n=0; n<seconds*48000; n+=128) {
        int32_t in[256];
        int16_t out[256];
        for (int i=0; i<128; i++) {
            double x = hz ? sin(gate_phase) : (n+i)%48 < 7 ? ((n+i)%2 ? -1 : 1) : -.08;
            gate_phase += 6.283185307*hz/48000;
            in[2*i] = in[2*i+1] = 2147483647*pow(10,db/20)*x;
        }
        gate_process(&gate,in,out,128,48000);
        for (int i=0; i<256; i++) if (abs(out[i]) > peak) peak = abs(out[i]);
        if (peak && heard < 0) heard = n;
    }
    return peak;
}

static void line_gate(void)
{
    gate = (gate_t){0};
    assert(!line(1000,-6,.2)); // the converter is still settling
    gate = (gate_t){0};
    assert(!line(50,-88,3) && !line(1000,-90,3)); // an empty jack is pure silence
    assert(!line(0,-48,10) && !line(0,-20,10)); // however loud the bursts get
    assert(line(440,-6,.5) > 16000 && heard < 48000*.015); // music opens it at once
    line(440,-80,20);
    assert(line(440,-80,1)); // a quiet passage keeps it open
    line(1000,-90,1);
    assert(line(1000,-90,.3)); // so does a short gap
    line(0,-48,2);
    assert(!line(0,-48,3)); // unplugged, it falls silent again
    int32_t full[2] = {INT32_MAX,INT32_MIN};
    int16_t out[2];
    gate = (gate_t){.waited=48000,.gain=1,.open=true};
    gate_process(&gate,full,out,1,48000);
    assert(out[0]==32767 && out[1]==-32768);
}

// The board's supply, U5, the capacitors, the amplifier and two speakers, in steps of 10 us.
// Returns how long U5 was over its lowest possible limit at a stretch, in ms. It acts after 5.1.
static int too_loud; // by how much, as the board would take it, in half decibels
static unsigned cuts;
static float overload(int step, float ohm, int volume, float hz, bool square, bool limited, int *ended)
{
    static limit_t l;
    static float queue[50];
    limit_init(&l);
    if (limited) limit_set(&l,fuse_safe(step,fuse_steps[step]));
    float bus = 14.8f, held = volume, target = volume, sum = 0, reading = 0;
    int over = 0, longest = 0, count = 0, due = -1, next = 0;
    bool again = false;
    for (int i=0; i<50; i++) queue[i] = volume;
    for (int k=0; k<800000; k++) {
        if (k%2 == 0) held += fminf(1,fmaxf(-1,target-held)); // half a decibel a sample
        float now = queue[k%50]; // half a millisecond in the amplifier
        queue[k%50] = held;
        float x = k < 10000 ? 0 : sinf(6.2831853f*fmodf(hz*(k-10000)*1e-5f,1));
        if (square) x = x > 0 ? 1 : x < 0 ? -1 : 0;
        float out = fminf(bus,fmaxf(-bus,29.5f*x*(now > 0 ? powf(10,(now-TOP)/40) : 0)));
        float supply = fmaxf(0,(14.9f-bus)/.12f), low = .89f*fuse_steps[step];
        over = supply > low ? over+1 : 0;
        if (over > longest) longest = over;
        if (over > 510) supply = fminf(supply,low);
        bus = fmaxf(0,bus+(supply-.08f-2*out*out/ohm/.9f/fmaxf(1,bus))*1e-5f/700e-6f);
        if (k%28 < 14) sum += supply, count++;
        else if (count) {
            reading = sum/count;
            sum = count = 0;
            if (limited && reading > l.most && due < 0) due = k+15; // the alert pin
        }
        if (k%100 == 0 && due < 0) due = k+15;
        if (due == k) next = limit_sample(&l,k*10u+4290000000u,reading,volume); // the clock wraps
        if (due >= 0 && k == due+12) {
            target = next < volume ? next : volume;
            again = !again && reading > l.most;
            due = again ? k+10 : -1; // an overload is read twice
        }
    }
    *ended = l.ceiling;
    too_loud = limit_over(&l);
    cuts = l.cuts;
    return longest/100.f;
}

static bool same(drivers_t d, int a, int b, int clamped)
{
    return d.db[0] == a && d.db[1] == b && d.clamped == clamped;
}

static void driver_levels(void)
{
    // Each limit that the board can have gets its own set.
    const float limits[] = {fuse_safe(0,0),fuse_safe(1,2.25f),fuse_safe(1,3),fuse_safe(2,3.5f),fuse_safe(3,5)};
    for (int i=0; i<DRIVER_SETS; i++) assert(driver_set(limits[i]) == i);

    drivers_t d = {0};
    assert(driver_top((int8_t[]){-3,-7},STEREO,0) == -3 && driver_top((int8_t[]){-3,-7},TWO_WAY,1) == -3);
    assert(driver_top((int8_t[]){-3,-7},MONO,0) == -3 && driver_top((int8_t[]){-3,-7},MONO,1) == -7);
    assert(driver_level(TOP,-3) == TOP-6 && driver_level(7,-30) == 1 && !driver_level(0,-3));
    assert(!driver_clamp(&d,STEREO,0,100,100) && !driver_clamp(&d,STEREO,0,0,0) && same(d,0,0,0));
    assert(driver_clamp(&d,STEREO,0,100,97) && same(d,-2,-2,1)); // 1.5 dB over
    assert(driver_clamp(&d,TWO_WAY,0,100,98) && same(d,-3,-3,1));
    assert(driver_clamp(&d,MONO,1,100,90) && same(d,-3,-8,1)); // only the one that plays
    assert(driver_clamp(&d,STEREO,0,TOP,0) && same(d,DRIVER_LEAST,DRIVER_LEAST,1));
    assert(!driver_clamp(&d,STEREO,0,TOP,0));

    // A new power supply keeps the balance, and gives back what a weaker one took.
    drivers_t sets[DRIVER_SETS] = {[1]={{0,-4},0,1}};
    driver_move(sets,1,0);
    assert(same(sets[0],0,-4,0));
    assert(driver_clamp(&sets[0],TWO_WAY,0,TOP,TOP-9) && same(sets[0],-5,-9,1));
    driver_move(sets,0,1);
    assert(same(sets[1],0,-4,0)); // its own
    driver_move(sets,0,2);
    assert(same(sets[2],0,-4,0) && !sets[2].used);
    sets[1] = (drivers_t){{-6,-8},0,1}; // quieter by choice
    driver_move(sets,1,2);
    assert(same(sets[2],-6,-8,0));

    // Music that is too much for the supply: once the levels are down, it fits, and they are not
    // down by more than it takes.
    int ended;
    for (int step=0; step<2; step++) for (int ohm=4; ohm<=8; ohm*=2) for (int hz=35; hz<=75; hz+=20)
        for (int square=0; square<2; square++) for (int volume=TOP-12; volume<=TOP; volume+=6) {
            overload(step,ohm,volume,hz,square,true,&ended);
            if (!cuts) { assert(!too_loud); continue; }
            drivers_t own = {0};
            int level = volume, rounds = 0;
            while (cuts) {
                assert(++rounds == 1 && driver_clamp(&own,STEREO,0,level,level-too_loud));
                level = driver_level(volume,driver_top(own.db,STEREO,0));
                overload(step,ohm,level,hz,square,true,&ended);
            }
            overload(step,ohm,level+2,hz,square,true,&ended); // a single decibel more
            assert(cuts);
        }

    // One wild reading turns the sound down for a moment, but it is not remembered.
    limit_t l;
    limit_init(&l);
    limit_set(&l,2);
    for (uint32_t us=0, at=TOP; us<6000000; us+=1000)
        at = limit_sample(&l,us,us == 3000 ? 40 : .1f+1.8f*powf(10,((int)at-TOP)/20.f),TOP);
    assert(l.cuts == 1 && !limit_over(&l));
}

// Two speakers at levels of their own: each comes out as much quieter as it should.
static void driver_balance(void)
{
    static dsp_t d;
    static int16_t sound[2*48000];
    for (int out=STEREO; out<=TWO_WAY; out++) for (int b=-30; b<=0; b+=5) for (int a=-30; a<=0; a+=5) {
        mix_t mix = {.rate=48000,.active=true,.output=out,.crossover=3000,.speaker=1,.driver={a,b}};
        dsp_setup(&d,&mix);
        double sum[2] = {0};
        for (int i=0; i<48000; i++) sound[2*i] = sound[2*i+1] =
            (int16_t)lroundf(9000*(sinf(6.2831853f*200*i/48000)+sinf(6.2831853f*15000*i/48000)));
        dsp_process(&d,sound,NULL,48000);
        dsp_output(&d,sound,48000);
        for (int i=4800; i<48000; i++) for (int side=0; side<2; side++) sum[side] += (double)sound[2*i+side]*sound[2*i+side];
        int top = driver_top(mix.driver,out,1);
        for (int side=0; side<2; side++) {
            if (out == MONO && side == 0) { assert(!sum[0]); continue; }
            double whole = 9000.*9000/2*43200*(out == TWO_WAY ? 1 : 2);
            assert(fabs(10*log10(sum[side]/whole)-(mix.driver[side]-(out == MONO ? mix.driver[side] : top))) < .1);
        }
        // A change of level fades instead of clicking.
        if (out == STEREO && a == 0 && b == 0) {
            mix.driver[1] = -20;
            dsp_update(&d,&mix);
            for (int i=0; i<960; i++) sound[2*i] = sound[2*i+1] = 10000;
            dsp_process(&d,sound,NULL,960);
            dsp_output(&d,sound,960);
            for (int i=1; i<960; i++) assert(sound[2*i] == 10000 && abs(sound[2*i+1]-sound[2*i-1]) < 40);
            assert(abs(sound[2*959+1]-1000) <= 1);
        }
    }
}

static void power(void)
{
    // U5 never gets more than the contract, but 3 A may use the setting that is nominally 3.02.
    assert(fuse_step(0) == 0 && fuse_step(1.5f) == 0 && fuse_step(2.99f) == 1 && fuse_step(3) == 1);
    assert(fuse_step(3.25f) == 1 && fuse_step(4.7f) == 2 && fuse_step(5) == 3 && fuse_step(NAN) == 0);
    for (int i=0; i<FUSE_STEPS; i++) assert(fuse_safe(i,5) < .89f*fuse_steps[i] && fuse_safe(i,1) < 1);

    int ended;
    assert(overload(0,4,TOP,50,false,false,&ended) > 50); // what happened before there was a limit
    for (int step=0; step<FUSE_STEPS; step++) for (int ohm=4; ohm<=8; ohm*=2)
        for (int volume=TOP-30; volume<=TOP; volume+=30) for (int square=0; square<2; square++) {
            float hz = 35+step*15, longest = overload(step,ohm,volume,hz,square,true,&ended);
            assert(longest < 4);
            assert(volume < TOP ? ended == TOP : ended > TOP-50); // quiet music is left alone
        }

    // Once the music is quieter, the volume comes back.
    limit_t l;
    limit_init(&l);
    limit_set(&l,2.5f);
    uint32_t us = 0;
    assert(limit_sample(&l,us,4,TOP) < TOP && limit_sample(&l,us+100,4,TOP) == l.ceiling);
    int low = l.ceiling;
    for (; us<1000000; us+=1000) assert(limit_sample(&l,us,.5f,TOP) == low);
    for (; us<20000000; us+=1000) {
        int before = l.ceiling, ceiling = limit_sample(&l,us,.5f,TOP);
        assert(ceiling == before || ceiling == before+1);
    }
    assert(l.ceiling == TOP);
    limit_sample(&l,us,4,0); // muted, so turning down would do nothing
    assert(l.ceiling == TOP);

    meter_t m = {0};
    for (uint32_t ms=4294960000u, i=0; i<30000; i++, ms++) { // the clock wraps here too
        meter_sample(&m,ms,i == 12000 ? 3 : i < 20000 ? 1 : 0);
        if (i > 12000 && i < 21400) assert(meter_peak(&m) == 3);
        if (i == 19000) assert(fabsf(meter_mean(&m)-1) < .01f);
        if (i > 25100) assert(meter_mean(&m) == 0);
        if (i > 22100 && i < 29000) assert(meter_peak(&m) == 1);
    }
}

int main(void)
{
    gestures();
    master_volume();
    computer_volume();
    audio();
    deep_bass();
    crossover();
    switching();
    animations();
    sounds();
    blending();
    versions();
    line_gate();
    power();
    driver_levels();
    driver_balance();
    puts("Gesture, volume, DSP, bass, light, sound, blend, version, line-in, power and driver checks passed");
}
