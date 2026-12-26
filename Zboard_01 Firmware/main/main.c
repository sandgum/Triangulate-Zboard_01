#include "board.h"
#include "buttons.h"
#include "chime.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "cJSON.h"
#include "driver/gpio.h"
#include "esp_app_desc.h"
#include "esp_avrc_api.h"
#include "esp_heap_caps.h"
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
static bool has_stage, on, dirty = true;
// With a tweeter on speaker B, stereo or plain mono could burn it out. So two-way is
// saved, and SW5 does nothing until the app picks another mode.
static struct { uint8_t two_way; uint16_t crossover; } wiring = {.crossover=3000};
static output_t output;
static int64_t save_at, chime_at;
static input_t input;
static int volume = 25, led = 30, eq[5], measuring, mic;
static uint8_t chimes = 50; // their own volume, on the same scale
static struct { uint8_t on, input, volume; } resume; // what an update interrupted
static int work[4]; // what "load" reports: mean and peak percent, gaps, free memory in KB
static int64_t confirm_at;
static track_t track = {.rate=48000};
static float volts, amps;
static const char *const names[INPUTS] = {"bt","line","usb"}; // as in BLE_PROTOCOL.md
static bool meter, asked, watched; // asked: a computer wants to sign an update. watched: or see the load
static int rate(void) { return input == BLUETOOTH ? track.rate : 48000; }

static bool available(input_t i)
{
    return i == LINE ? audio_line_present() : i == USB ? usb_ready() : true;
}

static void glow(void)
{
    audio_lights(&(scene_t){.on=on,.armed=update_armed() || update_active(),.linked=track.linked,
                            .playing=input == BLUETOOTH && track.playing,.input=input,
                            .level=led,.volume=volume});
}

static void apply(void)
{
    static bool was_on;
    static input_t was_input;
    mix_t mix = {.active=on,.rate=rate(),.input=input,.output=output,
                 .crossover=wiring.crossover,.stem=settings.stem,
                 .mic=on && input != LINE && !measuring ? mic : 0,
                 .measure=measuring};
    memcpy(mix.eq,eq,sizeof eq);
    if (measuring == 2) mix.correction = has_stage ? staged : settings.room;
    else if (!measuring && settings.enabled) mix.correction = settings.room;
    if (!audio_apply(&mix,volume,chimes)) {
        on = false;
        mic = 0;
        measuring = 0;
    }
    classic_volume(volume);
    usb_volume(volume);
    if (on && !was_on) audio_chime(CHIME_POWER);
    else if (on && input != was_input) audio_chime(input);
    was_on = on;
    was_input = input;
    glow();
    dirty = true;
}

void standby(void)
{
    if (input == BLUETOOTH && track.playing) classic_key(ESP_AVRC_PT_CMD_PAUSE);
    on = false;
    mic = 0;
    measuring = 0;
    apply();
}

static void wake(void)
{
    resume.on = false;
    if (on) return;
    on = gpio_get_level(FUSE_FAULT_N);
    apply();
}

void update_begins(void)
{
    resume.on |= on; // it may not have come back from the last one yet
    resume.input = input;
    resume.volume = volume;
    standby();
}

void update_ends(bool restarting)
{
    if (!resume.on) return;
    if (!restarting) wake();
    else if (nvs_set_blob(nvs,"resume1",&resume,sizeof resume) != ESP_OK || nvs_commit(nvs) != ESP_OK)
        ESP_LOGE("settings","NVS write failed");
}

// Read once and forgotten at once, so that firmware which cannot start does not try again.
static void remember_resume(void)
{
    size_t size = sizeof resume;
    bool found = nvs_get_blob(nvs,"resume1",&resume,&size) == ESP_OK && size == sizeof resume;
    if (size) nvs_erase_key(nvs,"resume1");
    if (nvs_commit(nvs) != ESP_OK || !found || resume.input >= INPUTS || resume.volume > 100) {
        resume.on = false;
        return;
    }
    input = resume.input;
    volume = resume.volume;
}

