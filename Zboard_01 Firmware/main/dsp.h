#pragma once
#include <stdint.h>
#include <stdbool.h>
#define SWEEP_SECONDS 6
typedef struct { float hz, q, db; } peak_t;
typedef struct { int n; float pre; peak_t peak[8]; } correction_t;
typedef struct {
    int rate, eq[5], measure;
    bool mono, karaoke, line, active;
    correction_t correction;
} mix_t;
typedef struct { float b0,b1,b2,a1,a2,z1[2],z2[2]; } biquad_t;
typedef struct {
    mix_t mix;
    biquad_t sections[13];
    int count, sample;
    float gain, phase;
    double delta, ratio;
} dsp_t;
void dsp_setup(dsp_t *d, const mix_t *mix);
void dsp_process(dsp_t *d, int16_t *stereo, int frames);
