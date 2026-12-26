#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float low[2], gain;
    int waited, quiet, proof;
    bool open;
} gate_t;

// Turns line-in into 16-bit audio, and into pure silence while nothing plays.
// Start with a zeroed gate whenever the input restarts.
void gate_process(gate_t *g, const int32_t *in, int16_t *out, int frames, int rate);
