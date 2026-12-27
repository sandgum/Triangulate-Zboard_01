#include "chime.h"
#include <math.h>

#define TAU 6.28318530718f
#define FADE .08f // seconds for a chime to make way for the next one

typedef enum { TRI, SINE, SAW } wave_t;
typedef struct {
    float at, rise, hold, fall;   // seconds
    float from, to, slide;        // the pitch in Hz, and how long it takes to get there
    wave_t wave;
    float spread;                 // how far apart its two oscillators are, in cents
    float dull, bright;           // a low-pass that moves from one to the other
    float level;
    float q, turn;                // the low-pass's ring, and how long it moves (0 = throughout)
    float wobble, depth;          // of the pitch, in Hz and semitones
    float drive;                  // harmonics that let small speakers play a low note
    float pulse;                  // the loudness pulses this often at first, then a third faster
} layer_t;

// "Core Starship". A note slides up into place (down when a phone leaves). Each triangle note
// gets a driven sine for bass and a ringing saw, the "wooo". A ship hums quietly behind it all.
// The amplifier restarts when it is switched on or changes input, and a phone may change the
// sample rate as it connects. Every chime waits for that first.
static const struct {
    float wait, gain, ship;
    layer_t notes[3];
} scores[CHIMES] = {
    [CHIME_POWER] = {.20f,5739,.1692f,{
        {0,    .38f,.325f,.780f, 65.92f,123.5f,.75f, TRI, 9,260,1100,.800f,.wobble=5.5f,.depth=.10f},
        {.05f, .38f,.286f,.806f,131.84f,246.9f,.75f, SINE,9,0,0,     .595f,.wobble=5.5f,.depth=.10f},
        {.243f,.32f,.208f,.858f,197.52f,370.0f,.60f, SINE,7,0,0,     .381f,.wobble=5.5f,.depth=.08f}}},
    [BLUETOOTH] = {.15f,9388,.1064f,{
        {0,.05f,.13f,.286f,131.84f,246.9f,.180f,TRI, 8,500,1300,.80f},
        {0,.05f,.13f,.260f,263.68f,493.9f,.180f,SINE,6,0,0,     .36f}}},
    [LINE] = {.15f,11583,.0861f,{
        {0,.05f,.13f,.286f,131.84f,207.7f,.180f,TRI, 8,500,1300,.80f},
        {0,.05f,.13f,.260f,263.68f,415.3f,.180f,SINE,6,0,0,     .36f}}},
    [USB] = {.15f,7856,.1311f,{
        {0,.05f,.13f,.286f,131.84f,329.6f,.195f,TRI, 8,500,1500,.750f},
        {0,.05f,.13f,.260f,263.68f,659.3f,.195f,SINE,6,0,0,     .336f}}},
    [CHIME_LINKED] = {.35f,6325,.1281f,{
        {0,    .10f,.182f,.338f,131.84f,164.8f,.21f,TRI, 8,300,1200,.696f},
        {.221f,.10f,.208f,.572f,197.52f,246.9f,.21f,TRI, 8,300,1300,.647f},
        {.221f,.12f,.182f,.520f,395.12f,493.9f,.21f,SINE,6,0,0,     .288f}}},
    [CHIME_UNLINKED] = {.20f,6559,.1411f,{
        {0,.07f,.182f,.676f,276.0f,123.5f,.63f,TRI, 8,1200,250,.850f},
        {0,.07f,.156f,.520f,552.2f,246.9f,.63f,SINE,6,0,0,     .336f}}},
    // Power on, backwards: the reactor winds down.
    [CHIME_OFF] = {.10f,5739,.1692f,{
        {0,    .09f,.286f,.900f,123.5f,55.0f, .95f, TRI, 9,1100,220,.800f,.wobble=5.5f,.depth=.10f},
        {0,    .09f,.234f,.820f,246.9f,110.0f,.95f, SINE,9,0,0,     .595f,.wobble=5.5f,.depth=.10f},
        {0,    .09f,.156f,.560f,370.0f,164.8f,.85f, SINE,7,0,0,     .381f,.wobble=5.5f,.depth=.08f}}},
};

