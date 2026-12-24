#include "board.h"
#include "buttons.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "cJSON.h"
#include "driver/gpio.h"
#include "esp_app_desc.h"
#include "esp_avrc_api.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_psram.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"

typedef struct {
    correction_t room;
    bool saved, enabled;
    uint8_t stem; // v0.1's karaoke byte maps to ORIGINAL=0, BACKING=1
} settings_t;

static nvs_handle_t nvs;
static settings_t settings;
static correction_t staged;
static bool has_stage, on, line, mono, dirty = true;
static int volume = 25, led = 30, eq[5], measuring, mic;
static int64_t confirm_at;
static track_t track = {.rate=48000};
static float volts, amps;
static bool meter;
static int rate(void) { return line ? 48000 : track.rate; }

static void apply(void)
{
    mix_t mix = {.active=on,.rate=rate(),.line=line,.mono=mono,.stem=settings.stem,
                 .mic=on && !line && !measuring ? mic : 0,
                 .measure=measuring};
    memcpy(mix.eq,eq,sizeof eq);
    if (measuring == 2) mix.correction = has_stage ? staged : settings.room;
    else if (!measuring && settings.enabled) mix.correction = settings.room;
    if (!audio_apply(&mix,volume)) {
        on = false;
        mic = 0;
        measuring = 0;
    }
    classic_volume(volume);
    audio_lights(on ? led : 0,line,update_armed() || update_active());
    dirty = true;
}

void standby(void)
{
    if (!line && track.playing) classic_key(ESP_AVRC_PT_CMD_PAUSE);
    on = false;
    mic = 0;
    measuring = 0;
    apply();
}

static void publish(bool telemetry_only)
{
    cJSON *s = cJSON_CreateObject();
    cJSON_AddStringToObject(s,"name",BOARD_NAME);
    cJSON_AddStringToObject(s,"fw",esp_app_get_description()->version);
    cJSON_AddBoolToObject(s,"on",on);
    cJSON_AddNumberToObject(s,"vol",volume);
    cJSON_AddNumberToObject(s,"led",led);
    cJSON_AddStringToObject(s,"in",line ? "line":"bt");
    const char *inputs[] = {"bt","line"};
    cJSON_AddItemToObject(s,"avail",cJSON_CreateStringArray(inputs,audio_line_present() ? 2:1));
    cJSON_AddStringToObject(s,"ch",mono ? "mono":"stereo");
    cJSON_AddStringToObject(s,"src",gpio_get_level(BAT_MODE_N) ? "pd":"bat");
    if (meter) {
        cJSON_AddNumberToObject(s,"v",round(volts*1000)/1000);
        cJSON_AddNumberToObject(s,"i",round(amps*1000)/1000);
    }
    cJSON_AddBoolToObject(s,"play",on && !measuring && (line || track.playing));
    cJSON_AddStringToObject(s,"title",line ? "":track.title);
    cJSON_AddStringToObject(s,"artist",line ? "":track.artist);
    cJSON_AddStringToObject(s,"album",line ? "":track.album);
    cJSON_AddNumberToObject(s,"pos",line ? 0:track.pos/1000.);
    cJSON_AddNumberToObject(s,"dur",line ? 0:track.dur/1000.);
    cJSON_AddItemToObject(s,"eq",cJSON_CreateIntArray(eq,5));
    cJSON_AddBoolToObject(s,"karaoke",settings.stem==BACKING);
    cJSON *controls=cJSON_AddArrayToObject(s,"ctl");
    cJSON *solo=cJSON_CreateObject();
    cJSON_AddItemToArray(controls,solo);
    cJSON_AddStringToObject(solo,"id","vocals");
    cJSON_AddStringToObject(solo,"type","toggle");
    cJSON_AddStringToObject(solo,"name","A cappella");
    cJSON_AddBoolToObject(solo,"value",settings.stem==VOCALS);
    if (!line && audio_line_present() && on) {
        cJSON *level=cJSON_CreateObject();
        cJSON_AddItemToArray(controls,level);
        cJSON_AddStringToObject(level,"id","mic");
        cJSON_AddStringToObject(level,"type","slider");
        cJSON_AddStringToObject(level,"name","Mic volume");
        cJSON_AddNumberToObject(level,"value",mic);
    } else {
        cJSON_AddItemToArray(cJSON_AddArrayToObject(s,"ctldel"),cJSON_CreateString("mic"));
    }
    cJSON_AddNumberToObject(s,"fs",rate());
    cJSON_AddNumberToObject(s,"sweep",SWEEP_SECONDS);
    cJSON_AddBoolToObject(s,"cal",settings.saved);
    cJSON_AddBoolToObject(s,"calon",settings.enabled);
    cJSON_AddNumberToObject(s,"meas",measuring);
    char json[1024], patch[128], full[1024];
    bool complete = cJSON_PrintPreallocated(s,full,sizeof full,false);
    // Leave room for the newline in a 512-byte ATT long read. Drop metadata
    // fields in order of priority if JSON escaping would exceed the limit.
    const char *fields[] = {"album","artist","title"};
    for (int i=0; i<3; i++) {
        if (cJSON_PrintPreallocated(s,json,sizeof json,false) && strlen(json)<=511) break;
        cJSON *field = cJSON_GetObjectItemCaseSensitive(s,fields[i]);
        if (cJSON_IsString(field)) cJSON_SetValuestring(field,"");
    }
    if (cJSON_PrintPreallocated(s,json,sizeof json,false)) {
        if (telemetry_only && meter) {
            snprintf(patch,sizeof patch,"{\"v\":%.3f,\"i\":%.3f,\"pos\":%.3f}",
                     volts,amps,line ? 0.0 : track.pos/1000.);
            ble_publish(json,patch);
        } else ble_publish(json,complete ? full : NULL);
    }
    cJSON_Delete(s);
    dirty = false;
}

