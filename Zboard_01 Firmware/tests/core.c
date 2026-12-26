#include "blend.h"
#include "buttons.h"
#include "chime.h"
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

    // The other modes leave the sound alone.
    for (int o=STEREO; o<=MONO; o++) {
        mix.output = o;
        dsp_setup(&d,&mix);
        int16_t x[] = {1234,-4321};
        dsp_output(&d,x,1);
        assert(x[0]==1234 && x[1]==-4321);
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

static void computer_volume(void)
{
    level_t l = {.value=25};
    assert(level_take(&l)==-1 && level_db(&l)==-37.5*256);
    for (int v=0; v<=100; v++) { // every board step survives the round trip
        level_t there={.value=v}, back={0};
        level_set(&back,level_db(&there));
        assert(back.value==v);
    }
    level_set(&l,0);
    assert(level_take(&l)==100 && level_take(&l)==-1);
    level_set(&l,INT16_MIN); // USB's code for silence
    assert(level_take(&l)==0);
    level_set(&l,INT16_MAX);
    assert(level_take(&l)==100);

    level_set(&l,-30*256);
    assert(level_take(&l)==40);
    level_report(&l,40);
    level_mute(&l,true);
    assert(level_take(&l)==0);
    level_report(&l,0); // the board now shows 0
    assert(l.muted && l.value==40);
    level_mute(&l,false);
    assert(level_take(&l)==40);

    level_set(&l,-50*256); // slider at the bottom, not muted
    assert(level_take(&l)==0);
    level_report(&l,0);
    level_set(&l,-45*256);
    assert(level_take(&l)==10);

    level_mute(&l,true);
    level_take(&l);
    level_report(&l,5); // a button on the board unmutes
    assert(!l.muted && l.value==5);
    level_set(&l,-20*256);
    level_report(&l,5); // too late, the computer has asked again
    assert(level_take(&l)==60);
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
            if (i+128 < rate*.14f) assert(!peak); // the amplifier is still starting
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

static float volts(int volume) { return volume ? powf(10,(volume-100)/40.f) : 0; }

static void block(int volume, int chime)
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
    int amp = blend_amp(&blend,volume,chime,made-played+1);
    assert(amp >= 0 && amp <= 100);
    blend.amp = amp;
    // The oldest one is sounding while the register changes.
    if (made != played) assert(volts(amp)*queue[played%PAST].music <= volts(queue[played%PAST].volume)*1.0001f);
    float music[2], bell[2];
    float last = blend.music;
    blend_block(&blend,volume,chime,music,bell);
    assert(music[0] == last && music[1] >= 0 && music[1] <= 1 && bell[1] >= 0 && bell[1] <= 1);
    queue[made++%PAST] = (queued_t){volume,chime,music[1],bell[1]};
}

static void blending(void)
{
    static const int volumes[] = {0,1,5,25,50,80,100};
    for (int d=1; d<=8; d++) for (int v=0; v<7; v++) for (int c=0; c<7; c++) {
        int volume = volumes[v], chime = volumes[c], top = volume > chime ? volume : chime;
        depth = d;
        made = played = 0;
        blend_reset(&blend,volume);
        for (int i=0; i<20; i++) block(volume,0);
        assert(blend.amp==volume && !blend.cut && blend.music==1);
        quietest = 0;
        for (int i=0; i<48; i++) block(volume,chime); // before the first sound of any chime
        assert(blend.amp==top);
        assert(fabsf(volts(blend.amp)*blend.chime-volts(chime)) < 1e-5f); // exactly its own volume
        assert(!volume || fabsf(volts(blend.amp)*blend.music-volts(volume)) < 1e-5f);
        for (int i=0; i<300; i++) block(volume,0);
        assert(blend.amp==volume && !blend.cut && blend.music==1);
        assert(quietest <= 9); // 4.5 dB, for a few blocks
    }
    // Any volume, any chime setting and any timing, all changing at once.
    unsigned seed = 1;
    int volume = 25, chime = 50, sounding = 0;
    made = played = 0;
    blend_reset(&blend,volume);
    for (int i=0; i<2000000; i++) {
        seed = seed*1664525u+1013904223u;
        unsigned r = seed>>8;
        if (r%23 == 0) volume = r/23%3 ? r/69%101 : 0;
        if (r%31 == 0) chime = r/31%101;
        if (r%61 == 0) sounding = 60;
        if (r%7 == 0) depth = 1+r/7%8;
        if (sounding) sounding--;
        block(volume,sounding ? chime : 0);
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

int main(void)
{
    gestures();
    computer_volume();
    audio();
    crossover();
    switching();
    animations();
    sounds();
    blending();
    versions();
    line_gate();
    puts("Gesture, volume, DSP, light, sound, blend, version and line-in checks passed");
}
