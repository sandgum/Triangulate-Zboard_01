#include "separator.h"
#ifdef STEM_GRU
#include "gru_weights.h"
#endif
#ifdef STEM_DELAYED
#include "delayed_weights.h"
#ifndef DELAY_H0
#define DELAY_H0 24
#define DELAY_H1 16
#endif
#if defined(REFINE_MASK) != defined(STEM_REFINED)
#error Inconsistent mask refinement settings
#endif
#elif !defined(STEM_GRU) || defined(STEM_BLEND)
#include "stem_weights.h"
#endif
#include <math.h>
#include <string.h>

#define PI 3.14159265358979323846f

void separator_init(separator_t *s, int rate)
{
    memset(s, 0, sizeof *s);
    s->rate = rate;
#ifdef STEM_STEADY
    s->stable = 1;
#endif
    for (int i = 0; i < HOP; ++i) {
        float angle = PI * i / HOP;
        s->twiddle[i] = (complex_pair_t){cosf(angle), -sinf(angle)};
        s->window[i] = s->window[FFT_N-1-i] = sinf(PI * (i+.5f) / FFT_N);
    }
}

// Inverse uses conjugate symmetry of a real signal and a 1/N synthesis scale.
static void fft(separator_t *s, int inverse)
{
    complex_pair_t *x = s->fft;
    for (unsigned i=1, j=0; i<FFT_N; i++) {
        unsigned bit = HOP;
        while (j & bit) { j ^= bit; bit >>= 1; }
        j ^= bit;
        if (i < j) {
            complex_pair_t tmp = x[i];
            x[i] = x[j];
            x[j] = tmp;
        }
    }
    for (int half=1; half<FFT_N; half*=2) {
        int step = HOP/half;
        for (int base=0; base<FFT_N; base+=2*half) {
            for (int j=0; j<half; j++) {
                complex_pair_t w = s->twiddle[j*step];
                if (inverse) w.im = -w.im;
                complex_pair_t a = x[base+j], b = x[base+j+half];
                float re = b.re*w.re - b.im*w.im;
                float im = b.re*w.im + b.im*w.re;
                x[base+j] = (complex_pair_t){a.re+re,a.im+im};
                x[base+j+half] = (complex_pair_t){a.re-re,a.im-im};
            }
        }
    }
}

static inline float relative(float x, float y)
{
    // IEEE float exponent plus linear mantissa. Matches train.py logp.
    int32_t a, b;
    x += 1e-12f;
    y += 1e-12f;
    memcpy(&a,&x,sizeof a);
    memcpy(&b,&y,sizeof b);
    float d = (a-b) * (1.f/67108864.f);
    return fmaxf(-2.f, fminf(d,2.f));
}

#ifdef STEM_GRU
#include "recurrent.h"
#endif
#if !defined(STEM_GRU) || defined(STEM_BLEND)
static inline float dot(const float *x, const float *w, float bias, int n)
{
    for (int j=0; j<n; j++) bias += x[j]*w[j];
    return bias;
}

#ifdef STEM_DELAYED
// Store each frame once. The central frame and eight neighbouring frames
// share the same band index, so no full-spectrogram transpose is required.
static float predict_delayed(separator_t *s, int band, const float *current)
{
    enum { SLOTS = 17 };
    static const int taps[] = {-1,1,-2,2,-4,4,-8,8};
    int center = s->write + SLOTS - 8;
    memcpy(s->context_frames[s->write][band],current,32*sizeof(float));
    float x[64], h[DELAY_H0], g[DELAY_H1];
    memcpy(x,s->context_frames[center%SLOTS][band],32*sizeof(float));
    for (int j=0; j<8; ++j) {
        const float *v = s->context_frames[(center+taps[j])%SLOTS][band];
        x[32+4*j]=v[3]; x[33+4*j]=v[6]; x[34+4*j]=v[8]; x[35+4*j]=v[10];
    }
    for (int i=0; i<DELAY_H0; i++) h[i] = fmaxf(0,dot(x,w0+i*64,b0[i],64));
    for (int i=0; i<DELAY_H1; i++) g[i] = fmaxf(0,dot(h,w1+i*DELAY_H0,b1[i],DELAY_H0));
#ifdef DELAY_H2
    float third[DELAY_H2];
    for (int i=0; i<DELAY_H2; ++i)
        third[i]=fmaxf(0,dot(g,w2+i*DELAY_H1,b2[i],DELAY_H1));
#ifdef DELAY_H3
    float fourth[DELAY_H3];
    for (int i=0; i<DELAY_H3; ++i)
        fourth[i]=fmaxf(0,dot(third,w3+i*DELAY_H2,b3[i],DELAY_H2));
    float z=dot(fourth,w4,b4[0],DELAY_H3);
#else
    float z=dot(third,w3,b3[0],DELAY_H2);
#endif
#else
    float z = dot(g,w2,b2[0],DELAY_H1);
#endif
    return 1.f/(1.f+expf(-fmaxf(-14.f,fminf(14.f,z))));
}
#else
// Same small network at every frequency. Output is a soft mid-channel mask.
static float predict(const float *x)
{
    float h[24], g[12];
    for (int i=0; i<24; i++) h[i] = fmaxf(0, dot(x,w0+i*32,b0[i],32));
    for (int i=0; i<12; i++) g[i] = fmaxf(0, dot(h,w1+i*24,b1[i],24));
    float z = dot(g,w2,b2[0],12);
    return 1.f/(1.f+expf(-fmaxf(-14.f,fminf(14.f,z))));
}
#endif
#endif

