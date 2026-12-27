#pragma once
#include "dsp.h"
#include "lights.h"
#include "esp_err.h"
#include <stddef.h>
#include <stdint.h>

#define BOARD_NAME "Zboard_01"                 // over classic Bluetooth, for music, and in the app
#define CONTROL_NAME BOARD_NAME " App-Control" // over Bluetooth LE
enum {
    KEY_POWER = 2, KEY_INPUT = 46, STEREO_SEL = 55, BAT_MODE_N = 56,
    LED_DATA = 57, FUSE_FAULT_N = 21, AMP_PDN = 53, USB_PRESENT = 25,
    AUDIO_SDA = 48, AUDIO_SCL = 49, PD_SDA = 12, PD_SCL = 13,
    ILIM_1A5 = 22, ILIM_2A0 = 23, CURR_ALERT = 24, // U5's limit up by 1.5 A and 2 A, and U6's alert
    AMP_DATA = 42, AMP_BCLK = 43, AMP_WS = 44,
    ADC_MCLK = 8, ADC_DATA = 9, ADC_WS = 10, ADC_BCLK = 11
};

typedef struct {
    char title[49], artist[49], album[49];
    int rate;
    uint32_t pos, dur;
    bool playing, linked;
} track_t;

void audio_init(void);
bool audio_line_present(void);
bool audio_apply(const mix_t *mix, int volume, int chimes); // levels, as in volume.h
bool audio_failed(void); // the amplifier stopped taking its volume
void audio_feed(const uint8_t *data, uint32_t len);
bool audio_sweep_done(void);
void audio_lights(const scene_t *next);
void audio_chime(int chime);
// Fades the music out and plays the power-off sound. Then the amplifier can go off.
void audio_leave(bool leaving);
bool audio_left(void);
// The sound task's work since the last call, in percent of the time it has.
typedef struct { unsigned sum, hops, peak, gaps; } load_t;
load_t audio_load(void);

void usb_init(void);
bool usb_ready(void);
void usb_listen(bool on);
void usb_play(int16_t *stereo, int frames); // the ROM already has a usb_read
int usb_poll(void);
void usb_volume(int volume);

void classic_init(void);
track_t classic_poll(bool tick, int *remote_volume);
void classic_volume(int value);
void classic_key(uint8_t key);
enum { ADDRESS = 6, NAME = 25 };
bool classic_peer(uint8_t address[ADDRESS], char name[NAME]); // who plays, if anyone
void classic_join(const uint8_t address[ADDRESS]); // calls a phone that has been paired
void classic_address(uint8_t own[ADDRESS]);

void ble_init(void);
void ble_publish(const char *json, const char *patch);
void ble_poll(void);
bool ble_ready(void);
bool ble_connected(void);
void command(const char *line);
bool update_frame(const uint8_t *data, size_t len);
void update_connected(void);
bool update_nonce(char hex[33]);
bool update_trusts(void); // this build installs signed releases by itself
void update_abort(void);
bool update_active(void);
void update_arm(void);
bool update_armed(void);
void update_poll(void);
// An update stops the sound. It comes back if the update stops half way, or after the restart.
void update_begins(void);
void update_ends(bool restarting);
