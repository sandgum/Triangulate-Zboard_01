#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "volume.h"

// The computer's volume and mute, kept in step with the board's volume. USB counts in 1/256 dB
// and gets steps of half a decibel, from -50 dB, which is silent, to 0.
#define LEVEL_LEAST (-50*256)
typedef struct { int value; int16_t db; bool muted, asked; } level_t;

// What the computer set, so that it reads back what it wrote. After a change made on the board,
// the board's own volume.
static inline int16_t level_db(const level_t *l) { return l->db; }

static inline void level_set(level_t *l, int16_t db)
{
    l->db = db < LEVEL_LEAST ? LEVEL_LEAST : db > 0 ? 0 : db;
    l->value = l->db == LEVEL_LEAST ? 0 : volume_percent(TOP+l->db/128);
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
    int db = (volume_level(volume)-TOP)*128;
    l->value = volume;
    l->db = db < LEVEL_LEAST ? LEVEL_LEAST : db;
    l->muted = false;
}
