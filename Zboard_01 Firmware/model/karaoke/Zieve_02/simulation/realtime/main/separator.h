#pragma once
#include <stdint.h>

#ifdef STEM_DELAYED
#ifdef STEM_REFINED
enum { GRID = 2, AHEAD = 13, MASK_FRAMES = 11 };
#else
enum { GRID = 2, AHEAD = 8 };
#endif
#else
enum { GRID = 1, AHEAD = 0 };
#endif
enum { FFT_N = 1024*GRID, HOP = FFT_N / 2, BANDS = 192*GRID,
#ifdef STEM_KARAOKE
       STEREO_AHEAD = 20, ALIGN_ROWS = STEREO_AHEAD-AHEAD+1,
       MUSIC_DELAY = FFT_N + STEREO_AHEAD*HOP };
#else
       MUSIC_DELAY = FFT_N + AHEAD*HOP };
#endif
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
#ifndef STEM_KARAOKE
    float overlap[HOP], voice[HOP];
#endif
    band_t band[BANDS];
#ifdef STEM_DELAYED
    int cursor, write;
    float context_frames[17][BANDS][32];
#ifdef STEM_REFINED
    int post;
    float residue[BANDS];
    float priority[17][BANDS];
    uint8_t age[BANDS], fresh[MASK_FRAMES][BANDS];
    float predictions[MASK_FRAMES][BANDS], scores[MASK_FRAMES][8];
#endif
#ifdef STEM_KARAOKE
    unsigned frame;
    float hf_hist[19][36][16],hf_input[36][20],hf_last[36][16],hf_cut[36][2];
    int16_t __attribute__((aligned(16))) hq[19][38][16];
    float hs[19];
    float hf_mid[1024],hf_side[1024];
    int strong;
    float z0[3][320],z1[5][320],z2[9][320],z3[17][320],z4[3][320],temporal[320];
    float anchor[ALIGN_ROWS][HOP+1];
    float overlap[HOP][2], backing[HOP][2];
    int16_t dry[MUSIC_DELAY][2];
    complex_pair_t spectra[STEREO_AHEAD][FFT_N];
    float features[512*8],a[21][128*24],b[19][32*32];
    float r0[3][768],r1[5][768],r2[9][768],r3[17][768],r4[3][768];
    float bridge[64],expand[768],decoder[3][768],d1[3][32*64],d2[128*48],mask[1024];
    int8_t __attribute__((aligned(16))) qi[6144+128],qhistory[620000];
    float cached[5000];
    int32_t acc[3][768];
#else
    complex_pair_t spectra[AHEAD][HOP+1];
    int16_t dry[AHEAD][HOP][2];
#endif
#endif
#ifdef STEM_GRU
    float hidden[128], encoded[128], gates[2][384], context[768];
    float spectral[576];
    int8_t quantized[576];
#endif
} separator_t;

#include <stdbool.h>
bool zieve_prepare(void);
void separator_init(separator_t *s, int rate);
// l and r are PCM16 values in float. Both estimates have MUSIC_DELAY samples of delay.
void separator_sample(separator_t *s, stem_t stem, float *l, float *r);

void separator_block(separator_t *,stem_t,const int16_t *,float *,int);
