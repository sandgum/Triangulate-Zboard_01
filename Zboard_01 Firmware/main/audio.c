#include "board.h"
#include "blend.h"
#include "chime.h"
#include "drivers.h"
#include "gate.h"
#include "power.h"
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

static i2c_master_dev_handle_t amp, adc;
static i2s_chan_handle_t tx, rx;
static led_strip_handle_t lights;
static StreamBufferHandle_t pcm;
static SemaphoreHandle_t lock;
#include "esp_heap_caps.h"
#ifdef STEM_DELAYED
static dsp_t *dsp;
#else
static dsp_t default_dsp;
static dsp_t *const dsp = &default_dsp;
#endif
static atomic_bool accept_pcm, finished;
static atomic_int wanted_chime = -1;
static atomic_bool leaving, left;
static _Atomic(int16_t *) drawn[CHIMES];
static scene_t scene;
static portMUX_TYPE scene_lock = portMUX_INITIALIZER_UNLOCKED;
static bool line_present, capturing;
static gate_t gate; // under lock, like dsp
static int input_gain = -1;
enum { N = 128, BLOCKS = 8, SHALLOW = 4 };
static int volume, chime_volume; // levels, under lock like the next two
static int room; // what the EQ and the bass need above the volume
static blend_t blend;
static atomic_bool amp_failed;
// The power task turns the amplifier down on its own, at any moment. So its volume register
// always gets the lower of what the sound needs and what the power allows.
static SemaphoreHandle_t register_lock;
static int wanted_volume = -1, ceiling = TOP; // -1 while the amplifier is off

// The separator works in bursts, one long one per hop. BLOCKS cover that. Without it,
// SHALLOW blocks are enough, and a singer hears less delay.
static TaskHandle_t renderer;
static atomic_uint sent, heard; // blocks finished by the amplifier's port and the ADC's
static atomic_bool restarted;
static load_t load;
static portMUX_TYPE load_lock = portMUX_INITIALIZER_UNLOCKED;

static bool block_sent(i2s_chan_handle_t channel, i2s_event_data_t *event, void *arg)
{
    BaseType_t woken = pdFALSE;
    sent++;
    if (renderer) vTaskNotifyGiveFromISR(renderer,&woken);
    return woken;
}

static bool block_heard(i2s_chan_handle_t channel, i2s_event_data_t *event, void *arg)
{
    heard++;
    return false;
}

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
        .device_address=address,.scl_speed_hz=400000};
    i2c_master_dev_handle_t handle;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus,&cfg,&handle));
    return handle;
}

static bool tas(uint8_t address, uint8_t value)
{
    const uint8_t data[] = {address,value};
    return i2c_master_transmit(amp,data,2,40) == ESP_OK;
}

// Call with register_lock taken.
static bool write_volume(void)
{
    if (wanted_volume < 0) return true;
    int value = wanted_volume < ceiling ? wanted_volume : ceiling;
    return tas(0x4c,value ? 0x30 + TOP-value : 0xff);
}

static bool set_volume(int value)
{
    xSemaphoreTake(register_lock,portMAX_DELAY);
    wanted_volume = value;
    bool ok = write_volume();
    xSemaphoreGive(register_lock);
    power_level(value > 0 ? value : 0,volume);
    return ok;
}

static void turn_down(int highest)
{
    xSemaphoreTake(register_lock,portMAX_DELAY);
    ceiling = highest;
    if (!write_volume()) amp_failed = true;
    xSemaphoreGive(register_lock);
}

bool audio_failed(void) { return amp_failed; }

bool audio_line_present(void) { return line_present; }
bool audio_sweep_done(void) { return finished; }

// The decoder cannot wait on I2S or I2C. Keep complete stereo frames together.
void audio_feed(const uint8_t *data, uint32_t len)
{
    if (accept_pcm && len % 4 == 0 && xStreamBufferSpacesAvailable(pcm) >= len)
        xStreamBufferSend(pcm,data,len,0);
}

// Both I2S ports run from the audio PLL, which divides evenly into their clocks.
// IDF's default, the 40 MHz crystal, does not: U3's own PLL then never locks and
// line-in stays silent. The PLL only takes a new rate once nothing is using it,
// so shutdown() moves both ports to the crystal between rates.
static bool set_clock(i2s_chan_handle_t channel, int rate, i2s_clock_src_t source)
{
    i2s_std_clk_config_t clk = I2S_STD_CLK_DEFAULT_CONFIG(rate);
    clk.clk_src = source;
    clk.flags.clk_src_fixed = true; // so that both ports can share the PLL
    return i2s_channel_reconfig_std_clock(channel,&clk) == ESP_OK;
}

