// For protocol.c, and for a project's own checks in tests/custom.c.
#pragma once
#include "desktop.h"
#include "cJSON.h"

extern int checks, faults;
#define OK(good, why) do { checks++; if (!(good)) { faults++; puts("FAIL  " why); } } while (0)
#define SAY(good, ...) do { checks++; if (!(good)) { faults++; printf("FAIL  "); printf(__VA_ARGS__); puts(""); } } while (0)

void run(int ms);                    // lets the board run for that long
cJSON *tell(const char *text);       // sends a line as the app does, and returns the state after it
cJSON *now_state(void);              // the full state, as the board answers when it is asked
cJSON *heard(int ms);                // lets the board run, and returns what it told the app without being asked
cJSON *key(const char *name);        // one key of the last state
double num(const char *name);        // the same, as a number
bool yes(const char *name), no(const char *name), text(const char *name, const char *want);
bool list(const char *name, int n, const int *want);
cJSON *control(const char *id);      // one custom control of the last state
cJSON *value_of(const char *id);     // and only its value
void custom(void);
