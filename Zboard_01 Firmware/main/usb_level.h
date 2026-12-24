#pragma once
#include <stdbool.h>
#include <stdint.h>

// The computer's volume and mute, kept in step with the board's volume. One
// board step is 0.5 dB, so 0 to 100 is -50 to 0 dB. USB counts in 1/256 dB.
typedef struct { int value; bool muted, asked; } level_t;

static inline int16_t level_db(const level_t *l) { return (l->value-100)*128; }

static inline void level_set(level_t *l, int16_t db)
{
    int value = 100 + db/128;
    l->value = value < 0 ? 0 : value > 100 ? 100 : value;
    l->asked = true;
}

static inline void level_mute(level_t *l, bool muted)
{
    l->muted = muted;
    l->asked = true;
}

// The board volume the computer asked for since the last call, or -1.
static inline int level_take(level_t *l)
{
    if (!l->asked) return -1;
    l->asked = false;
    return l->muted ? 0 : l->value;
}

// Tell the computer about a change made on the board. A request that is still
// waiting wins, and muting keeps the level that unmuting returns to.
static inline void level_report(level_t *l, int volume)
{
    if (l->asked || volume == (l->muted ? 0 : l->value)) return;
    l->value = volume;
    l->muted = false;
}
