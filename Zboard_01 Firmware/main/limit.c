#include "limit.h"
#include "volume.h"
#include <math.h>
#include <string.h>

#define IDLE .1f        // amps the board draws with the amplifier on but silent
#define FUSE_LOW .89f   // U5's limit can be this much of its nominal value
#define SPARE .95f      // and the board stays this far under that
#define AHEAD 1.f       // readings to look ahead along a rising current
#define EXTRA 4         // half decibels more than needed when it comes down
#define DEEPEST 16      // half decibels in a single step
#define SETTLE 900      // microseconds until a cut shows up in the current
#define HOLD 1500000    // microseconds before it goes back up: longer than a slow beat
#define EASE 250000     // and between steps on the way
#define ROOM .9f        // the share of the limit that music may reach after a step up
#define MARGIN 1        // half decibels more than the music was over by

const float fuse_steps[FUSE_STEPS] = {1.509f,3.017f,3.481f,4.990f};

int fuse_step(float contract)
{
    int step = 0;
    // R14 and R15 make 3 A nominally 3.02, so allow for that.
    for (int i=1; i<FUSE_STEPS; i++) if (fuse_steps[i] <= contract*1.01f) step = i;
    return step;
}

float fuse_safe(int step, float contract)
{
    float most = fuse_steps[step]*FUSE_LOW;
    if (contract > 0 && contract < most) most = contract;
    return most*SPARE;
}

void meter_sample(meter_t *m, uint32_t ms, float amps)
{
    unsigned slot = ms/SLOT_MS;
    if (slot-m->slot > SLOTS) memset(m,0,sizeof *m), m->slot = slot;
    while (m->slot != slot) {
        int next = ++m->slot%SLOTS;
        m->peak[next] = m->sum[next] = 0;
        m->count[next] = 0;
    }
    int now = slot%SLOTS;
    if (amps > m->peak[now]) m->peak[now] = amps;
    m->sum[now] += amps;
    m->count[now]++;
}

float meter_peak(const meter_t *m)
{
    float peak = 0;
    for (int i=0; i<SLOTS; i++) peak = fmaxf(peak,m->peak[i]);
    return peak;
}

float meter_mean(const meter_t *m)
{
    float sum = 0;
    unsigned count = 0;
    for (int i=0; i<MEAN_SLOTS; i++) {
        int at = (m->slot-i)%SLOTS;
        sum += m->sum[at];
        count += m->count[at];
    }
    return count ? sum/count : 0;
}

void limit_init(limit_t *l) { *l = (limit_t){.ceiling=TOP}; }

void limit_set(limit_t *l, float most)
{
    if (most == l->most) return;
    // A cut for the old limit is wrong for the new one. Start over from the same margin.
    if (l->most > 0 && l->ceiling < TOP) {
        l->ceiling += (int)lroundf(20*log10f(most/l->most));
        l->ceiling = l->ceiling < 0 ? 0 : l->ceiling > TOP ? TOP : l->ceiling;
    }
    l->most = most;
}

// Half decibels between two currents. Current follows power, so twice the current is 3 dB.
static float half_dbs(float amps, float target)
{
    return 20*log10f(fmaxf(amps-IDLE,.01f)/fmaxf(target-IDLE,.01f));
}

static void weigh(limit_t *l, uint32_t us, float amps, int level, int now)
{
    if (!l->cut || l->ceiling >= TOP) {
        l->from = now;
        if (amps <= l->most) return;
    } else {
        uint32_t since = us-l->cut_us;
        // Until the cut shows up, the current is still that of the register before it. Then it is on
        // its way down and fills the capacitors again, which says nothing about the music.
        if (since >= SETTLE && since < 10*SETTLE) return;
        if (since >= SETTLE) l->from = now;
    }
    int over = level-l->from+(int)ceilf(half_dbs(amps,l->most));
    if (over > 0 && over+MARGIN > l->over) l->over = over+MARGIN;
}

int limit_over(limit_t *l)
{
    int over = l->over;
    l->over = 0;
    return over;
}

int limit_sample(limit_t *l, uint32_t us, float amps, int level)
{
    float rise = fmaxf(0,amps-l->before), sure = fminf(amps,l->before);
    l->before = amps;
    if (l->most <= 0 || level <= 0) return l->ceiling; // a silent amplifier is not the reason
    int now = level < l->ceiling ? level : l->ceiling;
    weigh(l,us,sure,level,now);
    if (amps > l->since) l->since = amps;
    if (amps > l->most) {
        if (!l->cut || us-l->cut_us >= SETTLE) {
            int down = (int)ceilf(half_dbs(amps+AHEAD*rise,l->most))+EXTRA;
            l->ceiling = now - (down > DEEPEST ? DEEPEST : down);
            if (l->ceiling < 0) l->ceiling = 0;
            l->cut = true;
            l->cut_us = us;
            l->since = 0;
            l->cuts++;
        }
        return l->ceiling;
    }
    if (l->ceiling >= TOP) return l->ceiling;
    // The last of the overload still shows up just after a cut.
    if (us-l->cut_us < 10*SETTLE) l->since = amps;
    if (us-l->cut_us < HOLD || us-l->eased_us < EASE) return l->ceiling;
    l->eased_us = us;
    l->cut_us = us-HOLD; // so that the clock cannot come round to it
    float next = IDLE + (l->since-IDLE)*powf(10,(l->ceiling+1-now)/20.f);
    if (next < ROOM*l->most) l->ceiling++;
    l->since = IDLE + (l->since-IDLE)*.9f; // forgets a loud passage over a few seconds
    return l->ceiling;
}
