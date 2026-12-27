#pragma once
#include <stdbool.h>

// Where the board's power comes from and how much of it there is.
typedef struct {
    bool ok;             // U6, the current sensor, answers
    float volts, amps, peak; // now, the mean over 5 seconds and the highest in the last 10
    float offer_volts, offer_amps; // the USB-C contract, or 0 without one
    float fuse, most;    // U5's limit, and the current at which the limiter turns the sound down
    int ceiling;         // the highest level the limiter allows now, TOP if it leaves it alone
    unsigned cuts;       // how often it has stepped in
} power_t;

// `turn_down` is called from the power task, within a millisecond of an overload and again as
// it passes, with the highest level the amplifier may have, as in volume.h.
void power_init(void (*turn_down)(int ceiling));
// What the amplifier has, or would have without the limiter, and what the music's own level is.
void power_level(int level, int music);
// The highest level at which the music since the last call would have stayed within the limit, or
// TOP if it did.
int power_fits(void);
power_t power_read(void);
