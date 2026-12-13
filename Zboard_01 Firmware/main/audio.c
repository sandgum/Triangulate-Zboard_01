#include "board.h"
#include <stdatomic.h>
#include <string.h>
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/i2s_std.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/stream_buffer.h"
#include "freertos/semphr.h"
#include "led_strip.h"

static i2c_master_dev_handle_t amp, ina;
static i2s_chan_handle_t tx, rx;
static led_strip_handle_t lights;
static StreamBufferHandle_t pcm;
static SemaphoreHandle_t lock;
static dsp_t dsp;
static atomic_bool accept_pcm, finished;
static bool line_present;
static int applied = -1;

static i2c_master_bus_handle_t bus(int id, int sda, int scl)
{
    i2c_master_bus_config_t cfg = {.i2c_port=id, .sda_io_num=sda, .scl_io_num=scl,
        .clk_source=I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt=7};
    i2c_master_bus_handle_t handle;
    ESP_ERROR_CHECK(i2c_new_master_bus(&cfg,&handle));
    return handle;
}

static i2c_master_dev_handle_t device(i2c_master_bus_handle_t bus, int address)
{
    i2c_device_config_t cfg = {.dev_addr_length=I2C_ADDR_BIT_LEN_7,
        .device_address=address,.scl_speed_hz=100000};
    i2c_master_dev_handle_t handle;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus,&cfg,&handle));
    return handle;
}

static bool tas(uint8_t address, uint8_t value)
{
    const uint8_t data[] = {address,value};
    return i2c_master_transmit(amp,data,2,40) == ESP_OK;
}

static bool read16(uint8_t reg, uint16_t *out)
{
    uint8_t data[2];
    if (i2c_master_transmit_receive(ina,&reg,1,data,2,40) != ESP_OK) return false;
    *out = (data[0]<<8) | data[1];
    return true;
}

bool audio_power(float *volts, float *amps)
{
    uint16_t v, i;
    if (!read16(2,&v) || !read16(1,&i)) return false;
    *volts = v * .00125f;
    *amps = (int16_t)i * .0000025f / .002f; // INA226 shunt voltage / R5
    return true;
}

bool audio_line_present(void) { return line_present; }
bool audio_sweep_done(void) { return finished; }

// The decoder cannot wait on I2S or I2C. Keep complete stereo frames together.
void audio_feed(const uint8_t *data, uint32_t len)
{
    if (accept_pcm && len % 4 == 0 && xStreamBufferSpacesAvailable(pcm) >= len)
        xStreamBufferSend(pcm,data,len,0);
}

static void render(void *arg)
{
    enum { N = 192 };
    static int32_t capture[N*2];
    static int16_t block[N*2];
    bool buffered = false;
    for (;;) {
        xSemaphoreTake(lock, portMAX_DELAY);
        if (!dsp.mix.active) {
            xSemaphoreGive(lock);
            buffered = false;
            vTaskDelay(pdMS_TO_TICKS(10));
            continue;
        }
        size_t bytes = 0;
        memset(block,0,sizeof block);
        if (dsp.mix.line && !dsp.mix.measure) {
            i2s_channel_read(rx,capture,sizeof capture,&bytes,20);
            for (int i=0; i<bytes/sizeof(int32_t); i++) block[i] = capture[i] >> 16;
            buffered = false;
        } else if (!dsp.mix.measure) {
            if (xStreamBufferBytesAvailable(pcm) >= 4*sizeof block) buffered = true;
            if (buffered) buffered = xStreamBufferReceive(pcm,block,sizeof block,0) == sizeof block;
        }
        dsp_process(&dsp,block,N);
        i2s_channel_write(tx,block,sizeof block,&bytes,30);
        if (dsp.mix.measure && dsp.sample >= dsp.mix.rate*SWEEP_SECONDS) finished = true;
        xSemaphoreGive(lock);
        // Let lower priority control work take the mutex between DMA transfers.
        vTaskDelay(1);
    }
}

static void shutdown(void)
{
    accept_pcm = false;
    if (dsp.mix.active) {
        tas(0x03,0x02);
        vTaskDelay(pdMS_TO_TICKS(10));
        if (dsp.mix.line) i2s_channel_disable(rx);
        i2s_channel_disable(tx);
    }
    gpio_set_level(AMP_PDN,0);
    dsp.mix.active = false;
    applied = -1;
}

