#include "power.h"
#include "board.h"
#include "limit.h"
#include "volume.h"
#include <math.h>
#include <stdatomic.h>
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define SHUNT .002f    // R5, in ohms
#define SHUNT_BIT 2.5e-6f
#define BUS_BIT 1.25e-3f
enum { SHUNT_V = 1, BUS_V = 2, MASK = 6, ALERT = 7 }; // U6's registers

static i2c_master_dev_handle_t ina, husb;
static TaskHandle_t task;
static void (*turn)(int);
static atomic_int played; // the register, and the music's own level above it by LEVELS
enum { LEVELS = 256 };
static int fits = TOP; // under guard
static power_t now = {.ceiling=100};
static portMUX_TYPE guard = portMUX_INITIALIZER_UNLOCKED;

static bool read16(uint8_t reg, uint16_t *out)
{
    uint8_t data[2];
    if (i2c_master_transmit_receive(ina,&reg,1,data,2,20) != ESP_OK) return false;
    *out = (data[0]<<8) | data[1];
    return true;
}

static bool write16(uint8_t reg, uint16_t value)
{
    const uint8_t data[] = {reg,value>>8,value};
    return i2c_master_transmit(ina,data,sizeof data,20) == ESP_OK;
}

// U4 keeps the contract it made with the power supply in two registers. The first names the
// supply's offer that it took, the second the current it asked for. Its datasheet leaves its
// registers out. These come from github.com/Pythonic-Rainbow/HUSB238A, written from Hynetek's
// register document.
//
// But with R22 fitted U4 only answers here: it waits at 5 V for someone to choose a voltage, and U5
// keeps the ESP32 off below 7.9 V. So R22 stays off the board. U4 then starts in the mode without
// I2C and asks by itself, with R25 for the voltage and R26 for the current. It takes a voltage only
// from a supply that offers at least that current, so the voltage on U6 is as good as reading the
// contract:
//   R25 and R26 10k, as drawn: 15 V, and 2.25 A or 2.5 A, since 10k lies between the two.
//   R25 19.1k and R26 21k: 20 V at 3 A. A weaker supply gives 15 V, which counts as above.
//
// Returns whether the answer can be trusted. `simple` is for the mode without I2C.
static const struct { float volts, amps; } simple_offers[] = {{15,2.25f},{20,3}};
#define NEAR .12f // U6 sees the contract's voltage less what the cable loses. Offers are 20% apart or more.
static bool contract(float measured, float *volts, float *amps, bool *simple)
{
    static const float fixed[] = {0,5,9,12,15,20,0,0,0,0,28,36,48};
    uint8_t reg = 0x67, got[2];
    *volts = *amps = 0;
    *simple = false;
    // The battery setting switches U4 off. It may still answer, so its word counts for nothing.
    if (!gpio_get_level(BAT_MODE_N)) return false;
    if (i2c_master_transmit_receive(husb,&reg,1,got,2,20) != ESP_OK) {
        for (int i=0; i<sizeof simple_offers/sizeof *simple_offers; i++) {
            if (fabsf(measured-simple_offers[i].volts) > NEAR*simple_offers[i].volts) continue;
            *volts = simple_offers[i].volts;
            *amps = simple_offers[i].amps;
            return *simple = true;
        }
        return false;
    }
    int taken = got[0]>>4, code = got[1];
    if (taken < sizeof fixed/sizeof *fixed && fixed[taken]) {
        *volts = fixed[taken];
        // 20 mA a step up to 3 A, then 40. The library starts the larger steps from 0.5 A as well,
        // but then the first of them would be 5.5 A.
        *amps = code <= 0x7d ? .5f+code*.02f : 3+(code-0x7d)*.04f;
        // Never more than the supply offered at that voltage.
        reg = taken <= 5 ? 0x69+taken : 0x65+taken;
        uint8_t offer;
        if (i2c_master_transmit_receive(husb,&reg,1,&offer,1,20) != ESP_OK || !(offer & 0x80))
            *volts = *amps = 0;
        else *amps = fminf(*amps,(offer & 0x7f)*.1f);
        if (fabsf(measured-*volts) > NEAR**volts) {
            *volts = *amps = 0;
            return false;
        }
    }
    return true;
}

static void IRAM_ATTR overload(void *arg)
{
    BaseType_t woken = pdFALSE;
    vTaskNotifyGiveFromISR(task,&woken);
    portYIELD_FROM_ISR(woken);
}

static i2c_master_dev_handle_t device(i2c_master_bus_handle_t bus, int address, int speed)
{
    i2c_device_config_t cfg = {.dev_addr_length=I2C_ADDR_BIT_LEN_7,
        .device_address=address,.scl_speed_hz=speed};
    i2c_master_dev_handle_t handle;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus,&cfg,&handle));
    return handle;
}

// Runs in the task, because interrupts go to the core that asks for them.
static void begin(void)
{
    task = xTaskGetCurrentTaskHandle();
    i2c_master_bus_config_t cfg = {.i2c_port=1,.sda_io_num=PD_SDA,.scl_io_num=PD_SCL,
        .clk_source=I2C_CLK_SRC_DEFAULT,.glitch_ignore_cnt=7,.flags.enable_internal_pullup=true};
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&cfg,&bus));
    ina = device(bus,0x40,200000); // as fast as R25 and R26 allow with some margin, up to 21k
    husb = device(bus,0x42,100000);
    // The driver would write a line about every read that U4 doesn't answer, and hold up the task.
    esp_log_level_set("i2c.master",ESP_LOG_NONE);
    ESP_ERROR_CHECK(gpio_config(&(gpio_config_t){.mode=GPIO_MODE_INPUT,.intr_type=GPIO_INTR_NEGEDGE,
        .pin_bit_mask=1ULL<<CURR_ALERT}));
    esp_err_t installed = gpio_install_isr_service(0);
    ESP_ERROR_CHECK(installed == ESP_ERR_INVALID_STATE ? ESP_OK : installed);
    ESP_ERROR_CHECK(gpio_isr_handler_add(CURR_ALERT,overload,NULL));
}

