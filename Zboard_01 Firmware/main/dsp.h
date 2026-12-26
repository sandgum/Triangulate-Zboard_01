#pragma once
#include <stdint.h>
#include <stdbool.h>
#include "separator.h"
#define SWEEP_SECONDS 6
typedef enum { BLUETOOTH, LINE, USB, INPUTS } input_t;
// TWO_WAY plays the mono sum with the bass on speaker A and the treble on speaker B.
typedef enum { STEREO, MONO, TWO_WAY } output_t;
enum { CROSSOVER_MIN = 1000, CROSSOVER_MAX = 8000 }; // Hz
typedef struct { float hz, q, db; } peak_t;
typedef struct { int n; float pre; peak_t peak[8]; } correction_t;
typedef struct {
    int rate, eq[5], measure;
    bool active;
    output_t output;
    int crossover;
    input_t input;
    stem_t stem;
    int mic;
    correction_t correction;
} mix_t;
typedef struct { float b0,b1,b2,a1,a2,z1[2],z2[2]; } biquad_t;
typedef struct { float band, low; } svf_t;
typedef struct {
    mix_t mix;
    biquad_t sections[13];
    svf_t split[2][2]; // the crossover: two filters in a row for each speaker
    float split_g, split_a;
    int count, sample;
    float gain, phase;
    double delta, ratio;
    float mic_gain, mic_target;
    float last[2], tail[2]; // eases over the jump when separation starts or stops
    bool jump;
    int warm; // samples since separation began. Its sound fades in once it arrives.
    separator_t separator;
} dsp_t;
void dsp_setup(dsp_t *d, const mix_t *mix);
void dsp_update(dsp_t *d, const mix_t *mix);
int mic_pga(int level);
void dsp_process(dsp_t *d, int16_t *stereo, const int32_t *mic, int frames);
// The crossover. Everything for the speakers goes through it last, chimes and the
// measurement sweep included, so that no bass can reach a tweeter.
void dsp_output(dsp_t *d, int16_t *stereo, int frames);