enum { LAYERS = 9, STEP = 32 }; // samples between new pitches, levels and filters

static float ends(const layer_t *l) { return l->at + l->rise + l->hold + l->fall; }

// Everything that sounds in a chime. Returns how many layers there are.
static int stack(int chime, layer_t *l)
{
    int n = 0;
    float end = 0;
    for (int i=0; i<3 && scores[chime].notes[i].level; i++) {
        const layer_t note = scores[chime].notes[i];
        if (ends(&note) > end) end = ends(&note);
        l[n++] = note;
        if (note.wave != TRI) continue;
        // Power on and off are written an octave below the others.
        bool power = chime == CHIME_POWER || chime == CHIME_OFF;
        float under = power ? 1 : .5f;
        layer_t bass = note, sing = note;
        bass.wave = SINE;
        bass.from *= under;
        bass.to *= under;
        bass.spread = bass.dull = bass.bright = bass.wobble = 0;
        bass.drive = 2;
        bass.level = .225f;
        l[n++] = bass;
        sing.wave = SAW;
        sing.from *= 4*under;
        sing.to *= 4*under;
        sing.spread = 7;
        sing.dull = 1.25f*sing.from;
        sing.bright = 1.25f*sing.to;
        sing.q = 4.5f;
        sing.turn = sing.slide;
        sing.depth = .14f;
        sing.wobble = power ? 5 : 0;
        sing.level = .09f;
        l[n++] = sing;
    }
    // The ship: a hum, and a turbine two octaves up. Neither pulses slowly enough to flap.
    bool down = chime == CHIME_UNLINKED || chime == CHIME_OFF;
    float length = end+.12f, rise = chime == CHIME_POWER ? .45f : .07f;
    float hold = .35f*length, fall = .65f*length-rise, ship = scores[chime].ship;
    l[n++] = (layer_t){0,rise,hold,fall, down ? 185:123.5f,down ? 123.5f:185,.6f*length,
        SAW,9,down ? 900:480,down ? 480:900,ship,.pulse=36};
    l[n++] = (layer_t){.01f,rise,hold,fall, down ? 740:494,down ? 494:740,.6f*length,
        TRI,12,2200,2200,.3f*ship,.q=.7f,.wobble=38,.depth=.3f};
    return n;
}

int chime_frames(int chime)
{
    layer_t l[LAYERS];
    int n = stack(chime,l);
    return ((int)(ends(&l[n-1])*CHIME_RATE)/STEP + 1)*STEP; // the turbine ends last
}

static float ease(float x)
{
    x = x < 0 ? 0 : x > 1 ? 1 : x;
    return x*x*(3-2*x);
}

static float loudness(const layer_t *l, float t)
{
    float after = t - l->rise - l->hold;
    float level = after > 0 ? 1-ease(after/l->fall) : ease(t/l->rise);
    if (l->pulse) {
        // Its rate climbs evenly from pulse to 4/3 of it, so its phase is a parabola.
        float length = l->rise + l->hold + l->fall;
        level *= 1 - .1f*(1-cosf(TAU*l->pulse*(t + t*t/(6*length))));
    }
    return level*l->level;
}

static float pitch(const layer_t *l, float t)
{
    float hz = l->from*powf(l->to/l->from,ease(t/l->slide));
    return l->wobble ? hz*powf(2,l->depth/12*sinf(TAU*l->wobble*t)) : hz;
}

// Rounds the corner of a saw, which would otherwise alias.
static float corner(float p, float step)
{
    if (p < step) {
        p /= step;
        return p+p - p*p - 1;
    }
    if (p > 1-step) {
        p = (p-1)/step;
        return p*p + p+p + 1;
    }
    return 0;
}

static float wave(wave_t shape, float p, float step)
{
    if (shape == SINE) return sinf(TAU*p);
    if (shape == TRI) return 4*fabsf(p-.5f)-1;
    return 2*p-1-corner(p,step);
}

