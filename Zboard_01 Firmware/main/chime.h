#pragma once
#include "dsp.h"
#include <stdint.h>

// The first three are the inputs, in input_t's order.
typedef enum { CHIME_POWER = INPUTS, CHIME_LINKED, CHIME_UNLINKED, CHIME_OFF, CHIMES } chime_t;

// Each sound is up to nine synth layers, too much work to do beside the music. So each is
// drawn once, as mono samples at CHIME_RATE, and only played back from then on.
enum { CHIME_RATE = 48000 };
int chime_frames(int chime);
void chime_draw(int chime, int16_t *samples);

typedef struct {
    const int16_t *samples;
    int frames, at;      // at is negative until it starts
    float between, gain; // how far it is to the next sample, and 1 to 0 as it makes way
    bool leaving;
} voice_t;
typedef struct { voice_t now, before; } chimes_t;

// Without samples, nothing plays.
void chime_start(chimes_t *c, int chime, const int16_t *samples);
// Adds what is playing to the music, going from the first gain to the second. The rate may
// change part way through.
void chime_mix(chimes_t *c, int16_t *stereo, int frames, int rate, const float gain[2]);
