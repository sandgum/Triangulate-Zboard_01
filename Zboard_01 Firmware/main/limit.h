#pragma once
#include <stdbool.h>
#include <stdint.h>

// Keeps the board from drawing more than its power supply and U5, the eFuse, allow. When the
// current passes the limit, the amplifier's volume register comes down at once, before U5 acts.
// U5 waits 5 to 14 ms (C40) before it steps in, and the register takes effect in about one.
//
// The register works in the levels of volume.h, half decibels up to TOP. The ceiling is the highest
// value it may hold. Below the ceiling nothing changes.

enum { FUSE_STEPS = 4 };
// U5's limit in amps for each setting: bit 0 turns on Q1, bit 1 Q2 (R14 to R16, 3334/R).
extern const float fuse_steps[FUSE_STEPS];
// The highest setting that stays within the contract. Without one, the lowest.
int fuse_step(float contract);
// What the board may draw: under what U5 lets through at the low end of its tolerance, and
// never more than the contract.
float fuse_safe(int step, float contract);

enum { SLOT_MS = 500, SLOTS = 20, MEAN_SLOTS = 10 }; // a peak over 10 seconds, a mean over 5
typedef struct {
    float peak[SLOTS], sum[SLOTS];
    unsigned count[SLOTS], slot;
} meter_t;
void meter_sample(meter_t *m, uint32_t ms, float amps);
float meter_peak(const meter_t *m);
float meter_mean(const meter_t *m);

typedef struct {
    float most;             // amps, or 0 for no limit yet
    int ceiling;
    float before;           // the last reading
    uint32_t cut_us, eased_us; // when it last came down and went up, in microseconds
    float since;            // the highest current since it came down, falling slowly
    bool cut;
    unsigned cuts;          // how often it came down, for testing
    int from;               // what the register really held before the last cut
    int over;               // see limit_over()
} limit_t;
void limit_init(limit_t *l);
void limit_set(limit_t *l, float most);
// Takes every current reading. `level` is what the register would hold without the limit.
// Returns the ceiling.
int limit_sample(limit_t *l, uint32_t us, float amps, int level);
// By how much the music has been too loud since the last call, in half decibels, or 0. It is what
// the current would have been without the ceiling. A single reading is never enough for it.
int limit_over(limit_t *l);
