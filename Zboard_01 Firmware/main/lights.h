#pragma once
#include "dsp.h"
#include <stdbool.h>
#include <stdint.h>

enum { LEDS = 4 }; // D4 to D7, left to right with the buttons facing you

// What the lights should be showing. They work out the animations themselves.
typedef struct {
    bool on, armed, linked, playing; // linked and playing are about Bluetooth
    input_t input;
    int level, volume;
} scene_t;

typedef struct { float lag, value; } ease_t;
typedef struct {
    scene_t scene;
    bool started, playing, again;
    uint32_t now;
    ease_t colour[3], glow, amber, dim;
    float power[LEDS], from[LEDS];
    float switched, joined, beat, doubt, breath; // ms since each began
    float spot; // where the volume sweep is, in LEDs
    int way;    // and where it is heading: 1 right, -1 left, 0 done
    int carry[LEDS][3];
} lights_t;

// Call every few milliseconds. Brightness between two LED steps is made by
// alternating them, so slow fades need a steady stream of frames.
void lights_frame(lights_t *l, const scene_t *s, uint32_t now, uint8_t out[LEDS][3]);
