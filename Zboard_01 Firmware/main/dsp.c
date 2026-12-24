#include "dsp.h"
#include <math.h>
#include <string.h>

#define TAU 6.28318530718f

static void add_peak(dsp_t *d, peak_t p)
{
    if (!p.db || p.hz >= d->mix.rate * 0.5f) return;
    float w = TAU * p.hz / d->mix.rate;
    float a = powf(10, p.db / 40), alpha = sinf(w) / (2 * p.q);
    float scale = 1 / (1 + alpha / a);
    float b1 = -2 * cosf(w) * scale;
    d->sections[d->count++] = (biquad_t){
        .b0 = (1 + alpha*a)*scale, .b1 = b1, .b2 = (1 - alpha*a)*scale,
        .a1 = b1, .a2 = (1 - alpha/a)*scale
    };
}

void dsp_setup(dsp_t *d, const mix_t *mix)
{
    memset(d,0,sizeof *d);
    dsp_update(d,mix);
}

// ADC gain in 0.5 dB steps. 70% is unity, above that use the input PGA.
int mic_pga(int level)
{
    return level > 70 ? (level-70)*2 : 0;
}

void dsp_update(dsp_t *d, const mix_t *mix)
{
    // Avoid restarting the overlap buffers when adjusting mic volume or EQ.
    if (mix->active && mix->stem != ORIGINAL && !mix->measure &&
        (!d->mix.active || d->mix.stem == ORIGINAL || d->mix.measure ||
         d->mix.input != mix->input || d->mix.rate != mix->rate))
        separator_init(&d->separator,mix->rate);
    d->mic_target = mix->mic && !mix->measure && mix->input != LINE ?
        powf(10.f,fminf(0.f,(mix->mic-70)*.03f)) : 0;
    if (!d->mic_target) d->mic_gain=0;
    mix_t prev = d->mix;
    prev.mic=mix->mic;
    d->mix=*mix;
    if (!memcmp(&prev,mix,sizeof prev)) return;
    d->count=0;
    d->sample=0;
    d->phase=0;
    d->gain = powf(10, mix->correction.pre / 20);
    for (int i = 0; i < mix->correction.n; ++i) add_peak(d, mix->correction.peak[i]);
    if (mix->measure) {
        d->delta = TAU * 30 / mix->rate;
        d->ratio = pow(fmin(20000, .45 * mix->rate)/30, 1.0/(SWEEP_SECONDS * mix->rate));
    } else {
        const float hz[] = {60,250,1000,4000,12000};
        for (int i = 0; i < 5; i++) add_peak(d, (peak_t){hz[i], 1, mix->eq[i]});
    }
}

static int16_t filter(dsp_t *d, float x, int side)
{
    x *= d->gain;
    for (int i = 0; i < d->count; i++) {
        biquad_t *b = &d->sections[i];
        float y = b->b0*x + b->z1[side];
        b->z1[side] = b->b1*x - b->a1*y + b->z2[side];
        b->z2[side] = b->b2*x - b->a2*y;
        x = y;
    }
    return (int16_t)fmaxf(-32768, fminf(32767, x));
}

void dsp_process(dsp_t *d, int16_t *stereo, const int32_t *mic, int frames)
{
    for (int i = 0; i < frames; i++, stereo += 2) {
        float l = stereo[0], r = stereo[1];
        if (d->mix.measure) {
            int left = d->mix.rate * SWEEP_SECONDS - d->sample;
            if (left <= 0) {
                stereo[0] = stereo[1] = 0;
                continue;
            }
            float edge = fminf(d->sample, left-1) * 100 / d->mix.rate;
            l = r = 8192 * sinf(d->phase) * fminf(1, edge);
            d->phase += d->delta;
            if (d->phase >= TAU) d->phase -= TAU;
            d->delta *= d->ratio;
            ++d->sample;
        } else {
            if (d->mix.stem != ORIGINAL)
                separator_sample(&d->separator,d->mix.stem,&l,&r);
            if (d->mix.mono) l = r = (l+r)*.5f;
            // Inject live voice after source separation so the singer isn't
            // suppressed or delayed by the model. Both inputs share the master EQ.
            if (mic && d->mic_target > 0) {
                d->mic_gain += .005f*(d->mic_target-d->mic_gain);
                float x = ((float)mic[2*i]+(float)mic[2*i+1])*(.5f/65536.f)*d->mic_gain;
                l += x;
                r += x;
            }
        }
        stereo[0] = filter(d,l,0);
        stereo[1] = filter(d,r,1);
    }
}
