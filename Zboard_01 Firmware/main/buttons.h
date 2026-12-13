#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef enum { NONE, POWER, LOUDER, TOGGLE, INPUT, QUIETER, ARM_UPDATE } action_t;
typedef struct {
    bool raw, down, held;
    uint32_t changed, since;
} key_t;
typedef struct {
    key_t plus, minus;
    bool waiting, chord, armed;
    uint32_t released, together;
} buttons_t;

action_t buttons_sample(buttons_t *b, uint32_t now, bool plus, bool minus);