static inline int bin(int i)
{
    if (i < 128*GRID) return i;
    if (i < 160*GRID) return 128*GRID+4*(i-128*GRID);
    return i == BANDS ? HOP+1 : 256*GRID+8*(i-160*GRID);
}

static inline float energy(const band_t *b, int i)
{
    if (i < 0) i = 0;
    if (i >= BANDS) i = BANDS-1;
    return b[i].mid + b[i].side;
}

#ifdef STEM_REFINED
// The first-stage mask represents the frame eight hops behind the input.
// Aggregate its confidence in six ranges, the vocal range and the full mix.
static void summarize_masks(separator_t *s)
{
    const int frame=(s->write+17-8)%17;
    float sums[8]={0}, weights[8]={0};
    for (int i=0; i<BANDS; ++i) {
        float a=fmaxf(.03f,s->context_frames[frame][i][6]+.8f);
        float w=a*a*a, y=w*s->predictions[s->post][i];
        int j=i<12 ? 0 : i<32 ? 1 : i<64 ? 2 : i<128 ? 3 : i<192 ? 4 : 5;
        weights[j]+=w; sums[j]+=y;
        if (i>=6 && i<128) { weights[6]+=w; sums[6]+=y; }
        weights[7]+=w; sums[7]+=y;
    }
    for (int i=0; i<8; ++i) s->scores[s->post][i]=sums[i]/weights[i];
}

static float refine_mask(const separator_t *s, int i)
{
    static const int taps[]={-1,1,-2,2,-5,5};
    static const int index[]={0,1,3,4,6,7,8,9,10,12,13,27};
    int t=s->post+MASK_FRAMES-5;
    const float *p=s->predictions[t%MASK_FRAMES];
    const float *f=s->context_frames[(s->write+17-13)%17][i];
    float x[32],h[16],g[8];
    x[0]=p[i];
    for (int k=0; k<6; ++k) x[1+k]=s->predictions[(t+taps[k])%MASK_FRAMES][i];
    x[7]=.5f*(p[i>0?i-1:0]+p[i+1<BANDS?i+1:BANDS-1]);
    x[8]=.5f*(p[i>=3?i-3:0]+p[i+3<BANDS?i+3:BANDS-1]);
    x[9]=p[i/2]; x[10]=p[2*i<BANDS?2*i:BANDS-1];
    for (int k=0; k<12; ++k) x[11+k]=f[index[k]];
    for (int k=0; k<8; ++k) x[23+k]=s->scores[t%MASK_FRAMES][k];
    x[31]=.5f*(s->scores[(t-5)%MASK_FRAMES][6]+s->scores[s->post][6]);
    for (int k=0; k<16; ++k) h[k]=fmaxf(0,dot(x,refine_w0+32*k,refine_b0[k],32));
    for (int k=0; k<8; ++k) g[k]=fmaxf(0,dot(h,refine_w1+16*k,refine_b1[k],16));
    float z=dot(g,refine_w2,refine_b2[0],8);
    return 1.f/(1.f+expf(-fmaxf(-14.f,fminf(14.f,z))));
}
#endif