static void publish(bool telemetry_only)
{
    bool phone = input == BLUETOOTH; // only Bluetooth says what is playing
    cJSON *s = cJSON_CreateObject();
    cJSON_AddStringToObject(s,"name",BOARD_NAME);
    cJSON_AddStringToObject(s,"fw",esp_app_get_description()->version);
    cJSON_AddBoolToObject(s,"on",on);
    cJSON_AddNumberToObject(s,"vol",volume);
    cJSON_AddNumberToObject(s,"led",led);
    cJSON_AddNumberToObject(s,"chime",chimes);
    cJSON_AddStringToObject(s,"in",names[input]);
    cJSON *avail = cJSON_AddArrayToObject(s,"avail");
    for (input_t i=0; i<INPUTS; i++)
        if (available(i)) cJSON_AddItemToArray(avail,cJSON_CreateString(names[i]));
    cJSON_AddStringToObject(s,"ch",output == STEREO ? "stereo":"mono");
    cJSON_AddNumberToObject(s,"ways",output == TWO_WAY ? 2:1);
    cJSON_AddNumberToObject(s,"xo",wiring.crossover);
    cJSON_AddStringToObject(s,"src",gpio_get_level(BAT_MODE_N) ? "pd":"bat");
    if (meter) {
        cJSON_AddNumberToObject(s,"v",round(volts*1000)/1000);
        cJSON_AddNumberToObject(s,"i",round(amps*1000)/1000);
    }
    cJSON_AddBoolToObject(s,"play",on && !measuring && (!phone || track.playing));
    cJSON_AddStringToObject(s,"title",phone ? track.title:"");
    cJSON_AddStringToObject(s,"artist",phone ? track.artist:"");
    cJSON_AddStringToObject(s,"album",phone ? track.album:"");
    cJSON_AddNumberToObject(s,"pos",phone ? round(track.pos/100.)/10:0);
    cJSON_AddNumberToObject(s,"dur",phone ? round(track.dur/100.)/10:0);
    cJSON_AddItemToObject(s,"eq",cJSON_CreateIntArray(eq,5));
    cJSON_AddBoolToObject(s,"karaoke",settings.stem==BACKING);
    cJSON *controls=cJSON_AddArrayToObject(s,"ctl");
    cJSON *solo=cJSON_CreateObject();
    cJSON_AddItemToArray(controls,solo);
    cJSON_AddStringToObject(solo,"id","vocals");
    cJSON_AddStringToObject(solo,"type","toggle");
    cJSON_AddStringToObject(solo,"name","A cappella");
    cJSON_AddBoolToObject(solo,"value",settings.stem==VOCALS);
    if (input != LINE && audio_line_present() && on) {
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
    cJSON_AddBoolToObject(s,"rel",update_trusts());
    char nonce[33];
    if (asked && update_nonce(nonce)) cJSON_AddStringToObject(s,"nonce",nonce);
    if (watched) cJSON_AddItemToObject(s,"load",cJSON_CreateIntArray(work,4));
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
    // Only a computer that asked for its nonce or the load gets this far, and it has no use for these.
    if (cJSON_PrintPreallocated(s,json,sizeof json,false) && strlen(json)>511) cJSON_DeleteItemFromObject(s,"ctl");
    if (cJSON_PrintPreallocated(s,json,sizeof json,false)) {
        if (telemetry_only && meter) {
            snprintf(patch,sizeof patch,"{\"v\":%.3f,\"i\":%.3f,\"pos\":%.3f}",
                     volts,amps,phone ? track.pos/1000. : 0.0);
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

static void save_wiring(void)
{
    save_at = 0;
    if (nvs_set_blob(nvs,"wiring1",&wiring,sizeof wiring) != ESP_OK || nvs_commit(nvs) != ESP_OK)
        ESP_LOGE("settings","NVS write failed");
}

// Keeps the setting once the finger is still, and plays it once.
static void settle_chimes(void)
{
    chime_at = 0;
    if (nvs_set_u8(nvs,"chime1",chimes) != ESP_OK || nvs_commit(nvs) != ESP_OK)
        ESP_LOGE("settings","NVS write failed");
    if (on && !measuring) audio_chime(input);
}

static void select_input(input_t next)
{
    if (!available(next)) return;
    if (input != next) {
        mic=0;
        if (input == BLUETOOTH && track.playing) classic_key(ESP_AVRC_PT_CMD_PAUSE);
    }
    input = next;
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
    if (!strcmp(cmd,"nonce")) asked = true;
    if (!strcmp(cmd,"load")) {
        load_t l = audio_load();
        work[0] = l.hops ? l.sum/l.hops : 0;
        work[1] = l.peak;
        work[2] = l.gaps;
        work[3] = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)/1024;
        watched = true;
    }
    if (!strcmp(cmd,"chime") && number(v)) { // in standby too: it sets how loud switching on will be
        chimes = clamp(v,0,100);
        chime_at = esp_timer_get_time()+500000;
        apply();
        return;
    }
    if (!on || !strcmp(cmd,"sync") || !strcmp(cmd,"nonce") || !strcmp(cmd,"load")) return;
    settings_t next = settings;
    if (!strcmp(cmd,"vol") && number(v)) volume = clamp(v,0,100);
    else if (!strcmp(cmd,"led") && number(v)) led = clamp(v,0,100);
    else if (!strcmp(cmd,"in") && cJSON_IsString(v)) {
        for (input_t i=0; i<INPUTS; i++)
            if (!strcmp(v->valuestring,names[i])) select_input(i);
    } else if (!strcmp(cmd,"ch") && cJSON_IsString(v)) {
        cJSON *ways = cJSON_GetObjectItemCaseSensitive(root,"ways");
        // An app from before two-way does not send this, so it cannot leave it by accident.
        if (output == TWO_WAY && !number(ways)) return;
        bool two = number(ways) && ways->valueint == 2, mono = !strcmp(v->valuestring,"mono");
        if (!mono && strcmp(v->valuestring,"stereo")) return;
        output = !mono ? STEREO : two ? TWO_WAY : MONO;
        if (wiring.two_way != (output == TWO_WAY)) {
            wiring.two_way = output == TWO_WAY;
            save_wiring();
        }
    } else if (!strcmp(cmd,"xo") && number(v)) {
        wiring.crossover = clamp(v,CROSSOVER_MIN,CROSSOVER_MAX);
        save_at = esp_timer_get_time()+1000000; // once the wheel is still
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
        if (!strcmp(id,"mic") && number(v) && input != LINE && audio_line_present() && !measuring) {
            mic=clamp(v,0,100);
        } else if (!strcmp(id,"vocals") && cJSON_IsBool(v)) {
            next.stem=cJSON_IsTrue(v) ? VOCALS : ORIGINAL;
            save(next);
        } else return;
    } else if (!strcmp(cmd,"measure") && number(v) && v->valueint >= 0 && v->valueint <= 2) {
        measuring = v->valueint;
        if (measuring) mic=0;
        if (measuring && input == BLUETOOTH) classic_key(ESP_AVRC_PT_CMD_PAUSE);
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
    } else if (input == BLUETOOTH && !measuring) {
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
        resume.on = false;
        if (on) { standby(); return; }
        on = gpio_get_level(FUSE_FAULT_N);
    } else if (!on) return;
    else if (a == LOUDER) volume = volume > 95 ? 100 : volume+5;
    else if (a == QUIETER) volume = volume < 5 ? 0 : volume-5;
    else if (a == INPUT) {
        input_t next = input;
        do next = (next+1)%INPUTS; while (!available(next));
        select_input(next);
    } else if (a == TOGGLE && input == BLUETOOTH && !measuring)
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
    size = sizeof wiring;
    if (nvs_get_blob(nvs,"wiring1",&wiring,&size) != ESP_OK || size != sizeof wiring ||
        wiring.crossover < CROSSOVER_MIN || wiring.crossover > CROSSOVER_MAX) {
        // A damaged setting keeps the tweeter safe. A board that never had one starts as before.
        wiring.two_way = size == sizeof wiring && wiring.two_way;
        wiring.crossover = 3000;
    }
    if (nvs_get_u8(nvs,"chime1",&chimes) != ESP_OK || chimes > 100) chimes = 50;
    remember_resume();
    ESP_LOGI("boot","PSRAM %u bytes",(unsigned)esp_psram_get_size());
    gpio_config_t keys = {.mode=GPIO_MODE_INPUT,.pin_bit_mask=
        (1ULL<<KEY_POWER)|(1ULL<<KEY_INPUT)|(1ULL<<BAT_MODE_N)|(1ULL<<STEREO_SEL)|(1ULL<<FUSE_FAULT_N)|
        (1ULL<<USB_PRESENT)};
    ESP_ERROR_CHECK(gpio_config(&keys));
    bool stereo = gpio_get_level(STEREO_SEL);
    output = wiring.two_way ? TWO_WAY : stereo ? STEREO : MONO;
    audio_init();
    classic_init();
    usb_init();
    apply();
    ble_init(); // creates the lock that publish() takes
    publish(false);

    esp_ota_img_states_t state;
    bool trial = esp_ota_get_state_partition(esp_ota_get_running_partition(),&state)==ESP_OK &&
                 state==ESP_OTA_IMG_PENDING_VERIFY;
    uint32_t last_meter=0, last_track=0, start=esp_timer_get_time()/1000;
    buttons_t buttons = {0};
    bool armed = false, linked = false, computer = false;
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
            has_stage = asked = watched = false;
            measuring = 0;
            apply();
        }
        linked = ble_connected();
        if (on && (!gpio_get_level(FUSE_FAULT_N) || audio_failed())) standby();
        if (resume.on && !trial && !update_active()) wake(); // the new firmware has proved itself
        button(buttons_sample(&buttons,now,!gpio_get_level(KEY_POWER),!gpio_get_level(KEY_INPUT)));
        if (armed != (update_armed() || update_active())) {
            armed = update_armed() || update_active();
            glow();
        }
        if (!update_active()) {
            if (stereo != gpio_get_level(STEREO_SEL)) {
                stereo = !stereo;
                if (output != TWO_WAY) output = stereo ? STEREO : MONO;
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
            bool joined = next.linked && !track.linked, left = track.linked && !next.linked;
            track = next;
            int wanted = usb_poll();
            if (remote >= 0 && on && input == BLUETOOTH) volume = remote;
            if (wanted >= 0 && on && input == USB) volume = wanted;
            if (changed_rate || remote >= 0 || wanted >= 0) apply();
            else glow();
            if (on && (joined || left)) audio_chime(joined ? CHIME_LINKED : CHIME_UNLINKED);
            if (computer != usb_ready()) {
                computer = !computer;
                dirty = true;
            }
            if (save_at && esp_timer_get_time() >= save_at) save_wiring();
            if (chime_at && esp_timer_get_time() >= chime_at) settle_chimes();
            if (confirm_at && esp_timer_get_time() >= confirm_at) {
                dirty=true;
                confirm_at=0;
            }
            if (dirty || meter_tick) publish(!dirty);
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}
