#pragma once
#include <math.h>

// The master volume is a share of the loudness: at 50% music sounds half as loud as at 100%,
// and at 25% a quarter. The ear needs 10 dB less for that each time.
//
// Levels are what the amplifier's volume register works in: half decibels up to TOP, its full
// output. 0 is silent, and 1% is level 7, or -66.5 dB.
enum { TOP = 140 };

static inline int volume_level(int percent)
{
    return percent <= 0 ? 0 : percent >= 100 ? TOP : TOP + (int)lroundf(66.4386f*log10f(percent/100.f));
}

static inline int volume_percent(int level)
{
    return level <= 0 ? 0 : level >= TOP ? 100 : (int)lroundf(100*powf(10,(level-TOP)/66.4386f));
}

// Half a decibel for each percent: the chimes' scale, and the master's before 0.8.
static inline int even_level(int percent) { return percent <= 0 ? 0 : TOP-100+percent; }

// The quieter music is, the less of its bass the ear hears. For every decibel the volume goes
// down, ISO 226 has the deepest bass fall .48 dB further behind. `strength` at 50 gives it that
// back, and at 100 twice as much. It never makes up more than the volume took away, so the bass
// can't get louder than it is at full volume.
#define BASS_MOST 24.f // dB
static inline float bass_boost(int percent, int strength)
{
    float down = (TOP-volume_level(percent > 1 ? percent : 1))*.5f;
    return fminf(BASS_MOST,down*.48f*strength/50);
}
