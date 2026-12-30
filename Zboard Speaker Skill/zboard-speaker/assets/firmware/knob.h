// A rotary encoder with a push button on header J5. knob.c says how to wire it, references/firmware.md how to use it.
#pragma once
#include <stdbool.h>

void knob_init(void);
int knob_turned(void);  // clicks since the last time, clockwise is positive. Answers 20 times a second at most
bool knob_pushed(void); // true once for each push. Call it in every round of the main loop
