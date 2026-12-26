#pragma once
// The centre network of Zieve_02, for the ESP32-S31. The whole model takes three times longer
// than real time there, mostly to read its stereo network's 4 MB of weights from PSRAM for
// every hop. It is in model/karaoke/Zieve_02/simulation/realtime, with how it was tuned.
#include <stdbool.h>
#include <stdint.h>

enum { GRID = 2, AHEAD = 13, MASK_FRAMES = 11 };
enum { FFT_N = 1024*GRID, HOP = FFT_N / 2, BANDS = 192*GRID,
       MUSIC_DELAY = FFT_N + AHEAD*HOP };
typedef enum { ORIGINAL, BACKING, VOCALS } stem_t;
typedef struct { float re, im; } complex_pair_t;
typedef struct {
    float mid, side, previous, fast_mid, fast_side, slow;
} band_t;

typedef struct {
    int pos, rate;
    int16_t ring[FFT_N][2];
    uint16_t rev[HOP];
    complex_pair_t ordered[FFT_N],fft[FFT_N], twiddle[HOP];
    float window[FFT_N];
    float overlap[HOP], voice[HOP];
    band_t band[BANDS];
    int cursor, write;
    float context_frames[17][BANDS][32];
    int post;
    float residue[BANDS];
    float priority[17][BANDS];
    uint8_t age[BANDS], fresh[MASK_FRAMES][BANDS];
    float predictions[MASK_FRAMES][BANDS], scores[MASK_FRAMES][8];
    complex_pair_t spectra[AHEAD][HOP+1];
    int16_t dry[AHEAD][HOP][2];
} separator_t;

// Packs the weights for the chip's vector unit. Call it once, before anything else here.
bool zieve_prepare(void);
void separator_init(separator_t *s, int rate);
// Interleaved stereo in, one estimate out, MUSIC_DELAY samples later.
void separator_block(separator_t *s, stem_t stem, const int16_t *in, float *out, int frames);
