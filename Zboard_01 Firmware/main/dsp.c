#include "dsp.h"
#include "drivers.h"
#include <math.h>
#include <stddef.h>
#include <string.h>

#define TAU 6.28318530718f
enum { BLOCK = 128, FADE = 480 };
#define BASS_HZ 150.f // the middle of the bass boost's slope, which fits ISO 226 to within .4 dB
#define RELEASE 25.f  // dB a second that the limiter lets go by, slow enough for the deepest bass

static float bass_hz(float db) { return BASS_HZ*powf(10,-db/40); }

static void add_peak(dsp_t *d, peak_t p)
{
    if (!p.db || p.hz >= d->mix.rate * 0.5f) return;
    float w = TAU * p.hz / d->mix.rate;
    float a = powf(10, p.db / 40), alpha = sinf(w) / (2 * p.q);
    float scale = 1 / (1 + alpha / a);
    biquad_t *f = &d->sections[d->count++];
    f->b0 = (1 + alpha*a)*scale;
    f->b1 = f->a1 = -2 * cosf(w) * scale;
    f->b2 = (1 - alpha*a)*scale;
    f->a2 = (1 - alpha/a)*scale;
}

// Two Butterworth filters in a row on each side make a fourth-order Linkwitz-Riley
// crossover: 24 dB per octave, and the two speakers add back up to a flat response.
// State-variable filters, because those can be retuned while music plays without a thump.
static void split(dsp_t *d)
{
    float hz = fminf(CROSSOVER_MAX,fmaxf(CROSSOVER_MIN,d->mix.crossover));
    d->split_g = tanf(.5f * TAU * hz / d->mix.rate);
    d->split_a = 1 / (1 + d->split_g*(d->split_g + 1.41421356f));
}

static float share(const mix_t *mix, int side)
{
    if (mix->output == MONO) return side == (mix->speaker == 1);
    int under = mix->driver[side]-driver_top(mix->driver,mix->output,mix->speaker);
    return under ? powf(10,under/20.f) : 1;
}

void dsp_setup(dsp_t *d, const mix_t *mix)
{
    memset(d,0,offsetof(dsp_t,separator)); // separator_init clears the rest
    dsp_update(d,mix);
    for (int side = 0; side < 2; side++) d->open[side] = share(mix,side);
    d->fade[0] = d->fade[1] = d->squeeze = 1;
}

// A peaking filter's gain in power, from the analogue filter it is made from.
static float peak_power(peak_t p, float x, int rate)
{
    if (!p.db || p.hz >= rate*.5f) return 1;
    x /= tanf(.5f*TAU*p.hz/rate);
    float a = powf(10,p.db/40), flat = (1-x*x)*(1-x*x), up = a*x/p.q, down = x/(a*p.q);
    return (flat+up*up)/(flat+down*down);
}

static const float eq_hz[5] = {60,250,1000,4000,12000};

