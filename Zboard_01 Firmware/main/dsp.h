#pragma once
#include <stdint.h>
#include <stdbool.h>
#include "separator.h"
#define SWEEP_SECONDS 6
typedef enum { BLUETOOTH, LINE, USB, INPUTS } input_t;
// TWO_WAY plays the mono sum with the bass on speaker A and the treble on speaker B.
typedef enum { STEREO, MONO, TWO_WAY } output_t;
enum { CROSSOVER_MIN = 1000, CROSSOVER_MAX = 8000 }; // Hz
enum { EQ_MOST = 24 }; // dB, up and down
typedef struct { float hz, q, db; } peak_t;
typedef struct { int n; float pre; peak_t peak[8]; } correction_t;
typedef struct {
    int rate, eq[5], measure;
    bool active;
    output_t output;
    int crossover;
    int speaker; // which one plays in MONO: 0 is A, 1 is B
    int8_t driver[2]; // each speaker's own level, in dB under full output
    input_t input;
    stem_t stem;
    int mic;
    float bass; // dB added to the deepest bass, less and less up to about 500 Hz
    correction_t correction;
} mix_t;
typedef struct { float b0,b1,b2,a1,a2,z1[2],z2[2]; } biquad_t;
typedef struct { float band, low; } svf_t;
typedef struct {
    mix_t mix;
    biquad_t sections[13];
    svf_t split[2][2]; // the crossover: two filters in a row for each speaker
    float split_g, split_a;
    float open[2]; // each speaker's gain, fading as it is chosen or its level changes
    int count, sample;
    float gain, phase;
    float shelf, shelf_k, low[2]; // the bass on top: its share, its filter and what that holds
    float fade[2]; // the volume at the start and the end of the next block
    float squeeze; // the limiter's gain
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
// The most that the EQ, the correction and the bass lift any frequency by, in dB. The caller plays
// that much louder and sets `fade` that much lower, so that a boost has room to grow into.
float dsp_boost(const mix_t *mix);
// At full volume there is no room left. A limiter then turns the music down while it would clip.
void dsp_process(dsp_t *d, int16_t *stereo, const int32_t *mic, int frames);
// The crossover, the one speaker in MONO, and how much quieter one speaker is than the other. What
// both have in common is up to the caller, as in drivers.h. Everything for the speakers goes through this
// last, chimes and the measurement sweep included, so that no bass can reach a tweeter.
void dsp_output(dsp_t *d, int16_t *stereo, int frames);
