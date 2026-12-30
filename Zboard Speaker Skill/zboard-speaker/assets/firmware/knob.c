// A rotary encoder with a push button: for the volume, or anything else that goes in steps.
//
//     Encoder              Header J5
//     A                    pin 23, GPIO33
//     B                    pin 24, GPIO34
//     push button          pin 21, GPIO35
//     C, and the push button's other pin   GND, pin 30
//
// A bare encoder (EC11 and the like) needs nothing else, because the chip's own resistors pull the pins up.
// A module with a "+" pin gets 3.3 V there (pin 29), never 5 V. If it turns the wrong way, swap A and B.
#include "knob.h"
#include "driver/gpio.h"
#include "driver/pulse_cnt.h"
#include "esp_err.h"
#include "esp_timer.h"

enum {
    KNOB_A = 33, KNOB_B = 34, KNOB_PUSH = 35,
    EDGES = 4,     // for one click. 2 for an encoder that has twice as many clicks as pulses in a turn
    RANGE = 32000, // the counter starts at 0 again when it gets here, in both directions
};

static pcnt_unit_handle_t counter;

void knob_init(void)
{
    ESP_ERROR_CHECK(gpio_config(&(gpio_config_t){.mode=GPIO_MODE_INPUT,.pull_up_en=GPIO_PULLUP_ENABLE,
        .pin_bit_mask=1ULL<<KNOB_A | 1ULL<<KNOB_B | 1ULL<<KNOB_PUSH}));
    // The chip counts by itself, without interrupts. Those would get in the way of the current limiter.
    ESP_ERROR_CHECK(pcnt_new_unit(&(pcnt_unit_config_t){.low_limit=-RANGE,.high_limit=RANGE},&counter));
    ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(counter,&(pcnt_glitch_filter_config_t){.max_glitch_ns=1000}));
    // Each contact counts in the direction that the other one says. One that bounces goes up and down again.
    for (int i=0; i<2; i++) {
        pcnt_channel_handle_t contact;
        ESP_ERROR_CHECK(pcnt_new_channel(counter,
            &(pcnt_chan_config_t){.edge_gpio_num=i ? KNOB_B : KNOB_A,.level_gpio_num=i ? KNOB_A : KNOB_B},&contact));
        ESP_ERROR_CHECK(pcnt_channel_set_edge_action(contact,
            i ? PCNT_CHANNEL_EDGE_ACTION_INCREASE : PCNT_CHANNEL_EDGE_ACTION_DECREASE,
            i ? PCNT_CHANNEL_EDGE_ACTION_DECREASE : PCNT_CHANNEL_EDGE_ACTION_INCREASE));
        ESP_ERROR_CHECK(pcnt_channel_set_level_action(contact,
            PCNT_CHANNEL_LEVEL_ACTION_KEEP,PCNT_CHANNEL_LEVEL_ACTION_INVERSE));
    }
    ESP_ERROR_CHECK(pcnt_unit_enable(counter));
    ESP_ERROR_CHECK(pcnt_unit_clear_count(counter));
    ESP_ERROR_CHECK(pcnt_unit_start(counter));
}

int knob_turned(void)
{
    static int seen;
    static int64_t told;
    int64_t now = esp_timer_get_time();
    int count;
    if (now-told < 50000 || pcnt_unit_get_count(counter,&count) != ESP_OK) return 0;
    int moved = (count-seen)%RANGE; // and not a jump when the counter starts again
    if (moved > RANGE/2) moved -= RANGE;
    if (moved < -RANGE/2) moved += RANGE;
    // One edge short of a click is enough: many encoders come to rest right on the last one.
    int clicks = (moved+(moved < 0 ? -EDGES/4 : EDGES/4))/EDGES;
    if (!clicks) return 0;
    seen = (seen+clicks*EDGES)%RANGE;
    told = now;
    return clicks;
}

bool knob_pushed(void)
{
    static int steady;
    static bool down;
    bool now = !gpio_get_level(KNOB_PUSH);
    steady = now == down ? 0 : steady+1;
    if (steady < 5) return false; // 25 ms without bouncing
    steady = 0;
    down = now;
    return down;
}