float dsp_boost(const mix_t *mix)
{
    enum { GRID = 40 };
    float most = 0, g = powf(10,mix->bass/20), turn = bass_hz(mix->bass);
    for (int i = 0; i < GRID+5+mix->correction.n; i++) {
        float hz = i < GRID ? 20*powf(1000,i/(GRID-1.f)) :
                   i < GRID+5 ? eq_hz[i-GRID] : mix->correction.peak[i-GRID-5].hz;
        if (hz >= mix->rate*.5f) continue;
        float x = tanf(.5f*TAU*hz/mix->rate), y = hz/turn, power = (g*g+y*y)/(1+y*y);
        for (int b = 0; b < 5; b++) power *= peak_power((peak_t){eq_hz[b],1,mix->eq[b]},x,mix->rate);
        for (int b = 0; b < mix->correction.n; b++) power *= peak_power(mix->correction.peak[b],x,mix->rate);
        float db = 10*log10f(power)+mix->correction.pre;
        if (db > most) most = db;
    }
    return most;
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
         d->mix.input != mix->input || d->mix.rate != mix->rate)) {
        separator_init(&d->separator,mix->rate);
        d->warm = 0;
    }
    if ((mix->stem != ORIGINAL) != (d->mix.stem != ORIGINAL)) d->jump = true;
    d->mic_target = mix->mic && !mix->measure && mix->input != LINE ?
        powf(10.f,fminf(0.f,(mix->mic-70)*.03f)) : 0;
    if (!d->mic_target) d->mic_gain=0;
    mix_t prev = d->mix;
    prev.mic=mix->mic;
    d->mix=*mix;
    if (!memcmp(&prev,mix,sizeof prev)) return;
    if (mix->output != TWO_WAY || prev.output != TWO_WAY) memset(d->split,0,sizeof d->split);
    split(d);
    int before = d->count;
    d->count=0;
    d->sample=0;
    d->phase=0;
    d->gain = powf(10, mix->correction.pre / 20);
    for (int i = 0; i < mix->correction.n; ++i) add_peak(d, mix->correction.peak[i]);
    if (mix->measure) {
        d->delta = TAU * 30 / mix->rate;
        d->ratio = pow(fmin(20000, .45 * mix->rate)/30, 1.0/(SWEEP_SECONDS * mix->rate));
    } else {
        for (int i = 0; i < 5; i++) add_peak(d, (peak_t){eq_hz[i], 1, mix->eq[i]});
    }
    // The same filters at new settings carry on from where they were, without a click.
    if (d->count != before || mix->measure != prev.measure)
        for (int i = 0; i < 13; i++) for (int side = 0; side < 2; side++)
            d->sections[i].z1[side] = d->sections[i].z2[side] = 0;
}

static int16_t clip(float x) { return (int16_t)fmaxf(-32768, fminf(32767, x)); }

static void filter(biquad_t *b, float *data, int frames)
{
    float a = b->z1[0], c = b->z2[0], e = b->z1[1], f = b->z2[1];
    for (int i = 0; i < frames; i++) {
        float l = data[2*i], r = data[2*i+1];
        float y = b->b0*l + a, z = b->b0*r + e;
        a = b->b1*l - b->a1*y + c;
        c = b->b2*l - b->a2*y;
        e = b->b1*r - b->a1*z + f;
        f = b->b2*r - b->a2*z;
        data[2*i] = y;
        data[2*i+1] = z;
    }
    b->z1[0] = a; b->z2[0] = c; b->z1[1] = e; b->z2[1] = f;
}

// Bass on top of the music: y = x + shelf * lowpass(x). Its share moves smoothly from block to
// block, so that the volume can turn under it without a click.
static void deepen(dsp_t *d, float *data, int frames)
{
    float want = powf(10,d->mix.bass/20)-1, k = 1-expf(-TAU*bass_hz(d->mix.bass)/d->mix.rate);
    if (!d->shelf) {
        d->low[0] = d->low[1] = 0;
        d->shelf_k = k;
        if (want <= 0) return;
    }
    float share = d->shelf, next = share+.3f*(want-share);
    if (fabsf(want-next) < .001f) next = want;
    d->shelf_k += .3f*(k-d->shelf_k);
    for (int side = 0; side < 2; side++) {
        float low = d->low[side], gain = share, step = (next-share)/frames;
        for (int i = 0; i < frames; i++) {
            low += d->shelf_k*(data[2*i+side]-low);
            data[2*i+side] += (gain += step)*low;
        }
        d->low[side] = low;
    }
    d->shelf = next;
}

// The music's own volume, and under it the limiter. It comes down with the peak that needs it
// and lets go slowly, on both sides alike so that nothing moves between the speakers.
static void level(dsp_t *d, float *data, int frames)
{
    float gain = d->fade[0], step = (d->fade[1]-gain)/frames, squeeze = d->squeeze;
    const float release = powf(10,RELEASE/20/d->mix.rate);
    for (int i = 0; i < frames; i++) {
        gain += step;
        float l = data[2*i]*gain, r = data[2*i+1]*gain, peak = fmaxf(fabsf(l),fabsf(r));
        if (peak*squeeze > 32768) squeeze = 32768/peak;
        else if (squeeze < 1) squeeze = fminf(1,squeeze*release);
        data[2*i] = l*squeeze;
        data[2*i+1] = r*squeeze;
    }
    d->fade[0] = d->fade[1];
    d->squeeze = squeeze;
}