// Playback and capture share one clock source. Reconfigure capture on SBC rate
// changes so the singer and playback never drift apart.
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
        if (!set_clock(rx,mix->rate,I2S_CLK_SRC_APLL) ||
            i2s_channel_enable(rx) != ESP_OK) return false;
        capturing = true;
    }
    return true;
}

static void render(void *arg)
{
    static int32_t capture[N*2];
    static int16_t block[N*2];
    static const int16_t silence[N*2];
    static chimes_t chimes;
    bool buffered = false, separating = false, steady = false;
    unsigned frames = 0, compute_us = 0, written = 0, taken = 0;
    int ringing = 0; // blocks until the last chime is out of the queue
    float hush = 1; // fades the music out before the power-off sound
    for (;;) {
        xSemaphoreTake(lock, portMAX_DELAY);
        if (!dsp->mix.active) {
            chimes = (chimes_t){0}; // an unfinished one must not wait for the next start
            wanted_chime = -1;
            xSemaphoreGive(lock);
            buffered = false;
            ringing = 0;
            hush = 1;
            vTaskDelay(pdMS_TO_TICKS(10));
            continue;
        }
        size_t bytes = 0;
        if (atomic_exchange(&restarted,false)) {
            written = sent;
            separating = steady = false;
        }
        bool separate = dsp->mix.stem != ORIGINAL && !dsp->mix.measure;
        if (separate && !separating) {
            // Fill up while the model is still silent. The first burst then costs nothing.
            // Never wait for room here: it opens up as fast as it fills, so this would not end.
            for (int i=0; i<BLOCKS &&
                 i2s_channel_write(tx,silence,sizeof silence,&bytes,0) == ESP_OK; i++) written++;
        }
        memset(block,0,sizeof block);
        if (capturing) {
            memset(capture,0,sizeof capture);
            // Drop what piled up behind a burst or a pause, or the delay would stay.
            unsigned piled = heard-taken;
            if (piled > BLOCKS) taken = heard;
            else for (; !separate && piled > SHALLOW-1; piled--, taken++)
                if (i2s_channel_read(rx,capture,sizeof capture,&bytes,0) != ESP_OK) break;
            if (i2s_channel_read(rx,capture,sizeof capture,&bytes,20) == ESP_OK) taken++;
        } else taken = heard;
        separating = separate;
        if (dsp->mix.input == LINE && !dsp->mix.measure) {
            gate_process(&gate,capture,block,N,dsp->mix.rate);
            buffered = false;
        } else if (dsp->mix.input == USB && !dsp->mix.measure) {
            usb_play(block,N);
            buffered = false;
        } else if (!dsp->mix.measure) {
            if (xStreamBufferBytesAvailable(pcm) >= (separate ? 2*BLOCKS : 4)*sizeof block) buffered = true;
            if (buffered) buffered = xStreamBufferReceive(pcm,block,sizeof block,0) == sizeof block;
        }
        int64_t start = esp_timer_get_time();
        int chime = atomic_exchange(&wanted_chime,-1);
        if (dsp->mix.measure) chimes = (chimes_t){0};
        else if (chime >= 0 && chime_volume) chime_start(&chimes,chime,drawn[chime]);
        if (chimes.now.samples || chimes.before.samples) ringing = BLOCKS+2;
        else if (ringing) ringing--;
        int loud = ringing ? chime_volume : 0, ahead = written-sent;
        int amp_volume = blend_amp(&blend,volume,room,loud,(ahead > 0 ? ahead : 0)+1);
        if (amp_volume != blend.amp && !amp_failed) {
            if (set_volume(amp_volume)) blend.amp = amp_volume;
            else amp_failed = true;
        } else power_level(blend.amp,volume); // the music alone may have changed
        float level[2];
        blend_block(&blend,volume,room,loud,dsp->fade,level);
        dsp_process(dsp,block,capturing && dsp->mix.input != LINE ? capture : NULL,N);
        if (leaving || hush < 1) for (int i=0; i<N; i++) {
            hush = leaving ? fmaxf(0,hush-8.f/dsp->mix.rate) : fminf(1,hush+8.f/dsp->mix.rate);
            for (int side=0; side<2; side++) block[2*i+side] = lroundf(hush*block[2*i+side]);
        }
        chime_mix(&chimes,block,N,dsp->mix.rate,level);
        if (leaving && !hush && !ringing && wanted_chime < 0) left = true;
        dsp_output(dsp,block,N);
        compute_us += (unsigned)(esp_timer_get_time()-start);
        if (i2s_channel_write(tx,block,sizeof block,&bytes,30) == ESP_OK && bytes == sizeof block) written++;
        int queued = written-sent;
        bool gap = steady && queued < 0; // the amplifier ran out of sound
        if (queued < 0) written = sent;
        steady = queued >= 2 || (steady && queued >= 0);
        for (int i=0; !separate && (int)(written-sent) >= SHALLOW && i<20; i++) ulTaskNotifyTake(pdTRUE,1);
        frames += N;
        if (gap || frames % HOP == 0) {
            taskENTER_CRITICAL(&load_lock);
            load.gaps += gap;
            if (frames % HOP == 0) {
                unsigned percent = compute_us/(HOP*10000U/dsp->mix.rate);
                load.sum += percent;
                load.hops++;
                if (percent > load.peak) load.peak = percent;
                compute_us = 0;
            }
            taskEXIT_CRITICAL(&load_lock);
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
    set_clock(tx,48000,I2S_CLK_SRC_XTAL);
    set_clock(rx,48000,I2S_CLK_SRC_XTAL);
    set_volume(-1);
    gpio_set_level(AMP_PDN,0);
    dsp->mix.active = false;
}

bool audio_apply(const mix_t *mix, int level, int chimes)
{
    int above = mix->measure ? 0 : (int)ceilf(2*dsp_boost(mix));
    int top = driver_top(mix->driver,mix->output,mix->speaker);
    xSemaphoreTake(lock,portMAX_DELAY);
    volume = driver_level(level,top); // the render task takes it from here
    room = above;
    chime_volume = driver_level(chimes,top);
    bool restart = mix->active != dsp->mix.active || mix->input != dsp->mix.input ||
                   mix->rate != dsp->mix.rate;
    if (restart) shutdown();
    if (mix->active && restart) {
        gpio_set_level(AMP_PDN,1);
        vTaskDelay(pdMS_TO_TICKS(10));
        if (!set_clock(tx,mix->rate,I2S_CLK_SRC_APLL) ||
            i2s_channel_enable(tx) != ESP_OK) goto error;
        dsp->mix.active = true;
        dsp->mix.input = mix->input;
        vTaskDelay(pdMS_TO_TICKS(10));
        // Hi-Z, then SAP_CTRL1 = Philips I2S / 16-bit (the power-on default is 24).
        if (!tas(0x03,0x02) || !tas(0x33,0x00)) goto error;
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    if (!capture_config(mix)) goto error;
    // AUTO_MUTE_CTRL: with one speaker in use, the amplifier may mute the other by itself.
    if (mix->active && (restart || (mix->output == MONO) != (dsp->mix.output == MONO)) &&
        !tas(0x50,mix->output == MONO ? 0x03 : 0x07)) goto error;
    if (mix->active && restart) {
        if (!set_volume(blend_reset(&blend,volume,room))) goto error;
        amp_failed = false;
    }
    if (restart || mix->measure != dsp->mix.measure) {
        accept_pcm = false;
        xStreamBufferReset(pcm);
    }
    if (restart || memcmp(mix,&dsp->mix,sizeof *mix)) {
        if (restart) {
            restarted = true;
            dsp_setup(dsp,mix);
            gate = (gate_t){0};
        }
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

void audio_chime(int chime) { wanted_chime = chime; }

void audio_leave(bool leave)
{
    if (leave == leaving) return;
    left = false;
    if (leave) wanted_chime = CHIME_OFF;
    leaving = leave;
}
bool audio_left(void) { return left; }

// Runs once, behind everything else, starting with the one that is needed first.
static void draw_chimes(void *arg)
{
    for (int i=0; i<CHIMES; i++) {
        int chime = (CHIME_POWER+i)%CHIMES;
        int16_t *samples = heap_caps_malloc(chime_frames(chime)*sizeof *samples,MALLOC_CAP_SPIRAM);
        if (!samples) break;
        chime_draw(chime,samples);
        drawn[chime] = samples;
        vTaskDelay(1);
    }
    vTaskDelete(NULL);
}

load_t audio_load(void)
{
    taskENTER_CRITICAL(&load_lock);
    load_t now = load;
    load = (load_t){0};
    taskEXIT_CRITICAL(&load_lock);
    return now;
}

void audio_lights(const scene_t *next)
{
    taskENTER_CRITICAL(&scene_lock);
    scene = *next;
    taskEXIT_CRITICAL(&scene_lock);
}

static void shine(void *arg)
{
    static lights_t state;
    uint8_t shown[LEDS][3] = {0}, rgb[LEDS][3];
    for (;;) {
        taskENTER_CRITICAL(&scene_lock);
        scene_t now = scene;
        taskEXIT_CRITICAL(&scene_lock);
        lights_frame(&state,&now,esp_timer_get_time()/1000,rgb);
        if (memcmp(shown,rgb,sizeof rgb)) {
            for (int i=0; i<LEDS; i++) led_strip_set_pixel(lights,i,rgb[i][0],rgb[i][1],rgb[i][2]);
            if (led_strip_refresh(lights) == ESP_OK) memcpy(shown,rgb,sizeof rgb);
        }
        vTaskDelay(pdMS_TO_TICKS(4));
    }
}

void audio_init(void)
{
#ifdef STEM_DELAYED
    dsp = heap_caps_aligned_calloc(64,1,sizeof *dsp,MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    ESP_ERROR_CHECK(dsp ? ESP_OK : ESP_ERR_NO_MEM);
#endif
#ifdef ZIEVE
    ESP_ERROR_CHECK(zieve_prepare() ? ESP_OK : ESP_ERR_NO_MEM);
#endif
    gpio_set_direction(AMP_PDN,GPIO_MODE_OUTPUT);
    gpio_set_level(AMP_PDN,0);
    i2c_master_bus_handle_t audio = bus(0,AUDIO_SDA,AUDIO_SCL);
    amp = device(audio,0x4c);
    // U3 AD and MD0 are grounded. Reset defaults select VINL1/R1 and slave I2S.
    line_present = i2c_master_probe(audio,0x4a,40) == ESP_OK;
    if (line_present) adc = device(audio,0x4a);
    i2s_chan_config_t out = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0,I2S_ROLE_MASTER);
    out.auto_clear = true;
    out.dma_frame_num=N;
    out.dma_desc_num=BLOCKS;
    i2s_std_config_t playback = {
        .clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(48000),
        .slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT,I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.mclk=-1,.bclk=AMP_BCLK,.ws=AMP_WS,.dout=AMP_DATA,.din=-1}
    };
    ESP_ERROR_CHECK(i2s_new_channel(&out,&tx,NULL));
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(tx,&playback));
    ESP_ERROR_CHECK(i2s_channel_register_event_callback(tx,&(i2s_event_callbacks_t){.on_sent=block_sent},NULL));
    i2s_chan_config_t in = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1,I2S_ROLE_MASTER);
    in.dma_frame_num=N;
    in.dma_desc_num=BLOCKS;
    i2s_std_config_t record = {
        .clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(48000),
        .slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT,I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.mclk=ADC_MCLK,.bclk=ADC_BCLK,.ws=ADC_WS,.dout=-1,.din=ADC_DATA}
    };
    ESP_ERROR_CHECK(i2s_new_channel(&in,NULL,&rx));
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(rx,&record));
    ESP_ERROR_CHECK(i2s_channel_register_event_callback(rx,&(i2s_event_callbacks_t){.on_recv=block_heard},NULL));
    led_strip_config_t strip = {.strip_gpio_num=LED_DATA,.max_leds=LEDS,
        .led_model=LED_MODEL_WS2812,.color_component_format=LED_STRIP_COLOR_COMPONENT_FMT_GRB};
    // Room for a whole frame, so that a late interrupt cannot garble the colours.
    led_strip_rmt_config_t rmt = {.resolution_hz=10000000,.mem_block_symbols=144};
    ESP_ERROR_CHECK_WITHOUT_ABORT(led_strip_new_rmt_device(&strip,&rmt,&lights));
    if (lights) {
        led_strip_clear(lights);
        ESP_ERROR_CHECK(xTaskCreatePinnedToCore(shine,"lights",4096,NULL,2,NULL,0) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    }
    register_lock = xSemaphoreCreateMutex();
    assert(register_lock);
    power_init(turn_down);
    lock = xSemaphoreCreateMutex();
    pcm = xStreamBufferCreate(32768,1);
    assert(lock && pcm);
    BaseType_t result = xTaskCreatePinnedToCore(render,"render",8192,NULL,8,&renderer,1);
    ESP_ERROR_CHECK(result == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    result = xTaskCreatePinnedToCore(draw_chimes,"chimes",4096,NULL,1,NULL,1);
    ESP_ERROR_CHECK_WITHOUT_ABORT(result == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
