#pragma once
#include "dsp.h"
#include "esp_err.h"
#include <stddef.h>
#include <stdint.h>

#define BOARD_NAME "Zboard_01"
enum {
    KEY_POWER = 2, KEY_INPUT = 46, STEREO_SEL = 55, BAT_MODE_N = 56,
    LED_DATA = 57, FUSE_FAULT_N = 21, AMP_PDN = 53, USB_PRESENT = 25,
    AUDIO_SDA = 48, AUDIO_SCL = 49, PD_SDA = 12, PD_SCL = 13,
    AMP_DATA = 42, AMP_BCLK = 43, AMP_WS = 44,
    ADC_MCLK = 8, ADC_DATA = 9, ADC_WS = 10, ADC_BCLK = 11
};

typedef struct {
    char title[49], artist[49], album[49];
    int rate;
    uint32_t pos, dur;
    bool playing;
} track_t;

void audio_init(void);
bool audio_line_present(void);
bool audio_apply(const mix_t *mix, int volume);
void audio_feed(const uint8_t *data, uint32_t len);
bool audio_sweep_done(void);
bool audio_power(float *volts, float *amps);
void audio_lights(int level, input_t input, bool armed);

void usb_init(void);
bool usb_ready(void);
void usb_listen(bool on);
void usb_read(int16_t *stereo, int frames);
int usb_poll(void);
void usb_volume(int volume);

void classic_init(void);
track_t classic_poll(bool tick, int *remote_volume);
void classic_volume(int value);
void classic_key(uint8_t key);

void ble_init(void);
void ble_publish(const char *json, const char *patch);
void ble_poll(void);
bool ble_ready(void);
bool ble_connected(void);
void command(const char *line);
bool update_frame(const uint8_t *data, size_t len);
void update_abort(void);
bool update_active(void);
void update_arm(void);
bool update_armed(void);
void update_poll(void);
void standby(void);