static bool number(cJSON *v) { return cJSON_IsNumber(v) && isfinite(v->valuedouble); }
static float clamp(cJSON *v, float low, float high)
{
    return fminf(high,fmaxf(low,v->valuedouble));
}

static void stage(cJSON *pre, cJSON *rows)
{
    int n = cJSON_GetArraySize(rows);
    if (!number(pre) || !cJSON_IsArray(rows) || n > 8) return;
    correction_t next = {.n=n,.pre=clamp(pre,-12,6)};
    for (int i=0; i<n; i++) {
        cJSON *row = cJSON_GetArrayItem(rows,i);
        cJSON *hz = cJSON_GetArrayItem(row,0), *q = cJSON_GetArrayItem(row,1);
        cJSON *db = cJSON_GetArrayItem(row,2);
        if (!cJSON_IsArray(row) || cJSON_GetArraySize(row)!=3 ||
            !number(hz) || !number(q) || !number(db)) return;
        next.peak[i] = (peak_t){clamp(hz,20,20000),clamp(q,.1,10),clamp(db,-18,9)};
    }
    staged = next;
    has_stage = true;
}

static void save(settings_t next)
{
    if (nvs_set_blob(nvs,"settings1",&next,sizeof next) == ESP_OK && nvs_commit(nvs) == ESP_OK)
        settings = next;
    else ESP_LOGE("settings","NVS write failed");
}

static void select_input(bool analog)
{
    if (analog && !audio_line_present()) return;
    if (line != analog) mic=0;
    if (analog && !line && track.playing) classic_key(ESP_AVRC_PT_CMD_PAUSE);
    line = analog;
    measuring = 0;
}

