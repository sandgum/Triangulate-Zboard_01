#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "nvs.h"

// Joins up the two ways a phone reaches the board: Z_UI over Bluetooth LE, and its music over
// classic Bluetooth. A phone hides its real address from the first, so nothing here can tell on
// its own that both are the same phone. Z_UI therefore sends a number that it made up once, and
// the address of the speaker its phone is playing through. When that is this board, the phone
// that plays must be the one Z_UI is on, and the board remembers the pair. From then on it can
// call that phone as soon as its Z_UI connects.
void phones_init(nvs_handle_t store);
// `speaker` is where the phone plays, or NULL if that is not over Bluetooth.
void phones_hello(uint32_t app, const uint8_t *speaker);
void phones_gone(void);           // Z_UI has disconnected
void phones_call(void);           // the user asks for the music to be connected
bool phones_poll(bool wanted);    // wanted: the board is on and plays Bluetooth. True after a change.
// "this" or "other" says whose music is connected. Without any: "joining" while the board calls
// this phone, "off" if it could, and "pair" if they have never met.
const char *phones_state(void);
const char *phones_name(void);    // of the phone that is connected, or ""