void chime_draw(int chime, int16_t *samples)
{
    layer_t layers[LAYERS];
    struct { float p1, p2, low, band; } state[LAYERS];
    int count = stack(chime,layers), frames = chime_frames(chime);
    for (int i=0; i<count; i++) state[i].p1 = .13f, state[i].p2 = .57f, state[i].low = state[i].band = 0;
    for (int start=0; start<frames; start+=STEP) {
        float mix[STEP] = {0};
        for (int n=0; n<count; n++) {
            const layer_t *l = &layers[n];
            float t = (float)start/CHIME_RATE - l->at, next = t + (float)STEP/CHIME_RATE;
            if (next <= 0 || t >= l->rise + l->hold + l->fall) continue;
            float level = t > 0 ? loudness(l,t) : 0, up = (loudness(l,next)-level)/STEP;
            float step = pitch(l,t > 0 ? t : 0)/CHIME_RATE, climb = (pitch(l,next)/CHIME_RATE-step)/STEP;
            float apart = powf(2,l->spread/1200), warm = l->drive ? 1/tanhf(l->drive) : 0;
            float a = 0, damp = 1/(l->q ? l->q : .9f), m = 0;
            if (l->dull) {
                float along = ease(t/(l->turn ? l->turn : l->rise + l->hold + l->fall));
                a = tanf(.5f*TAU/CHIME_RATE*l->dull*powf(l->bright/l->dull,along));
                m = 1/(1+a*(a+damp));
            }
            float p1 = state[n].p1, p2 = state[n].p2, low = state[n].low, band = state[n].band;
            for (int i=0; i<STEP; i++) {
                float x = wave(l->wave,p1,step), other = step*apart;
                p1 += step;
                if (p1 >= 1) p1 -= 1;
                if (l->spread) {
                    x = .5f*(x + wave(l->wave,p2,other));
                    p2 += other;
                    if (p2 >= 1) p2 -= 1;
                }
                if (a) {
                    float high = (x-(a+damp)*band-low)*m, b = a*high+band;
                    band = a*high+b;
                    x = a*b+low;
                    low = a*b+x;
                }
                if (warm) x = warm*tanhf(l->drive*x);
                mix[i] += level*x;
                level += up;
                step += climb;
            }
            state[n].p1 = p1;
            state[n].p2 = p2;
            state[n].low = low;
            state[n].band = band;
        }
        for (int i=0; i<STEP; i++) samples[start+i] = (int16_t)lroundf(mix[i]*scores[chime].gain);
    }
}

void chime_start(chimes_t *c, int chime, const int16_t *samples)
{
    if (chime < 0 || chime >= CHIMES || !samples) return;
    // One that is playing makes way. One that has not started yet is simply replaced.
    if (c->now.samples && c->now.at >= 0) {
        c->before = c->now;
        c->before.leaving = true;
    }
    c->now = (voice_t){.samples=samples,.frames=chime_frames(chime),
                       .at=-(int)(scores[chime].wait*CHIME_RATE),.gain=1};
}

static void play(voice_t *v, int16_t *stereo, int frames, int rate, const float gain[2])
{
    float step = (float)CHIME_RATE/rate, fade = v->leaving ? 1/(FADE*rate) : 0;
    for (int i=0; i<frames; i++) {
        if (v->at >= 0) {
            float a = v->samples[v->at], b = v->at+1 < v->frames ? v->samples[v->at+1] : 0;
            float level = gain[0]+(gain[1]-gain[0])*(i+1)/frames;
            float x = level*v->gain*(a+(b-a)*v->between);
            for (int side=0; side<2; side++)
                stereo[2*i+side] = (int16_t)lroundf(fmaxf(-32768,fminf(32767,stereo[2*i+side]+x)));
        }
        v->between += step;
        int whole = (int)v->between;
        v->between -= whole;
        v->at += whole;
        v->gain -= fade;
        if (v->at >= v->frames || v->gain <= 0) {
            *v = (voice_t){0};
            return;
        }
    }
}

void chime_mix(chimes_t *c, int16_t *stereo, int frames, int rate, const float gain[2])
{
    if (c->now.samples) play(&c->now,stereo,frames,rate,gain);
    if (c->before.samples) play(&c->before,stereo,frames,rate,gain);
}