static void estimate(separator_t *s)
{
    band_t *bands = s->band;
    complex_pair_t *x = s->fft;
    float mid=0, side=0;
#if !defined(STEM_GRU) || defined(STEM_BLEND)
    float fast=0, slow=0, bass=0, high=0, presence=0;
    float sum[4]={0}, history[4]={0}, msum[4]={0}, ssum[4]={0};
    float flux=0,hflux=0,sub=0,low=0,upper=0;
#endif
    for (int i=0; i<BANDS; i++) {
        int start=bin(i), end=bin(i+1);
        float m=0, d=0;
        for (int k=start; k<end; k++) {
            // Recover M and S from a single transform of M+jS.
            complex_pair_t a=x[k], b=x[(FFT_N-k)&(FFT_N-1)];
            float mr=(a.re+b.re)*.5f, mi=(a.im-b.im)*.5f;
            float sr=(a.im+b.im)*.5f, si=(b.re-a.re)*.5f;
            m += mr*mr+mi*mi;
            d += sr*sr+si*si;
#ifndef STEM_KARAOKE
            x[k]=(complex_pair_t){mr,mi};
#endif
        }
        band_t *b = &bands[i];
        b->mid=m/(end-start);
        b->side=d/(end-start);
        const float fast_alpha = GRID==2 ? .2944f : .16f;
        b->fast_mid += fast_alpha*(b->mid-b->fast_mid);
        b->fast_side += fast_alpha*(b->side-b->fast_side);
        float p = b->mid+b->side;
        b->slow += (GRID==2 ? .029775f : .015f)*(p-b->slow);
        mid += b->mid;
        side += b->side;
#if !defined(STEM_GRU) || defined(STEM_BLEND)
        fast += b->fast_mid+b->fast_side;
        slow += b->slow;
        if (i<5*GRID) bass += p;
        if (i>=96*GRID) high += p;
        if (i>=6*GRID && i<64*GRID) presence += p;
        int g=i<5*GRID ? 0 : i<32*GRID ? 1 : i<96*GRID ? 2 : 3;
        sum[g]+=p;
        history[g]+=b->fast_mid+b->fast_side;
        msum[g]+=b->mid;
        ssum[g]+=b->side;
        flux+=fmaxf(0,p-b->previous);
        if (g==3) hflux+=fmaxf(0,p-b->previous);
        if (i<3*GRID) sub+=p;
        else if (i<10*GRID) low+=p;
        else if (i<32*GRID) upper+=p;
#endif
    }
    float avg=(mid+side)/BANDS;
#ifdef STEM_GRU
    for (int i=0; i<BANDS; ++i) {
        band_t *b = &bands[i];
        float p = b->mid + b->side;
        s->spectral[3*i] = relative(b->mid,b->side);
        s->spectral[3*i+1] = relative(p,avg);
        s->spectral[3*i+2] = relative(p,b->fast_mid+b->fast_side);
    }
    recurrent_step(s);
#endif
    for (int i=0; i<BANDS; i++) {
        int start=bin(i), end=bin(i+1);
        float hz=(start+end-1)*.5f*s->rate/FFT_N;
        band_t *b = &bands[i];
        float p=energy(bands,i), short_avg=b->fast_mid+b->fast_side;
        float near_power=energy(bands,i-1)+energy(bands,i+1);
        float wide=energy(bands,i-3)+energy(bands,i+3);
#ifdef STEM_GRU
        const float *c = s->context+4*i;
        const float *f = s->spectral+3*i;
        float local[] = {
            f[0], f[1], f[2], relative(b->fast_mid,b->fast_side),
            relative(p,b->previous),relative(short_avg,b->slow),
            relative(p,.5f*near_power),relative(p,.5f*wide),
            fminf(hz/1000,2),hz/12000,
            relative(p,energy(bands,i/2)),relative(p,energy(bands,2*i)),
            c[0],c[1],c[2],c[3]
        };
        float recurrent_mask = predict_recurrent(local);
#endif
#if !defined(STEM_GRU) || defined(STEM_BLEND)
        float features[] = {
            fminf(hz/1000,2),hz/12000,fminf(hz/250,2),
            relative(b->mid,b->side),relative(b->fast_mid,b->fast_side),relative(mid/BANDS,side/BANDS),
            relative(p,avg),relative(p,b->previous),relative(p,short_avg),relative(short_avg,b->slow),
            relative(p,.5f*near_power),relative(p,.5f*wide),relative(p,energy(bands,i/2)),
            relative(p,energy(bands,2*i)),relative(avg,fast/BANDS),relative(bass/(5*GRID),avg),
            relative(high/(96*GRID),avg),relative(presence/(58*GRID),avg),relative(avg,slow/BANDS),
            relative(p,(near_power+wide)*.25f+avg*.1f),
            relative(sum[0]/(5*GRID),history[0]/(5*GRID)),relative(sum[1]/(27*GRID),history[1]/(27*GRID)),
            relative(sum[2]/(64*GRID),history[2]/(64*GRID)),relative(sum[3]/(96*GRID),history[3]/(96*GRID)),
            relative(msum[1]/(27*GRID),ssum[1]/(27*GRID)),relative(msum[2]/(64*GRID),ssum[2]/(64*GRID)),
            relative(msum[3]/(96*GRID),ssum[3]/(96*GRID)),relative(flux/BANDS,avg),
            relative(hflux/(96*GRID),high/(96*GRID)),relative(sub/(3*GRID),low/(7*GRID)),relative(low/(7*GRID),upper/(22*GRID)),
            relative(p,low/(7*GRID))
        };
#ifdef STEM_DELAYED
        float mask=predict_delayed(s,i,features);
#else
        float mask=predict(features);
#endif
#ifdef STEM_BLEND
        // Preserve the baseline low-mid estimate, give more weight to the
        // recurrent consonant estimate above 4 kHz. Interpolate across octaves.
        float mix = .25f + .30f*fminf(1.f,hz/4000.f);
        mask += mix*(recurrent_mask-mask);
#endif
#else
        float mask=recurrent_mask;
#endif
        b->previous=p;
#ifdef STEM_REFINED
        s->predictions[s->post][i]=mask;
    }
    summarize_masks(s);
    for (int i=0; i<BANDS; ++i) {
        int start=bin(i), end=bin(i+1);
        float mask=refine_mask(s,i);
#endif
        for (int k=start; k<end; k++) {
#ifdef STEM_KARAOKE
            s->anchor[s->frame%ALIGN_ROWS][k]=1.f-mask;
#else
#ifdef STEM_DELAYED
            complex_pair_t delayed=s->spectra[s->cursor][k];
            s->spectra[s->cursor][k]=x[k];
            x[k]=delayed;
#endif
            x[k].re *= mask;
            x[k].im *= mask;
            if (k && k<HOP) x[FFT_N-k]=(complex_pair_t){x[k].re,-x[k].im};
#endif
        }
    }
}

