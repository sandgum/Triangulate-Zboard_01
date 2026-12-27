#pragma once
#include <math.h>
#include <stdbool.h>
#include "volume.h"

// Gives the chimes a volume of their own. The amplifier has one volume register for all that
// it plays, so while a chime sounds the register holds the louder of the two volumes, and the
// music or the chime is turned down here instead.
//
// The register acts at once, but a block of sound waits in a queue first. So every block notes
// the register value it was made for, and the register never goes above the lowest of those
// still waiting. Neither the music nor a chime can then come out louder than it should, only
// a little quieter for a few blocks.
//
// A boost in the EQ or the bass works the same way: the register holds `room` more than the music
// needs, and the music is turned down by as much here. So it can't clip before the volume is full.
//
// Volumes are levels, as in volume.h. 0 is silent.
enum { PAST = 16, SILENT = 1000, RISE = 4 }; // RISE takes the longest change through before any chime starts
typedef struct {
    int amp;                 // what the register holds
    int cut;                 // how far the newest block's music is turned down
    int made[PAST];          // the register value each recent block was made for
    unsigned n;              // blocks so far
    float music, chime;      // the gains that the newest block ended on
} blend_t;

static inline float half_db(int down) { return down <= 0 ? 1 : down >= SILENT ? 0 : powf(10,-down/40.f); }

static inline int blend_top(int volume, int room, int chime)
{
    int top = !volume ? 0 : volume+room < TOP ? volume+room : TOP;
    return top > chime ? top : chime;
}

// The amplifier has just started, with nothing waiting. Returns what the register should hold.
static inline int blend_reset(blend_t *b, int volume, int room)
{
    int top = blend_top(volume,room,0);
    *b = (blend_t){.amp=top,.cut=top-volume,.music=half_db(top-volume)};
    for (int i=0; i<PAST; i++) b->made[i] = SILENT;
    return top;
}

// What the register should hold now, with `waiting` blocks that may still be heard. `chime` is
// the chimes' volume while one sounds, or 0. Write the register, then put what it holds in amp.
static inline int blend_amp(const blend_t *b, int volume, int room, int chime, int waiting)
{
    int top = blend_top(volume,room,chime);
    // Turned back down in small steps, as the music takes over from the register.
    int amp = b->cut && top < b->amp ? b->amp-1 : top;
    for (int i=1; i<=waiting && i<=PAST; i++) {
        int made = b->made[(b->n-i)%PAST];
        if (made < amp) amp = made;
    }
    return amp;
}

// Gains for the start and the end of the next block.
static inline void blend_block(blend_t *b, int volume, int room, int chime, float music[2], float chimes[2])
{
    int top = blend_top(volume,room,chime), made;
    if (volume) {
        int want = top-volume, least = b->amp-volume;
        b->cut = want > b->cut+RISE ? b->cut+RISE : want;
        if (b->cut < least) b->cut = least;
        made = volume+b->cut;
    } else {
        b->cut = top || b->amp ? SILENT : 0; // a muted amplifier needs no help
        made = top > b->amp ? top : b->amp;
    }
    b->made[b->n++%PAST] = made;
    music[0] = b->music;
    chimes[0] = b->chime;
    b->music = music[1] = half_db(b->cut);
    b->chime = chimes[1] = chime ? half_db(made-chime) : 0;
}
