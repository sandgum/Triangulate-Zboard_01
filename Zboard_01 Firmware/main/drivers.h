#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "dsp.h"
#include "volume.h"

// Each speaker has a level of its own, in dB under full output, whatever the volume is. It covers
// all that the speaker plays: music, chimes and the measurement sweep.
//
// When music draws more than the power supply allows, the board lowers the levels by as much as that
// music was over, and remembers it. So once the volume has been at 100%, they are the loudest that
// the speakers can play there. Each current limit has levels of its own.
enum { DRIVER_LEAST = -30, DRIVER_SETS = 5 };
typedef struct {
    int8_t db[2];
    uint8_t clamped; // the board lowered them last, not the user
    uint8_t used;    // chosen for this limit. Until then they follow the ones in use before it.
} drivers_t;

// The limits that fuse_safe() comes to, about 1.3, 2.1, 2.5, 2.9 and 4.2 A, each with its own set.
static inline int driver_set(float most)
{
    return most < 1.7f ? 0 : most < 2.35f ? 1 : most < 2.75f ? 2 : most < 3.6f ? 3 : 4;
}

static inline int8_t driver_db(int db) { return db < DRIVER_LEAST ? DRIVER_LEAST : db > 0 ? 0 : db; }

// The louder of the speakers that play. The amplifier's own volume goes down by this much, and only
// the difference between the two is left to dsp_output().
static inline int driver_top(const int8_t db[2], output_t output, int speaker)
{
    return output == MONO ? db[speaker == 1] : db[0] > db[1] ? db[0] : db[1];
}

// A volume, as a level, with the speakers' own levels taken off. Never silent unless it was.
static inline int driver_level(int level, int top)
{
    return level <= 0 ? 0 : level+2*top < 1 ? 1 : level+2*top;
}

// The power supply changed. A limit without levels of its own starts with the balance between the
// speakers in use so far. What the board took off for a weaker supply is given back.
static inline void driver_move(drivers_t *sets, int from, int to)
{
    if (from == to || sets[to].used) return;
    int back = sets[from].clamped && to > from ? driver_top(sets[from].db,STEREO,0) : 0;
    for (int i=0; i<2; i++) sets[to].db[i] = driver_db(sets[from].db[i]-back);
    sets[to].clamped = 0;
}

// Music at `level` was too much, and at `fits` it would have been fine. Lowers what plays, by whole
// decibels. Returns whether that changed anything.
static inline bool driver_clamp(drivers_t *d, output_t output, int speaker, int level, int fits)
{
    int over = (level-fits+1)/2;
    if (level <= 0 || level <= fits) return false;
    bool changed = false;
    for (int i=0; i<2; i++) {
        if (output == MONO && i != (speaker == 1)) continue;
        int8_t next = driver_db(d->db[i]-over);
        changed |= next != d->db[i];
        d->db[i] = next;
    }
    if (changed) d->clamped = d->used = 1;
    return changed;
}