static void dispatch(cJSON *root)
{
    const char *cmd = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(root,"cmd"));
    cJSON *v = cJSON_GetObjectItemCaseSensitive(root,"value");
    if (!cmd) return;
    dirty = true;
    // Both clients suppress local echoes for 500 ms. Reconcile mutually
    // exclusive switches after that interval, including rapid changes.
    if (!strcmp(cmd,"ctl") || !strcmp(cmd,"karaoke")) confirm_at=esp_timer_get_time()+600000;
    if (!on || !strcmp(cmd,"sync")) return;
    settings_t next = settings;
    if (!strcmp(cmd,"vol") && number(v)) volume = clamp(v,0,100);
    else if (!strcmp(cmd,"led") && number(v)) led = clamp(v,0,100);
    else if (!strcmp(cmd,"in") && cJSON_IsString(v)) {
        if (!strcmp(v->valuestring,"bt")) select_input(false);
        if (!strcmp(v->valuestring,"line")) select_input(true);
    } else if (!strcmp(cmd,"ch") && cJSON_IsString(v)) {
        if (!strcmp(v->valuestring,"mono")) mono = true;
        if (!strcmp(v->valuestring,"stereo")) mono = false;
    } else if (!strcmp(cmd,"eq") && cJSON_IsArray(v) && cJSON_GetArraySize(v)==5) {
        int values[5];
        for (int i=0; i<5; i++) {
            cJSON *band = cJSON_GetArrayItem(v,i);
            if (!number(band)) return;
            values[i] = clamp(band,-12,12);
        }
        memcpy(eq,values,sizeof eq);
    } else if (!strcmp(cmd,"karaoke") && cJSON_IsBool(v)) {
        next.stem = cJSON_IsTrue(v) ? BACKING : ORIGINAL;
        save(next);
    } else if (!strcmp(cmd,"ctl")) {
        const char *id=cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(root,"id"));
        if (!id) return;
        if (!strcmp(id,"mic") && number(v) && !line && audio_line_present() && !measuring) {
            mic=clamp(v,0,100);
        } else if (!strcmp(id,"vocals") && cJSON_IsBool(v)) {
            next.stem=cJSON_IsTrue(v) ? VOCALS : ORIGINAL;
            save(next);
        } else return;
    } else if (!strcmp(cmd,"measure") && number(v) && v->valueint >= 0 && v->valueint <= 2) {
        measuring = v->valueint;
        if (measuring) mic=0;
        if (measuring && !line) classic_key(ESP_AVRC_PT_CMD_PAUSE);
    } else if (!strcmp(cmd,"calset")) stage(cJSON_GetObjectItemCaseSensitive(root,"pre"),v);
    else if (!strcmp(cmd,"caldrop")) has_stage = false;
    else if (!strcmp(cmd,"calkeep") && has_stage) {
        next.room = staged;
        next.saved = next.enabled = true;
        save(next);
        has_stage = false;
    } else if (!strcmp(cmd,"calclear")) {
        next.room = (correction_t){0};
        next.saved = next.enabled = has_stage = false;
        save(next);
    } else if (!strcmp(cmd,"calon") && cJSON_IsBool(v)) {
        next.enabled = next.saved && cJSON_IsTrue(v);
        save(next);
    } else if (!line && !measuring) {
        if (!strcmp(cmd,"play")) classic_key(ESP_AVRC_PT_CMD_PLAY);
        if (!strcmp(cmd,"pause")) classic_key(ESP_AVRC_PT_CMD_PAUSE);
        if (!strcmp(cmd,"next")) classic_key(ESP_AVRC_PT_CMD_FORWARD);
        if (!strcmp(cmd,"prev")) classic_key(ESP_AVRC_PT_CMD_BACKWARD);
    }
    apply();
}

void command(const char *line)
{
    // The deepest supported payload is calset. Bound nesting before cJSON recursion.
    int depth = 0;
    for (const char *p=line; *p; p++) {
        if ((*p=='[' || *p=='{') && ++depth > 4) return;
        if ((*p==']' || *p=='}') && --depth < 0) return;
        // Commands use plain ASCII keys and values. Skip brackets inside
        // strings and reject escapes so they cannot disguise JSON nesting.
        if (*p=='"') {
            while (*++p != '"') {
                if (!*p || *p=='\\') return;
            }
        }
    }
    cJSON *root = cJSON_ParseWithOpts(line,NULL,true);
    if (cJSON_IsObject(root)) dispatch(root);
    cJSON_Delete(root);
}