static void watch(void *arg)
{
    begin();
    static limit_t limit;
    static meter_t meter;
    limit_init(&limit);
    int step = 0, sent = TOP, missed = 0, silent = 0;
    float supply = 0, offered = 0, most = fuse_safe(0,0);
    uint32_t looked = 0, told = 0, wait = 0;
    uint16_t raw = 0, bus = 0;
    bool again = false;
    for (;;) {
        // An overload is read a second time at once, before the cut shows up. That one counts for the
        // speakers' levels. In standby there is nothing to turn down.
        ulTaskNotifyTake(pdTRUE,again ? 0 : pdMS_TO_TICKS(played%LEVELS ? 1 : 10));
        int both = played, level = both%LEVELS, music = both/LEVELS;
        uint32_t us = esp_timer_get_time();
        bool ok = read16(SHUNT_V,&raw);
        missed = ok ? 0 : missed+1;
        if (ok) {
            float amps = fmaxf(0,(int16_t)raw*SHUNT_BIT/SHUNT);
            limit_set(&limit,most);
            int ceiling = limit_sample(&limit,us,amps,level);
            if (ceiling != sent) turn(sent = ceiling);
            again = !again && level && amps > most;
            int over = limit_over(&limit);
            if (over && music) {
                int fit = music > over ? music-over : 0;
                taskENTER_CRITICAL(&guard);
                if (fit < fits) fits = fit;
                taskEXIT_CRITICAL(&guard);
            }
            meter_sample(&meter,esp_timer_get_time()/1000,amps);
        }
        if (us-told < 100000) continue;
        told = us;
        read16(BUS_V,&bus);
        bool fresh = us-looked >= wait;
        float volts = 0, amps = 0;
        if (fresh) {
            // The supply can change its mind at any time, say when something else is plugged
            // into it. If the contract can't be read three times in a row, U5 goes back to its
            // lowest limit.
            looked = us;
            bool simple;
            if (contract(bus*BUS_BIT,&volts,&amps,&simple)) silent = 0;
            else if (++silent < 3 && gpio_get_level(BAT_MODE_N)) volts = supply, amps = offered;
            supply = volts;
            wait = silent < 3 ? 500000 : 5000000;
            // In the simple mode a contract of 2.25 A lies between two of U5's steps. U5 takes the
            // upper one, 3 A, and the limiter keeps the board within the contract.
            if (amps == simple_offers[0].amps && volts == simple_offers[0].volts) simple = true; // kept from before
            int next = simple ? 1 : fuse_step(amps);
            float room = fuse_safe(next,amps);
            if (next != step || amps != offered) {
                // Down: the limiter first. Up: U5 first.
                if (room < most) limit_set(&limit,room);
                gpio_set_level(ILIM_1A5,next & 1);
                gpio_set_level(ILIM_2A0,next>>1 & 1);
                most = room;
                step = next;
                offered = amps;
                ESP_LOGI("power","%.0f V %.2f A, U5 %.2f A, limiter %.2f A",volts,amps,fuse_steps[step],most);
            }
            // Written again each time, in case U6 lost its settings to a dip in its supply.
            write16(0,0x4007); // 140 us for each reading, shunt and bus in turn
            write16(MASK,0x8000); // the alert pin follows the shunt voltage
            write16(ALERT,most*SHUNT/SHUNT_BIT);
        }
        taskENTER_CRITICAL(&guard);
        now.ok = missed < 50;
        now.volts = bus*BUS_BIT;
        now.amps = meter_mean(&meter);
        now.peak = meter_peak(&meter);
        if (fresh) {
            now.offer_volts = volts;
            now.offer_amps = amps;
        }
        now.fuse = fuse_steps[step];
        now.most = most;
        now.ceiling = limit.ceiling;
        now.cuts = limit.cuts;
        taskEXIT_CRITICAL(&guard);
    }
}

void power_level(int level, int music) { played = level+LEVELS*music; }

int power_fits(void)
{
    taskENTER_CRITICAL(&guard);
    int fit = fits;
    fits = TOP;
    taskEXIT_CRITICAL(&guard);
    return fit;
}

power_t power_read(void)
{
    taskENTER_CRITICAL(&guard);
    power_t copy = now;
    taskEXIT_CRITICAL(&guard);
    return copy;
}

void power_init(void (*turn_down)(int ceiling))
{
    turn = turn_down;
    // R18 and R19 hold both switches off until now, so U5 starts at its lowest limit.
    gpio_set_level(ILIM_1A5,0);
    gpio_set_level(ILIM_2A0,0);
    ESP_ERROR_CHECK(gpio_config(&(gpio_config_t){.mode=GPIO_MODE_OUTPUT,
        .pin_bit_mask=(1ULL<<ILIM_1A5)|(1ULL<<ILIM_2A0)}));
    // Beside the sound and above it, because it only ever works for a moment. On the other core the
    // radio held it up for as long as 5 ms, which is all the time that U5 allows.
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(watch,"power",4096,NULL,20,NULL,1) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
