#pragma once
#include <stdint.h>
#include <stdbool.h>
#include "separator.h"
#define SWEEP_SECONDS 6
typedef enum { BLUETOOTH, LINE, USB, INPUTS } input_t;
typedef struct { float hz, q, db; } peak_t;
typedef struct { int n; float pre; peak_t peak[8]; } correction_t;
typedef struct {
    int rate, eq[5], measure;
    bool mono, active;
    input_t input;
    stem_t stem;
    int mic;
    correction_t correction;
} mix_t;
typedef struct { float b0,b1,b2,a1,a2,z1[2],z2[2]; } biquad_t;
typedef struct {
    mix_t mix;
    biquad_t sections[13];
    int count, sample;
    float gain, phase;
    double delta, ratio;
    float mic_gain, mic_target;
    separator_t separator;
} dsp_t;
void dsp_setup(dsp_t *d, const mix_t *mix);
void dsp_update(dsp_t *d, const mix_t *mix);
int mic_pga(int level);
void dsp_process(dsp_t *d, int16_t *stereo, const int32_t *mic, int frames);