static void button(action_t a)
{
    if (!a || update_active()) return;
    if (a == ARM_UPDATE) update_arm();
    else if (a == POWER) {
        if (on) { standby(); return; }
        on = gpio_get_level(FUSE_FAULT_N);
    } else if (!on) return;
    else if (a == LOUDER) volume = volume > 95 ? 100 : volume+5;
    else if (a == QUIETER) volume = volume < 5 ? 0 : volume-5;
    else if (a == INPUT) select_input(!line);
    else if (a == TOGGLE && !line && !measuring)
        classic_key(track.playing ? ESP_AVRC_PT_CMD_PAUSE : ESP_AVRC_PT_CMD_PLAY);
    apply();
}

void app_main(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(nvs_open("zboard",NVS_READWRITE,&nvs));
    size_t size = sizeof settings;
    if (nvs_get_blob(nvs,"settings1",&settings,&size) != ESP_OK || size != sizeof settings ||
        settings.room.n < 0 || settings.room.n > 8 || settings.stem>VOCALS)
        settings = (settings_t){0};
    ESP_LOGI("boot","PSRAM %u bytes",(unsigned)esp_psram_get_size());
    gpio_config_t keys = {.mode=GPIO_MODE_INPUT,.pin_bit_mask=
        (1ULL<<KEY_POWER)|(1ULL<<KEY_INPUT)|(1ULL<<BAT_MODE_N)|(1ULL<<STEREO_SEL)|(1ULL<<FUSE_FAULT_N)};
    ESP_ERROR_CHECK(gpio_config(&keys));
    bool stereo = gpio_get_level(STEREO_SEL);
    mono = !stereo;
    audio_init();
    classic_init();
    apply();
    ble_init(); // creates the lock that publish() takes
    publish(false);

    esp_ota_img_states_t state;
    bool trial = esp_ota_get_state_partition(esp_ota_get_running_partition(),&state)==ESP_OK &&
                 state==ESP_OTA_IMG_PENDING_VERIFY;
    uint32_t last_meter=0, last_track=0, start=esp_timer_get_time()/1000;
    buttons_t buttons = {0};
    bool armed = false, linked = false;
    for (;;) {
        uint32_t now = esp_timer_get_time()/1000;
        if (trial && now-start >= 5000) {
            if (ble_ready() && esp_psram_get_size() >= 16*1024*1024) {
                ESP_ERROR_CHECK(esp_ota_mark_app_valid_cancel_rollback());
                trial = false;
            } else if (now-start >= 15000) esp_ota_mark_app_invalid_rollback_and_reboot();
        }
        ble_poll();
        update_poll();
        if (linked && !ble_connected()) {
            has_stage = false;
            measuring = 0;
            apply();
        }
        linked = ble_connected();
        if (on && !gpio_get_level(FUSE_FAULT_N)) standby();
        button(buttons_sample(&buttons,now,!gpio_get_level(KEY_POWER),!gpio_get_level(KEY_INPUT)));
        if (armed != (update_armed() || update_active())) {
            armed = update_armed() || update_active();
            audio_lights(on ? led:0,line,armed);
        }
        if (!update_active()) {
            if (stereo != gpio_get_level(STEREO_SEL)) {
                stereo = !stereo;
                mono = !stereo;
                apply();
            }
            if (measuring && audio_sweep_done()) { measuring = 0; apply(); }
            bool meter_tick = now-last_meter >= 400;
            if (meter_tick) {
                last_meter = now;
                meter = audio_power(&volts,&amps);
            }
            int remote;
            bool tick = now-last_track >= 1000;
            if (tick) last_track = now;
            track_t next = classic_poll(tick,&remote);
            bool changed_rate = next.rate != track.rate;
            if (memcmp(&track,&next,sizeof track)) dirty = true;
            track = next;
            if (remote >= 0 && on && !line) volume = remote;
            if (changed_rate || remote >= 0) apply();
            if (confirm_at && esp_timer_get_time() >= confirm_at) {
                dirty=true;
                confirm_at=0;
            }
            if (dirty || meter_tick) publish(!dirty);
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}
