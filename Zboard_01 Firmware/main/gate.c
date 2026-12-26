#include "gate.h"
#include <math.h>

// J1 cannot tell whether a plug is in it. With an empty jack, U3's inputs float
// and pick up USB traffic from J6: a burst every millisecond, heard as a whine. Its
// level depends on what the computer sends, but each burst only lasts an eighth of
// the time. Music fills all of it, so that is what opens the gate.
#define HUM 150.f     // Hz, below which nothing counts as music
#define OPEN 1e-4f    // -80 dBFS
#define SHUT 5e-5f    // -86 dBFS
#define BURST .25f    // the share of a block's peak that half of it must reach
#define PROOF 4       // blocks in a row, about 11 ms, before it opens
#define HOLD 1.5f     // seconds of quiet before it shuts
#define SETTLE .3f    // seconds for U3 to settle after its clock starts

// How loud the middle sample of a block is, or 0 if the block is mostly a burst.
static float level(gate_t *g, const int32_t *in, int frames, int rate)
{
    float loud[frames], peak = 0, follow = 1-expf(-6.2831853f*HUM/rate);
    for (int i=0; i<frames; i++) {
        loud[i] = 0;
        for (int side=0; side<2; side++) {
            float x = in[2*i+side]/2147483648.f;
            g->low[side] += follow*(x-g->low[side]);
            loud[i] = fmaxf(loud[i],fabsf(x-g->low[side]));
        }
        peak = fmaxf(peak,loud[i]);
    }
    float steps[] = {OPEN,SHUT}, at = peak*BURST;
    int full = 0, above[2] = {0};
    for (int i=0; i<frames; i++) {
        full += loud[i] > at;
        for (int k=0; k<2; k++) above[k] += loud[i] > steps[k];
    }
    if (2*full <= frames) return 0;
    return 2*above[0] > frames ? OPEN : 2*above[1] > frames ? SHUT : 0;
}

void gate_process(gate_t *g, const int32_t *in, int16_t *out, int frames, int rate)
{
    float now = level(g,in,frames,rate);
    if (g->waited < SETTLE*rate) g->waited += frames;
    else {
        g->proof = now >= OPEN ? g->proof+1 : 0;
        if (now > 0) g->quiet = 0;
        else if (g->quiet < HOLD*rate) g->quiet += frames;
        if (g->proof >= PROOF) g->open = true;
        else if (g->quiet >= HOLD*rate) g->open = false;
    }
    // Open within 5 ms, and fade away over half a second.
    float step = g->open ? 200.f/rate : -2.f/rate;
    for (int i=0; i<frames; i++) {
        g->gain = fminf(1,fmaxf(0,g->gain+step));
        for (int side=0; side<2; side++)
            out[2*i+side] = (int16_t)lroundf(fminf(32767,in[2*i+side]/65536.f*g->gain));
    }
}
