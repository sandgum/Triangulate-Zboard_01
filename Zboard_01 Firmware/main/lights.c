#include "lights.h"
#include <math.h>
#include <stdlib.h>

#define PI 3.14159265f
#define FOLLOW 110.f  // ms, how quickly colours and brightness catch up
#define BREATH 3000.f // one slow pulse while Bluetooth has no phone
#define SWEEP 850.f   // the volume sweep, from one end to the other
#define LEFT -2.5f    // far enough out that no LED notices it start or stop
#define RIGHT (LEDS+1.5f)

static float smooth(float x)
{
    x = fminf(1,fmaxf(0,x));
    return x*x*(3-2*x);
}

// Rises from nothing and falls back to it while x runs from 0 to 1.
static float swell(float x)
{
    if (x <= 0 || x >= 1) return 0;
    float s = sinf(PI*x);
    return s*s;
}

// Two followers in a row start and end softly, and the target can move at any time.
static void follow(ease_t *e, float target, float share)
{
    e->lag += share*(target-e->lag);
    e->value += share*(e->lag-e->value);
    if (fabsf(target-e->lag) < .002f && fabsf(target-e->value) < .002f) e->lag = e->value = target;
}

static void sweep(lights_t *l, int way)
{
    if (l->way == way) l->again = true; // still running, so follow it with another
    else {
        if (!l->way) l->spot = way > 0 ? LEFT : RIGHT;
        l->way = way;
        l->again = false;
    }
}

static void notice(lights_t *l, const scene_t *s, float dt)
{
    const scene_t was = l->scene;
    l->scene = *s;
    if (s->on != was.on) {
        l->switched = 0;
        for (int i=0; i<LEDS; i++) l->from[i] = l->power[i];
    }
    if (s->on && was.on && s->volume != was.volume) sweep(l,s->volume > was.volume ? 1 : -1);
    bool phone = s->input == BLUETOOTH && was.input == BLUETOOTH;
    if (s->linked && !was.linked && phone) l->joined = 0;
    if (s->linked != was.linked || !phone) l->breath = 0;
    // Phones can report a blink of silence between tracks. Wait for it to last.
    if (!phone || !s->on || !s->linked || !was.linked) {
        l->playing = s->playing;
        l->doubt = 0;
    } else if (s->playing == l->playing) l->doubt = 0;
    else if ((l->doubt += dt) >= 150) {
        l->playing = s->playing;
        l->beat = l->doubt = 0;
    }
}

void lights_frame(lights_t *l, const scene_t *s, uint32_t now, uint8_t out[LEDS][3])
{
    if (!l->started) {
        *l = (lights_t){.started=true,.scene=*s,.now=now,.playing=s->playing,
                        .switched=1e6f,.joined=1e6f,.beat=1e6f,.glow={1,1}};
        if (s->on) for (int i=0; i<LEDS; i++) l->from[i] = 1;
    }
    float dt = fminf(100,now-l->now), share = 1-expf(-dt/FOLLOW);
    l->now = now;
    l->switched += dt;
    l->joined += dt;
    l->beat += dt;
    l->breath += dt;
    notice(l,s,dt);

    // Bluetooth is blue, line-in blue-green, USB purple and an armed update amber.
    const float colour[] = {s->input == USB ? s->level/2 : 0, s->input == LINE ? s->level : 0, s->level};
    const float amber[] = {30,12,0};
    for (int c=0; c<3; c++) follow(&l->colour[c],colour[c],share);
    follow(&l->amber,s->armed,share);
    bool waiting = s->input == BLUETOOTH && !s->linked;
    follow(&l->glow,waiting ? .38f+.24f*cosf(2*PI*l->breath/BREATH) : 1,share);

    if (l->way) {
        l->spot += l->way*dt*(RIGHT-LEFT)/SWEEP;
        if (l->way > 0 ? l->spot >= RIGHT : l->spot <= LEFT) {
            l->spot = l->way > 0 ? LEFT : RIGHT;
            if (!l->again) l->way = 0;
            l->again = false;
        }
    }
    // The rest dims a little around the sweep, and this eases in and out by itself.
    follow(&l->dim,l->way != 0,share);

    for (int i=0; i<LEDS; i++) {
        bool outer = i == 0 || i == LEDS-1;
        // On opens from the middle. Off closes into it, with a last glow there.
        float start = s->on ? (outer ? 180 : 0) : (outer ? 0 : 300);
        float share_on = smooth((l->switched-start)/500);
        l->power[i] = l->from[i] + (s->on-l->from[i])*share_on;
        float gain = l->glow.value*l->power[i];
        gain *= 1 + (s->on ? .7f*swell((l->switched-start)/800) : outer ? 0 : .9f*swell(l->switched/500));

        gain *= 1 + swell(l->joined/1000); // a phone has connected
        // Play spreads outwards as light, pause draws inwards as shade.
        float late = l->playing == outer ? 140 : 0;
        gain *= 1 + (l->playing ? 1.f : -.8f)*swell((l->beat-late)/480);
        float away = i-l->spot;
        float bright = l->way ? expf(-away*away/1.4f) : 0;
        gain *= (1-.35f*l->dim.value*(1-bright)) * (1+1.2f*bright);

        for (int c=0; c<3; c++) {
            float v = l->colour[c].value*gain;
            v += (amber[c]-v)*l->amber.value;
            // Quarter steps, shared out over the coming frames.
            int quarters = l->carry[i][c] + (int)lroundf(4*fminf(255,fmaxf(0,v)));
            out[i][c] = quarters/4 > 255 ? 255 : quarters/4;
            l->carry[i][c] = quarters%4;
        }
    }
}
