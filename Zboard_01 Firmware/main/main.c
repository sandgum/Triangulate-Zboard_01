#include "board.h"
#include "buttons.h"
#include "chime.h"
#include "drivers.h"
#include "phones.h"
#include "power.h"
#include "volume.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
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
static int64_t leave_by; // the amplifier is still playing the power-off sound, until then at most
// With a tweeter on speaker B, stereo or plain mono could burn it out. So two-way is
// saved, and SW5 does nothing until the app picks another mode.
static struct { uint8_t two_way; uint16_t crossover; } wiring = {.crossover=3000};
static output_t output;
static uint8_t speaker; // the one that plays in plain mono: 0 is A, 1 is B
// The switch on the board and the app can both choose stereo or mono, and the last one to do so
// wins. A switch that was moved with the power off counts as well.
static struct { uint8_t mono, stereo_switch; } layout;
// Each speaker's own level, for each limit that the power supply can bring. See drivers.h.
static struct { drivers_t set[DRIVER_SETS]; uint8_t now, clamps; } drivers;
static int64_t save_at, sound_at, chime_at, driver_at;
static input_t input;
static int volume = 8, led = 30, eq[5], measuring, mic;
static uint8_t bass = 50;   // how much the bass comes up as the volume goes down
static uint8_t chimes = 50; // their own volume, half a decibel for each percent
static struct { uint8_t on, input, volume; } resume; // what an update interrupted
static int work[4]; // what "load" reports: mean and peak percent, gaps, free memory in KB
static int64_t confirm_at;
static track_t track = {.rate=48000};
static power_t power;
static const char *const names[INPUTS] = {"bt","line","usb"}; // as in BLE_PROTOCOL.md
static bool asked, watched, gauged; // a computer wants to sign an update, or see the load or the power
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
    if (on) leave_by = 0;
    audio_leave(leave_by);
    mix_t mix = {.active=on || leave_by,.rate=rate(),.input=input,.output=output,
                 .crossover=wiring.crossover,.speaker=speaker,.stem=settings.stem,
                 .mic=on && input != LINE && !measuring ? mic : 0,
                 .bass=measuring ? 0 : bass_boost(volume,bass),.measure=measuring};
    memcpy(mix.eq,eq,sizeof eq);
    memcpy(mix.driver,drivers.set[drivers.now].db,sizeof mix.driver);
    if (measuring == 2) mix.correction = has_stage ? staged : settings.room;
    else if (!measuring && settings.enabled) mix.correction = settings.room;
    if (!audio_apply(&mix,volume_level(volume),even_level(chimes))) {
        on = false;
        mic = 0;
        measuring = 0;
        leave_by = 0;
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

// Quietly for a fault or an update. Otherwise the amplifier says goodbye first.
static void standby(bool quietly)
{
    if (input == BLUETOOTH && track.playing) classic_key(ESP_AVRC_PT_CMD_PAUSE);
    if (quietly) leave_by = 0;
    else if (on && !measuring) leave_by = esp_timer_get_time()+3000000;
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
    standby(true);
}

void update_ends(bool restarting)
{
    if (!resume.on) return;
    if (!restarting) wake();
    else if (nvs_set_blob(nvs,"resume2",&resume,sizeof resume) != ESP_OK || nvs_commit(nvs) != ESP_OK)
        ESP_LOGE("settings","NVS write failed");
}

// Read once and forgotten at once, so that firmware which cannot start does not try again.
static void remember_resume(void)
{
    size_t size = sizeof resume, before = size;
    bool found = nvs_get_blob(nvs,"resume2",&resume,&size) == ESP_OK && size == sizeof resume;
    if (!found && nvs_get_blob(nvs,"resume1",&resume,&before) == ESP_OK && before == sizeof resume) {
        // From before 0.8, whose volumes were half a decibel for each percent. As loud as it was.
        found = resume.volume <= 100;
        if (found) resume.volume = volume_percent(even_level(resume.volume));
    }
    nvs_erase_key(nvs,"resume1");
    nvs_erase_key(nvs,"resume2");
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
    cJSON_AddStringToObject(s,"spk",speaker ? "b":"a");
    if (power.ok) {
        cJSON_AddNumberToObject(s,"v",round(power.volts*100)/100);
        cJSON_AddNumberToObject(s,"i",round(power.amps*100)/100);
        cJSON_AddNumberToObject(s,"ipk",round(power.peak*100)/100);
        cJSON_AddNumberToObject(s,"imax",round(power.most*100)/100);
    }
    cJSON_AddBoolToObject(s,"sw",true);
    const char *who = phones_state();
    cJSON_AddStringToObject(s,"aud",who);
    cJSON_AddStringToObject(s,"who",!strcmp(who,"other") ? phones_name() : "");
    cJSON_AddBoolToObject(s,"play",on && !measuring && (!phone || track.playing));
    cJSON_AddStringToObject(s,"title",phone ? track.title:"");
    cJSON_AddStringToObject(s,"artist",phone ? track.artist:"");
    cJSON_AddStringToObject(s,"album",phone ? track.album:"");
    cJSON_AddNumberToObject(s,"pos",phone ? round(track.pos/100.)/10:0);
    cJSON_AddNumberToObject(s,"dur",phone ? round(track.dur/100.)/10:0);
    cJSON_AddItemToObject(s,"eq",cJSON_CreateIntArray(eq,5));
    cJSON_AddNumberToObject(s,"eqmax",EQ_MOST);
    cJSON_AddNumberToObject(s,"lbass",bass);
    const drivers_t *own = &drivers.set[drivers.now];
    cJSON_AddItemToObject(s,"drv",cJSON_CreateIntArray((const int[]){own->db[0],own->db[1]},2));
    cJSON_AddBoolToObject(s,"drvauto",own->clamped);
    cJSON_AddNumberToObject(s,"clamps",drivers.clamps);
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
    if (gauged) {
        const int values[] = {lroundf(power.offer_volts*1000),lroundf(power.offer_amps*1000),
                              lroundf(power.fuse*1000),lroundf(power.most*1000),volume_percent(power.ceiling),power.cuts};
        cJSON_AddItemToObject(s,"power",cJSON_CreateIntArray(values,6));
    }
    char json[1024], patch[128], full[1024];
    bool complete = cJSON_PrintPreallocated(s,full,sizeof full,false);
    // Leave room for the newline in a 512-byte ATT long read. The app reads the state once and
    // then asks for all of it with sync, so what doesn't fit is only a moment late.
    if (cJSON_PrintPreallocated(s,json,sizeof json,false) && strlen(json)>511) cJSON_DeleteItemFromObject(s,"ctl");
    const char *fields[] = {"album","artist","title"};
    for (int i=0; i<3; i++) {
        if (cJSON_PrintPreallocated(s,json,sizeof json,false) && strlen(json)<=511) break;
        cJSON *field = cJSON_GetObjectItemCaseSensitive(s,fields[i]);
        if (cJSON_IsString(field)) cJSON_SetValuestring(field,"");
    }
    // What the Mac's tool needs stays: the version, the nonce, and what it asked to see.
    const char *later[] = {"ctldel","who","sweep","fs","xo","eqmax","lbass","clamps","drvauto","drv","eq","pos","dur"};
    for (int i=0; i<sizeof later/sizeof *later; i++) {
        if (cJSON_PrintPreallocated(s,json,sizeof json,false) && strlen(json)<=511) break;
        cJSON_DeleteItemFromObjectCaseSensitive(s,later[i]);
    }
    if (cJSON_PrintPreallocated(s,json,sizeof json,false)) {
        if (telemetry_only && power.ok) {
            snprintf(patch,sizeof patch,"{\"v\":%.2f,\"i\":%.2f,\"ipk\":%.2f,\"pos\":%.3f}",
                     power.volts,power.amps,power.peak,phone ? track.pos/1000. : 0.0);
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

static void keep(const char *key, const void *value, size_t size)
{
    if (nvs_set_blob(nvs,key,value,size) != ESP_OK || nvs_commit(nvs) != ESP_OK)
        ESP_LOGE("settings","NVS write failed");
}

static void save_wiring(void)
{
    save_at = 0;
    keep("wiring1",&wiring,sizeof wiring);
}

// The EQ, the bass, and stereo or mono, a second after the last change.
static void change_sound(void) { sound_at = esp_timer_get_time()+1000000; }

static void save_sound(void)
{
    sound_at = 0;
    int8_t tone[6] = {eq[0],eq[1],eq[2],eq[3],eq[4],bass};
    keep("tone1",tone,sizeof tone);
    if (output != TWO_WAY) layout.mono = output == MONO; // two-way is in the wiring
    keep("layout1",&layout,sizeof layout);
}

static void remember_sound(void)
{
    int8_t tone[6];
    size_t size = sizeof tone;
    if (nvs_get_blob(nvs,"tone1",tone,&size) == ESP_OK && size == sizeof tone) {
        for (int i=0; i<5; i++) eq[i] = tone[i] < -EQ_MOST ? -EQ_MOST : tone[i] > EQ_MOST ? EQ_MOST : tone[i];
        if (tone[5] >= 0 && tone[5] <= 100) bass = tone[5];
    }
    bool stereo = gpio_get_level(STEREO_SEL);
    size = sizeof layout;
    if (nvs_get_blob(nvs,"layout1",&layout,&size) != ESP_OK || size != sizeof layout ||
        layout.stereo_switch != stereo) {
        layout.mono = !stereo;
        layout.stereo_switch = stereo;
    }
    output = wiring.two_way ? TWO_WAY : layout.mono ? MONO : STEREO;
}

static void save_drivers(void)
{
    driver_at = 0;
    keep("drivers1",&drivers,sizeof drivers);
}

static void remember_drivers(void)
{
    size_t size = sizeof drivers;
    if (nvs_get_blob(nvs,"drivers1",&drivers,&size) != ESP_OK || size != sizeof drivers ||
        drivers.now >= DRIVER_SETS) memset(&drivers,0,sizeof drivers);
    for (int i=0; i<DRIVER_SETS; i++) for (int side=0; side<2; side++)
        drivers.set[i].db[side] = driver_db(drivers.set[i].db[side]);
}

// Follows the power supply, and lowers the speakers' levels when the music is too much for it.
static void watch_drivers(void)
{
    static int64_t moved_at, clamp_at;
    static int fits = TOP;
    int64_t now = esp_timer_get_time();
    int set = power.most > 0 ? driver_set(power.most) : drivers.now, fit = power_fits();
    if (set != drivers.now) {
        // Only once the limit has stayed there. Until then the limiter is enough.
        clamp_at = 0;
        if (!moved_at) moved_at = now+1000000;
        if (now < moved_at) return;
        moved_at = 0;
        driver_move(drivers.set,drivers.now,set);
        drivers.now = set;
        driver_at = now+1000000;
        apply();
        return;
    }
    moved_at = 0;
    if (!on || measuring) { // the sweep has to keep its level to the end
        clamp_at = 0;
        return;
    }
    if (fit < TOP && !clamp_at) {
        // The limiter holds the sound down for longer than this. So the whole passage counts.
        clamp_at = now+1000000;
        fits = TOP;
    }
    if (!clamp_at) return;
    if (fit < fits) fits = fit;
    if (now < clamp_at) return;
    clamp_at = 0;
    drivers_t *own = &drivers.set[set];
    int level = driver_level(volume_level(volume),driver_top(own->db,output,speaker));
    if (!driver_clamp(own,output,speaker,level,fits)) return;
    drivers.clamps++;
    driver_at = now+1000000;
    ESP_LOGI("power","speakers down to %d and %d dB",own->db[0],own->db[1]);
    apply();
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

// The speaker's address as "ac:bf:71:00:11:22", from the phone Z_UI runs on.
static bool address(const char *s, uint8_t out[ADDRESS])
{
    unsigned v[ADDRESS];
    char rest;
    if (!s || sscanf(s,"%2x:%2x:%2x:%2x:%2x:%2x%c",v,v+1,v+2,v+3,v+4,v+5,&rest) != ADDRESS) return false;
    for (int i=0; i<ADDRESS; i++) out[i] = v[i];
    return true;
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
    if (!strcmp(cmd,"power")) gauged = true;
    if (!strcmp(cmd,"phone")) {
        const char *id = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(root,"id"));
        uint8_t at[ADDRESS];
        bool there = address(cJSON_GetStringValue(v),at);
        if (id) phones_hello(strtoul(id,NULL,16),there ? at : NULL);
        return;
    }
    if (!strcmp(cmd,"link")) {
        phones_call();
        return;
    }
    if (!strcmp(cmd,"on") && cJSON_IsBool(v)) {
        if (cJSON_IsTrue(v)) wake();
        else if (on) resume.on = false, standby(false);
        return;
    }
    if (!on || !strcmp(cmd,"sync") || !strcmp(cmd,"nonce") || !strcmp(cmd,"load") || !strcmp(cmd,"power")) return;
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
        change_sound();
    } else if (!strcmp(cmd,"spk") && cJSON_IsString(v)) {
        if (strcmp(v->valuestring,"a") && strcmp(v->valuestring,"b")) return;
        speaker = v->valuestring[0] == 'b';
        if (nvs_set_u8(nvs,"speaker1",speaker) != ESP_OK || nvs_commit(nvs) != ESP_OK)
            ESP_LOGE("settings","NVS write failed");
    } else if (!strcmp(cmd,"xo") && number(v)) {
        wiring.crossover = clamp(v,CROSSOVER_MIN,CROSSOVER_MAX);
        save_at = esp_timer_get_time()+1000000; // once the wheel is still
    } else if (!strcmp(cmd,"eq") && cJSON_IsArray(v) && cJSON_GetArraySize(v)==5) {
        int values[5];
        for (int i=0; i<5; i++) {
            cJSON *band = cJSON_GetArrayItem(v,i);
            if (!number(band)) return;
            values[i] = clamp(band,-EQ_MOST,EQ_MOST);
        }
        memcpy(eq,values,sizeof eq);
        change_sound();
    } else if (!strcmp(cmd,"lbass") && number(v)) {
        bass = clamp(v,0,100);
        change_sound();
    } else if (!strcmp(cmd,"drv") && cJSON_IsArray(v) && cJSON_GetArraySize(v)==2) {
        cJSON *a = cJSON_GetArrayItem(v,0), *b = cJSON_GetArrayItem(v,1);
        if (!number(a) || !number(b)) return;
        drivers.set[drivers.now] = (drivers_t){.db={clamp(a,DRIVER_LEAST,0),clamp(b,DRIVER_LEAST,0)},.used=1};
        driver_at = esp_timer_get_time()+1000000;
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
        if (on) { standby(false); return; }
        on = gpio_get_level(FUSE_FAULT_N);
    } else if (!on) return;
    // Smaller steps where each one is a bigger change to the ear.
    else if (a == LOUDER) volume = volume > 95 ? 100 : volume < 20 ? volume+2 : volume+5;
    else if (a == QUIETER) volume = volume < 2 ? 0 : volume <= 20 ? volume-2 : volume-5;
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
    if (nvs_get_u8(nvs,"speaker1",&speaker) != ESP_OK || speaker > 1) speaker = 0;
    phones_init(nvs);
    remember_resume();
    ESP_LOGI("boot","PSRAM %u bytes",(unsigned)esp_psram_get_size());
    gpio_config_t keys = {.mode=GPIO_MODE_INPUT,.pin_bit_mask=
        (1ULL<<KEY_POWER)|(1ULL<<KEY_INPUT)|(1ULL<<BAT_MODE_N)|(1ULL<<STEREO_SEL)|(1ULL<<FUSE_FAULT_N)|
        (1ULL<<USB_PRESENT)};
    ESP_ERROR_CHECK(gpio_config(&keys));
    remember_sound();
    remember_drivers();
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
            has_stage = asked = watched = gauged = false;
            measuring = 0;
            phones_gone();
            apply();
        }
        linked = ble_connected();
        if ((on || leave_by) && (!gpio_get_level(FUSE_FAULT_N) || audio_failed())) standby(true);
        if (leave_by && (audio_left() || esp_timer_get_time() >= leave_by)) { leave_by = 0; apply(); }
        if (resume.on && !trial && !update_active()) wake(); // the new firmware has proved itself
        button(buttons_sample(&buttons,now,!gpio_get_level(KEY_POWER),!gpio_get_level(KEY_INPUT)));
        if (armed != (update_armed() || update_active())) {
            armed = update_armed() || update_active();
            glow();
        }
        if (!update_active()) {
            if (layout.stereo_switch != gpio_get_level(STEREO_SEL)) {
                layout.stereo_switch = !layout.stereo_switch;
                if (output != TWO_WAY) output = layout.stereo_switch ? STEREO : MONO;
                change_sound();
                apply();
            }
            if (measuring && audio_sweep_done()) { measuring = 0; apply(); }
            bool meter_tick = now-last_meter >= 500;
            if (meter_tick) {
                last_meter = now;
                float most = power.most;
                power = power_read();
                if (power.most != most) dirty = true;
            }
            if (phones_poll(on && input == BLUETOOTH)) dirty = true;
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
            if (sound_at && esp_timer_get_time() >= sound_at) save_sound();
            watch_drivers();
            if (driver_at && esp_timer_get_time() >= driver_at) save_drivers();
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