#ifdef STEM_KARAOKE
#include "stereo.inc"
#else
static void frame(separator_t *s)
{
    for (int i=0; i<FFT_N; ++i) {
        const int16_t *in=s->ring[(s->pos+i)&(FFT_N-1)];
        float w=s->window[i]*(.5f/32768.f);
        s->fft[i]=(complex_pair_t){(in[0]+in[1])*w,(in[0]-in[1])*w};
    }
    fft(s,0);
    estimate(s);
#ifdef STEM_DELAYED
    s->cursor=(s->cursor+1)%AHEAD;
    s->write=(s->write+1)%17;
#ifdef STEM_REFINED
    s->post=(s->post+1)%MASK_FRAMES;
#endif
#endif
    fft(s,1);
    for (int i=0; i<HOP; i++) {
        s->voice[i]=s->overlap[i]+s->fft[i].re*s->window[i]*(32768.f/FFT_N);
        s->overlap[i]=s->fft[i+HOP].re*s->window[i+HOP]*(32768.f/FFT_N);
    }
}

void separator_sample(separator_t *s, stem_t stem, float *l, float *r)
{
    int16_t *slot=s->ring[s->pos];
    float dl=slot[0], dr=slot[1], v=s->voice[s->pos&(HOP-1)];
#ifdef STEM_DELAYED
    int16_t *delayed=s->dry[s->cursor][s->pos&(HOP-1)];
    dl=delayed[0]; dr=delayed[1];
    delayed[0]=slot[0]; delayed[1]=slot[1];
#endif
    slot[0]=(int16_t)*l;
    slot[1]=(int16_t)*r;
    *l = stem == VOCALS ? v : dl-v;
    *r = stem == VOCALS ? v : dr-v;
    s->pos=(s->pos+1)&(FFT_N-1);
    if (!(s->pos&(HOP-1))) frame(s);
}
#endif

void separator_block(separator_t *s, stem_t stem, const int16_t *in, float *out, int frames)
{
    for (int i=0; i<frames; i++, in+=2, out+=2) {
        out[0] = in[0];
        out[1] = in[1];
        separator_sample(s,stem,out,out+1);
    }
}
