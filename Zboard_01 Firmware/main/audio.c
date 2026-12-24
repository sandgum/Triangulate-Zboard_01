#include "board.h"
#include <stdatomic.h>
#include <string.h>
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/i2s_std.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/stream_buffer.h"
#include "freertos/semphr.h"
#include "led_strip.h"

static i2c_master_dev_handle_t amp, ina, adc;
static i2s_chan_handle_t tx, rx;
static led_strip_handle_t lights;
static StreamBufferHandle_t pcm;
static SemaphoreHandle_t lock;
#ifdef STEM_DELAYED
#include "esp_heap_caps.h"
static dsp_t *dsp;
#else
static dsp_t default_dsp;
static dsp_t *const dsp = &default_dsp;
#endif
static atomic_bool accept_pcm, finished;
static bool line_present, capturing;
static int input_gain = -1;
enum { N = 128 };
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

// Both I2S peripherals derive 256*Fs MCLK from the same source. Reconfigure
// capture on SBC rate changes so the singer and playback never drift apart.
static bool capture_config(const mix_t *mix)
{
    bool needed = mix->active && !mix->measure && (mix->input == LINE || mix->mic);
    if (!needed && capturing) {
        if (i2s_channel_disable(rx) != ESP_OK) return false;
        capturing = false;
    }
    if (!needed) return true;
    if (!adc) return false;
    int gain = mix->input == LINE ? 0 : mic_pga(mix->mic);
    if (input_gain != gain) {
        // PCM1862 page 0, channel 1 left and right gain, 7.1 fixed point.
        uint8_t data[] = {0x01, gain, gain};
        input_gain = -1;
        if (i2c_master_transmit(adc,data,sizeof data,40) != ESP_OK) return false;
        input_gain = gain;
    }
    if (!capturing) {
        i2s_std_clk_config_t clk = I2S_STD_CLK_DEFAULT_CONFIG(mix->rate);
        if (i2s_channel_reconfig_std_clock(rx,&clk) != ESP_OK ||
            i2s_channel_enable(rx) != ESP_OK) return false;
        capturing = true;
    }
    return true;
}

static void render(void *arg)
{
    static int32_t capture[N*2];
    static int16_t block[N*2];
    bool buffered = false;
    unsigned frames = 0, compute_us = 0, peak_us = 0, late = 0;
    for (;;) {
        xSemaphoreTake(lock, portMAX_DELAY);
        if (!dsp->mix.active) {
            xSemaphoreGive(lock);
            buffered = false;
            vTaskDelay(pdMS_TO_TICKS(10));
            continue;
        }
        size_t bytes = 0;
        memset(block,0,sizeof block);
        if (capturing) {
            memset(capture,0,sizeof capture);
            i2s_channel_read(rx,capture,sizeof capture,&bytes,20);
        }
        if (dsp->mix.input == LINE && !dsp->mix.measure) {
            for (int i=0; i<bytes/sizeof(int32_t); i++) block[i] = capture[i] >> 16;
            buffered = false;
        } else if (dsp->mix.input == USB && !dsp->mix.measure) {
            usb_read(block,N);
            buffered = false;
        } else if (!dsp->mix.measure) {
            if (xStreamBufferBytesAvailable(pcm) >= 4*sizeof block) buffered = true;
            if (buffered) buffered = xStreamBufferReceive(pcm,block,sizeof block,0) == sizeof block;
        }
        int64_t start = esp_timer_get_time();
        dsp_process(dsp,block,capturing && dsp->mix.input != LINE ? capture : NULL,N);
        compute_us += (unsigned)(esp_timer_get_time()-start);
        if (i2s_channel_write(tx,block,sizeof block,&bytes,30)!=ESP_OK || bytes!=sizeof block)
            late++;
        frames += N;
        if (frames % HOP == 0) {
            if (compute_us > peak_us) peak_us=compute_us;
            if (compute_us > HOP*1000000U/dsp->mix.rate) late++;
            compute_us=0;
            if (frames >= dsp->mix.rate*5) {
                ESP_LOGI("audio","DSP peak %u us per %u frames, budget %u us, overruns %u",
                         peak_us,(unsigned)HOP,HOP*1000000U/dsp->mix.rate,late);
                frames=peak_us=late=0;
            }
        }
        if (dsp->mix.measure && dsp->sample >= dsp->mix.rate*SWEEP_SECONDS) finished = true;
        xSemaphoreGive(lock);
        // Let lower priority control work take the mutex between DMA transfers.
        if (frames % HOP == 0) vTaskDelay(1);
    }
}