static void block(dsp_t *d, int16_t *stereo, const int32_t *mic, int frames)
{
    float data[2*BLOCK];
    if (d->mix.measure) {
        for (int i = 0; i < frames; i++) {
            int left = d->mix.rate * SWEEP_SECONDS - d->sample;
            float edge = fminf(d->sample, left-1) * 100 / d->mix.rate;
            data[2*i] = data[2*i+1] = left > 0 ? 8192 * sinf(d->phase) * fminf(1, edge) : 0;
            if (left <= 0) continue;
            d->phase += d->delta;
            if (d->phase >= TAU) d->phase -= TAU;
            d->delta *= d->ratio;
            ++d->sample;
        }
    } else {
        if (d->mix.stem != ORIGINAL) {
            separator_block(&d->separator,d->mix.stem,stereo,data,frames);
            for (int i = 0; i < frames && d->warm < MUSIC_DELAY+FADE; i++, d->warm++) {
                float gain = fmaxf(0,d->warm-MUSIC_DELAY)/FADE;
                data[2*i] *= gain;
                data[2*i+1] *= gain;
            }
        } else for (int i = 0; i < 2*frames; i++) data[i] = stereo[i];
        for (int side = 0; side < 2; side++) {
            if (d->jump) d->tail[side] = d->last[side] - data[side];
            for (int i = 0; i < frames && d->tail[side]; i++) {
                data[2*i+side] += d->tail[side];
                d->tail[side] = fabsf(d->tail[side]) < .5f ? 0 : .99f*d->tail[side];
            }
            d->last[side] = data[2*(frames-1)+side];
        }
        d->jump = false;
        for (int i = 0; i < frames; i++) {
            float l = data[2*i], r = data[2*i+1];
            if (d->mix.output != STEREO) l = r = (l+r)*.5f;
            // Inject live voice after source separation so the singer isn't
            // suppressed or delayed by the model. Both inputs share the master EQ.
            if (mic && d->mic_target > 0) {
                d->mic_gain += .005f*(d->mic_target-d->mic_gain);
                float x = ((float)mic[2*i]+(float)mic[2*i+1])*(.5f/65536.f)*d->mic_gain;
                l += x;
                r += x;
            }
            data[2*i] = l;
            data[2*i+1] = r;
        }
    }
    for (int i = 0; i < 2*frames; i++) data[i] *= d->gain;
    for (int i = 0; i < d->count; i++) filter(&d->sections[i],data,frames);
    if (!d->mix.measure) deepen(d,data,frames);
    level(d,data,frames);
    for (int i = 0; i < 2*frames; i++) stereo[i] = clip(data[i]);
}

void dsp_process(dsp_t *d, int16_t *stereo, const int32_t *mic, int frames)
{
    for (int n; frames > 0; frames -= n, stereo += 2*n) {
        n = frames < BLOCK ? frames : BLOCK;
        block(d,stereo,mic,n);
        if (mic) mic += 2*n;
    }
}

void dsp_output(dsp_t *d, int16_t *stereo, int frames)
{
    for (int side = 0; side < 2; side++) {
        float target = share(&d->mix,side), gain = d->open[side], step = 100.f/d->mix.rate;
        if (gain == 1 && target == 1) continue;
        for (int i = 0; i < frames; i++) {
            gain = target > gain ? fminf(1,gain+step) : fmaxf(target,gain-step);
            stereo[2*i+side] = (int16_t)lroundf(gain*stereo[2*i+side]);
        }
        d->open[side] = gain;
    }
    if (d->mix.output != TWO_WAY) return;
    const float g = d->split_g, damp = g + 1.41421356f;
    for (int side = 0; side < 2; side++) for (int i = 0; i < frames; i++) {
        float x = stereo[2*i+side];
        for (int pass = 0; pass < 2; pass++) {
            svf_t *s = &d->split[side][pass];
            float high = (x - damp*s->band - s->low) * d->split_a;
            float band = g*high + s->band, low = g*band + s->low;
            s->band = g*high + band;
            s->low = g*band + low;
            x = side ? high : low;
        }
        stereo[2*i+side] = clip(roundf(x));
    }
}