bool audio_apply(const mix_t *mix, int volume)
{
    xSemaphoreTake(lock,portMAX_DELAY);
    bool restart = mix->active != dsp.mix.active || mix->line != dsp.mix.line ||
                   mix->rate != dsp.mix.rate;
    if (restart) shutdown();
    if (mix->active && restart) {
        i2s_std_clk_config_t clk = I2S_STD_CLK_DEFAULT_CONFIG(mix->rate);
        gpio_set_level(AMP_PDN,1);
        vTaskDelay(pdMS_TO_TICKS(10));
        if (i2s_channel_reconfig_std_clock(tx,&clk) != ESP_OK ||
            i2s_channel_enable(tx) != ESP_OK) goto error;
        dsp.mix.active = true;
        dsp.mix.line = mix->line;
        if (mix->line && i2s_channel_enable(rx) != ESP_OK) goto error;
        vTaskDelay(pdMS_TO_TICKS(10));
        // Hi-Z, then SAP_CTRL1 = Philips I2S / 16-bit (the power-on default is 24).
        if (!tas(0x03,0x02) || !tas(0x33,0x00)) goto error;
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    if (mix->active && applied != volume) {
        if (!tas(0x4c,volume ? 0x30 + 100-volume : 0xff)) goto error;
        applied = volume;
    }
    if (restart || mix->measure != dsp.mix.measure) {
        accept_pcm = false;
        xStreamBufferReset(pcm);
    }
    if (restart || memcmp(mix,&dsp.mix,sizeof *mix)) {
        dsp_setup(&dsp,mix);
        finished = false;
    }
    if (restart && mix->active && !tas(0x03,0x03)) goto error;
    accept_pcm = mix->active && !mix->line && !mix->measure;
    xSemaphoreGive(lock);
    return true;
error:
    shutdown();
    xSemaphoreGive(lock);
    ESP_LOGE("audio","I2S or TAS5825M setup failed, PDN asserted");
    return false;
}

void audio_lights(int level, bool line, bool armed)
{
    if (!lights) return;
    for (int i=0; i<4; i++)
        led_strip_set_pixel(lights,i,armed ? 30 : 0,armed ? 12 : line ? level : 0,armed ? 0 : level);
    led_strip_refresh(lights);
}

void audio_init(void)
{
    gpio_set_direction(AMP_PDN,GPIO_MODE_OUTPUT);
    gpio_set_level(AMP_PDN,0);
    i2c_master_bus_handle_t audio = bus(0,AUDIO_SDA,AUDIO_SCL);
    amp = device(audio,0x4c);
    ina = device(bus(1,PD_SDA,PD_SCL),0x40);
    // U3 AD and MD0 are grounded. Reset defaults select VINL1/R1 and slave I2S.
    line_present = i2c_master_probe(audio,0x4a,40) == ESP_OK;
    i2s_chan_config_t out = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0,I2S_ROLE_MASTER);
    out.auto_clear = true;
    i2s_std_config_t playback = {
        .clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(48000),
        .slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT,I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.mclk=-1,.bclk=AMP_BCLK,.ws=AMP_WS,.dout=AMP_DATA,.din=-1}
    };
    ESP_ERROR_CHECK(i2s_new_channel(&out,&tx,NULL));
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(tx,&playback));
    i2s_chan_config_t in = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1,I2S_ROLE_MASTER);
    i2s_std_config_t record = {
        .clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(48000),
        .slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT,I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.mclk=ADC_MCLK,.bclk=ADC_BCLK,.ws=ADC_WS,.dout=-1,.din=ADC_DATA}
    };
    ESP_ERROR_CHECK(i2s_new_channel(&in,NULL,&rx));
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(rx,&record));
    led_strip_config_t strip = {.strip_gpio_num=LED_DATA,.max_leds=4,
        .led_model=LED_MODEL_WS2812,.color_component_format=LED_STRIP_COLOR_COMPONENT_FMT_GRB};
    led_strip_rmt_config_t rmt = {.resolution_hz=10000000};
    ESP_ERROR_CHECK_WITHOUT_ABORT(led_strip_new_rmt_device(&strip,&rmt,&lights));
    lock = xSemaphoreCreateMutex();
    pcm = xStreamBufferCreate(32768,1);
    assert(lock && pcm);
    BaseType_t result = xTaskCreate(render,"render",6144,NULL,8,NULL);
    ESP_ERROR_CHECK(result == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