static void shutdown(void)
{
    accept_pcm = false;
    usb_listen(false);
    if (dsp->mix.active) {
        tas(0x03,0x02);
        vTaskDelay(pdMS_TO_TICKS(10));
        if (capturing) {
            i2s_channel_disable(rx);
            capturing=false;
        }
        i2s_channel_disable(tx);
    }
    gpio_set_level(AMP_PDN,0);
    dsp->mix.active = false;
    applied = -1;
}

bool audio_apply(const mix_t *mix, int volume)
{
    xSemaphoreTake(lock,portMAX_DELAY);
    bool restart = mix->active != dsp->mix.active || mix->input != dsp->mix.input ||
                   mix->rate != dsp->mix.rate;
    if (restart) shutdown();
    if (mix->active && restart) {
        i2s_std_clk_config_t clk = I2S_STD_CLK_DEFAULT_CONFIG(mix->rate);
        gpio_set_level(AMP_PDN,1);
        vTaskDelay(pdMS_TO_TICKS(10));
        if (i2s_channel_reconfig_std_clock(tx,&clk) != ESP_OK ||
            i2s_channel_enable(tx) != ESP_OK) goto error;
        dsp->mix.active = true;
        dsp->mix.input = mix->input;
        vTaskDelay(pdMS_TO_TICKS(10));
        // Hi-Z, then SAP_CTRL1 = Philips I2S / 16-bit (the power-on default is 24).
        if (!tas(0x03,0x02) || !tas(0x33,0x00)) goto error;
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    if (!capture_config(mix)) goto error;
    if (mix->active && applied != volume) {
        if (!tas(0x4c,volume ? 0x30 + 100-volume : 0xff)) goto error;
        applied = volume;
    }
    if (restart || mix->measure != dsp->mix.measure) {
        accept_pcm = false;
        xStreamBufferReset(pcm);
    }
    if (restart || memcmp(mix,&dsp->mix,sizeof *mix)) {
        if (restart) dsp_setup(dsp,mix);
        else dsp_update(dsp,mix);
        finished = false;
    }
    if (restart && mix->active && !tas(0x03,0x03)) goto error;
    accept_pcm = mix->active && mix->input == BLUETOOTH && !mix->measure;
    usb_listen(mix->active && mix->input == USB && !mix->measure);
    xSemaphoreGive(lock);
    return true;
error:
    shutdown();
    xSemaphoreGive(lock);
    ESP_LOGE("audio","I2S, PCM1862 or TAS5825M setup failed, PDN asserted");
    return false;
}

// Bluetooth is blue, line-in blue-green, USB purple and an armed update amber.
void audio_lights(int level, input_t input, bool armed)
{
    if (!lights) return;
    int red = armed ? 30 : input == USB ? level/2 : 0;
    int green = armed ? 12 : input == LINE ? level : 0;
    for (int i=0; i<4; i++) led_strip_set_pixel(lights,i,red,green,armed ? 0 : level);
    led_strip_refresh(lights);
}

void audio_init(void)
{
#ifdef STEM_DELAYED
    dsp = heap_caps_calloc(1,sizeof *dsp,MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    ESP_ERROR_CHECK(dsp ? ESP_OK : ESP_ERR_NO_MEM);
#endif
    gpio_set_direction(AMP_PDN,GPIO_MODE_OUTPUT);
    gpio_set_level(AMP_PDN,0);
    i2c_master_bus_handle_t audio = bus(0,AUDIO_SDA,AUDIO_SCL);
    amp = device(audio,0x4c);
    ina = device(bus(1,PD_SDA,PD_SCL),0x40);
    // U3 AD and MD0 are grounded. Reset defaults select VINL1/R1 and slave I2S.
    line_present = i2c_master_probe(audio,0x4a,40) == ESP_OK;
    if (line_present) adc = device(audio,0x4a);
    i2s_chan_config_t out = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0,I2S_ROLE_MASTER);
    out.auto_clear = true;
    out.dma_frame_num=N;
    out.dma_desc_num=4;
    i2s_std_config_t playback = {
        .clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(48000),
        .slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT,I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.mclk=-1,.bclk=AMP_BCLK,.ws=AMP_WS,.dout=AMP_DATA,.din=-1}
    };
    ESP_ERROR_CHECK(i2s_new_channel(&out,&tx,NULL));
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(tx,&playback));
    i2s_chan_config_t in = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1,I2S_ROLE_MASTER);
    in.dma_frame_num=N;
    in.dma_desc_num=3;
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
    BaseType_t result = xTaskCreatePinnedToCore(render,"render",8192,NULL,8,NULL,1);
    ESP_ERROR_CHECK(result == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
