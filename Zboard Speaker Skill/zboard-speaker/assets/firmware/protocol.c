// Runs a firmware's real main/main.c on a computer and talks to it as Z_UI does. scripts/firmware.py builds and runs it.
//
//     protocol first FILE    a new update starts for the first time. Its settings go to FILE, as to the board's flash
//     protocol again FILE    the power was off in between
//     protocol stuck         Bluetooth doesn't start. The board has to go back to the firmware it had
//
// The firmware runs in a thread of its own, one at a time with this one, on a clock that only moves when it waits.
// A project can add checks of its own in firmware/tests/custom.c: `void custom(void)`, with protocol.h's tell(), heard() and OK().
#include "protocol.h"
#include "board.h"
#include "drivers.h"
#include "phones.h"
#include "power.h"
#include "volume.h"
#include "speaker.h"
#include <math.h>
#include <pthread.h>
#include <string.h>

int checks, faults;
static int own; // of these, the project's
void app_main(void);

// The clock and the hand-over between the two threads
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t turn = PTHREAD_COND_INITIALIZER;
static bool board_runs;
static int64_t now_us = 1000000, until_us;
int64_t esp_timer_get_time(void) { return now_us; }
void vTaskDelay(TickType_t ticks)
{
    now_us += ticks*1000;
    if (now_us < until_us) return;
    pthread_mutex_lock(&lock);
    board_runs = false;
    pthread_cond_broadcast(&turn);
    while (!board_runs) pthread_cond_wait(&turn,&lock);
    pthread_mutex_unlock(&lock);
}
static void *board(void *unused)
{
    (void)unused;
    pthread_mutex_lock(&lock);
    while (!board_runs) pthread_cond_wait(&turn,&lock);
    pthread_mutex_unlock(&lock);
    app_main();
    puts("FAIL  app_main() returned");
    exit(1);
}
void run(int ms)
{
    pthread_mutex_lock(&lock);
    until_us = now_us+(int64_t)ms*1000;
    board_runs = true;
    pthread_cond_broadcast(&turn);
    while (board_runs) pthread_cond_wait(&turn,&lock);
    pthread_mutex_unlock(&lock);
}

// The flash
typedef struct { char key[16]; uint32_t size; uint8_t data[512]; } entry_t;
static entry_t flash[64];
static entry_t *entry(const char *key, bool make)
{
    if (strlen(key) > 15) { printf("FAIL  the NVS key %s has more than 15 letters\n",key); exit(1); }
    for (int i=0; i<64; i++) if (!strcmp(flash[i].key,key)) return &flash[i];
    for (int i=0; make && i<64; i++) if (!*flash[i].key) { strcpy(flash[i].key,key); return &flash[i]; }
    return NULL;
}
esp_err_t nvs_flash_init(void) { return ESP_OK; }
esp_err_t nvs_open(const char *space, int mode, nvs_handle_t *out) { (void)space; (void)mode; *out = 1; return ESP_OK; }
esp_err_t nvs_commit(nvs_handle_t h) { (void)h; return ESP_OK; }
esp_err_t nvs_get_blob(nvs_handle_t h, const char *key, void *out, size_t *size)
{
    (void)h;
    entry_t *e = entry(key,false);
    if (!e) return ESP_ERR_NVS_NOT_FOUND;
    if (out && *size < e->size) return ESP_FAIL;
    if (out) memcpy(out,e->data,e->size);
    *size = e->size;
    return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t h, const char *key, const void *value, size_t size)
{
    (void)h;
    entry_t *e = entry(key,true);
    if (!e || size > sizeof e->data) return ESP_FAIL;
    memcpy(e->data,value,e->size = size);
    return ESP_OK;
}
esp_err_t nvs_get_str(nvs_handle_t h, const char *key, char *out, size_t *size) { return nvs_get_blob(h,key,out,size); }
esp_err_t nvs_set_str(nvs_handle_t h, const char *key, const char *value) { return nvs_set_blob(h,key,value,strlen(value)+1); }
esp_err_t nvs_get_u8(nvs_handle_t h, const char *key, uint8_t *out) { size_t n = 1; return nvs_get_blob(h,key,out,&n); }
esp_err_t nvs_set_u8(nvs_handle_t h, const char *key, uint8_t value) { return nvs_set_blob(h,key,&value,1); }
esp_err_t nvs_get_i32(nvs_handle_t h, const char *key, int32_t *out) { size_t n = 4; return nvs_get_blob(h,key,out,&n); }
esp_err_t nvs_set_i32(nvs_handle_t h, const char *key, int32_t value) { return nvs_set_blob(h,key,&value,4); }
esp_err_t nvs_erase_key(nvs_handle_t h, const char *key)
{
    (void)h;
    entry_t *e = entry(key,false);
    if (!e) return ESP_ERR_NVS_NOT_FOUND;
    memset(e,0,sizeof *e);
    return ESP_OK;
}

// The rest of the board, as main.c sees it
static bool pressed[64], starts = true, trial = true, connected, updating;
static int kept, dropped, armed, hellos, calls, keys, sent;
static track_t song = {.rate=44100,.linked=true};
static mix_t mix;
static int level;
static const char *who = "this", *whose = "";
static bool fits = true; // the full state, in the buffers it goes through
static char reads[8192], line[8192];
esp_err_t gpio_config(const gpio_config_t *c) { (void)c; return ESP_OK; }
int gpio_get_level(int pin) { return !pressed[pin]; } // every input that main.c reads is quiet when high
esp_err_t gpio_set_level(int pin, uint32_t on) { (void)pin; (void)on; return ESP_OK; }
const esp_app_desc_t *esp_app_get_description(void)
{
    static const esp_app_desc_t d = {"2026.1229.99-a-long-speaker-n",PROJECT};
    return &d;
}
size_t heap_caps_get_free_size(uint32_t caps) { (void)caps; return 200*1024; }
size_t esp_psram_get_size(void) { return 16*1024*1024; }
const esp_partition_t *esp_ota_get_running_partition(void) { static esp_partition_t p; return &p; }
esp_err_t esp_ota_get_state_partition(const esp_partition_t *p, esp_ota_img_states_t *state)
{
    (void)p;
    *state = trial ? ESP_OTA_IMG_PENDING_VERIFY : ESP_OTA_IMG_VALID;
    return ESP_OK;
}
esp_err_t esp_ota_mark_app_valid_cancel_rollback(void) { kept++; return ESP_OK; }
esp_err_t esp_ota_mark_app_invalid_rollback_and_reboot(void) { dropped++; return ESP_OK; }
void audio_init(void) {}
bool audio_line_present(void) { return true; }
bool audio_apply(const mix_t *next, int now, int chimes) { (void)chimes; mix = *next; level = now; return true; }
bool audio_failed(void) { return false; }
bool audio_sweep_done(void) { return false; }
void audio_lights(const scene_t *next) { (void)next; }
void audio_chime(int chime) { (void)chime; }
void audio_leave(bool leaving) { (void)leaving; }
bool audio_left(void) { return true; }
load_t audio_load(void) { return (load_t){.sum=1100,.hops=100,.peak=14}; }
void usb_init(void) {}
bool usb_ready(void) { return true; }
void usb_listen(bool on) { (void)on; }
int usb_poll(void) { return -1; }
void usb_volume(int volume) { (void)volume; }
void classic_init(void) {}
track_t classic_poll(bool tick, int *remote) { (void)tick; *remote = -1; return song; }
void classic_volume(int value) { (void)value; }
void classic_key(uint8_t key) { keys = key; }
bool classic_peer(uint8_t address[ADDRESS], char name[NAME]) { (void)address; (void)name; return false; }
void classic_join(const uint8_t address[ADDRESS]) { (void)address; }
void classic_address(uint8_t own[ADDRESS]) { memset(own,0,ADDRESS); }
void phones_init(nvs_handle_t store) { (void)store; }
void phones_hello(uint32_t app, const uint8_t *speaker) { (void)speaker; hellos += app == 0x7f3a09c1; }
void phones_gone(void) {}
void phones_call(void) { calls++; }
bool phones_poll(bool wanted) { (void)wanted; return false; }
const char *phones_state(void) { return who; }
const char *phones_name(void) { return whose; }
int power_fits(void) { return TOP; }
power_t power_read(void)
{
    return (power_t){.ok=true,.volts=15.04f,.amps=1.23f,.peak=1.87f,.offer_volts=15,.offer_amps=2.25f,.fuse=3,.most=2.1f,.ceiling=TOP};
}
void ble_init(void) {}
void ble_poll(void) {}
bool ble_ready(void) { return starts; }
bool ble_connected(void) { return connected; }
bool update_nonce(char hex[33]) { strcpy(hex,"00112233445566778899aabbccddeeff"); return true; }
bool update_trusts(void) { return false; }
void update_abort(void) {}
bool update_active(void) { return updating; }
void update_arm(void) { armed++; }
bool update_armed(void) { return false; }
void update_poll(void) {}
static cJSON *shown; // what the app has on its screen, from every message of the board so far
static void show(void)
{
    cJSON *news = cJSON_Parse(line), *v;
    if (!shown) shown = cJSON_CreateObject();
    while (news && (v = cJSON_DetachItemFromArray(news,0))) {
        cJSON_DeleteItemFromObjectCaseSensitive(shown,v->string);
        cJSON_AddItemToObject(shown,v->string,v);
    }
    cJSON_Delete(news);
}
void ble_publish(const char *json, const char *patch) // as main/ble.c does it, with its buffers
{
    sent++;
    fits = patch && strlen(patch)+2 <= BLE_BUFFER;
    if (strlen(json)+2 > BLE_BUFFER) { reads[0] = 0; return; }
    snprintf(reads,sizeof reads,"%s",json);
    snprintf(line,sizeof line,"%s",patch && strlen(patch)+2 <= BLE_BUFFER ? patch : json);
    show();
}

// What Z_UI sees
static cJSON *seen;
cJSON *now_state(void)
{
    cJSON_Delete(seen);
    cJSON *root = cJSON_CreateObject();
    cJSON_AddStringToObject(root,"cmd","sync");
    char *text = cJSON_PrintUnformatted(root);
    command(text);
    free(text);
    cJSON_Delete(root);
    run(10);
    return seen = cJSON_Parse(line);
}
cJSON *tell(const char *text)
{
    command(text);
    run(10);
    cJSON_Delete(seen);
    return seen = cJSON_Parse(line);
}
cJSON *heard(int ms)
{
    run(ms);
    cJSON_Delete(seen);
    return seen = cJSON_Duplicate(shown,true);
}
cJSON *key(const char *name) { return cJSON_GetObjectItemCaseSensitive(seen,name); }
double num(const char *name) { cJSON *v = key(name); return cJSON_IsNumber(v) ? v->valuedouble : NAN; }
bool yes(const char *name) { return cJSON_IsTrue(key(name)); }
bool no(const char *name) { return cJSON_IsFalse(key(name)); }
bool text(const char *name, const char *want) { cJSON *v = key(name); return cJSON_IsString(v) && !strcmp(v->valuestring,want); }
bool list(const char *name, int n, const int *want)
{
    cJSON *v = key(name);
    if (!cJSON_IsArray(v) || cJSON_GetArraySize(v) != n) return false;
    for (int i=0; i<n; i++) if (cJSON_GetArrayItem(v,i)->valueint != want[i]) return false;
    return true;
}
cJSON *control(const char *id)
{
    cJSON *c;
    cJSON_ArrayForEach(c,key("ctl")) {
        cJSON *i = cJSON_GetObjectItemCaseSensitive(c,"id");
        if (cJSON_IsString(i) && !strcmp(i->valuestring,id)) return c;
    }
    return NULL;
}
cJSON *value_of(const char *id) { return cJSON_GetObjectItemCaseSensitive(control(id),"value"); }

static void whole_state(void)
{
    if (!fits) {
        SAY(false,"the full state doesn't fit its %d bytes any more. Take a control out, or raise `json` and `full` in publish() and `latest` and `snapshot` in ble.c",BLE_BUFFER);
        return;
    }
    static const char *const kinds[] = {"text","number","switch","list"};
    static const struct { const char *name; int kind; } keys[] = {
        {"name",0},{"fw",0},{"in",0},{"ch",0},{"src",0},{"spk",0},{"aud",0},{"title",0},{"artist",0},{"album",0},{"who",0},
        {"vol",1},{"led",1},{"chime",1},{"ways",1},{"xo",1},{"v",1},{"i",1},{"ipk",1},{"imax",1},{"pos",1},{"dur",1},{"eqmax",1},
        {"lbass",1},{"clamps",1},{"fs",1},{"sweep",1},{"meas",1},
        {"on",2},{"sw",2},{"play",2},{"drvauto",2},{"karaoke",2},{"cal",2},{"calon",2},{"rel",2},
        {"avail",3},{"eq",3},{"drv",3},{"ctl",3}};
    for (unsigned i=0; i<sizeof keys/sizeof *keys; i++) {
        cJSON *v = key(keys[i].name);
        bool right = keys[i].kind == 0 ? cJSON_IsString(v) : keys[i].kind == 1 ? cJSON_IsNumber(v) :
                     keys[i].kind == 2 ? cJSON_IsBool(v) : cJSON_IsArray(v);
        SAY(right,"the state needs `%s`, a %s (§4)",keys[i].name,kinds[keys[i].kind]);
    }
    OK(no("rel"),"`rel` has to be false, or Z_UI puts the official firmware back by itself (firmware.md)");
}

static void controls(void)
{
    static char ids[32][32];
    int n = 0;
    cJSON *c;
    cJSON_ArrayForEach(c,key("ctl")) {
        cJSON *id = cJSON_GetObjectItemCaseSensitive(c,"id"), *type = cJSON_GetObjectItemCaseSensitive(c,"type"),
              *name = cJSON_GetObjectItemCaseSensitive(c,"name"), *value = cJSON_GetObjectItemCaseSensitive(c,"value");
        if (!cJSON_IsString(id) || !cJSON_IsString(type) || !cJSON_IsString(name) || strlen(id->valuestring) > 31) {
            OK(false,"every control needs `id`, `type` and `name` (§9)");
            continue;
        }
        for (int i=0; i<n; i++) SAY(strcmp(ids[i],id->valuestring),"two controls are called `%s`",ids[i]);
        bool button = !strcmp(type->valuestring,"button"), toggle = !strcmp(type->valuestring,"toggle"), slider = !strcmp(type->valuestring,"slider");
        SAY(button || toggle || slider,"control `%s`: Z_UI doesn't know the type `%s`",id->valuestring,type->valuestring);
        SAY(button || (toggle && cJSON_IsBool(value)) || (slider && cJSON_IsNumber(value) && value->valuedouble >= 0 && value->valuedouble <= 100),
            "control `%s` needs a `value`: true or false for a toggle, 0 to 100 for a slider",id->valuestring);
        SAY(strlen(name->valuestring) && strlen(name->valuestring) <= 22,"control `%s`: a name of 1 to 22 letters fits its row",id->valuestring);
        if (n < 32) strcpy(ids[n++],id->valuestring);
    }
    // Each one does what the app tells it, and says so.
    for (int i=0; i<n; i++) {
        char out[160];
        cJSON *now = value_of(ids[i]);
        const char *kind = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(control(ids[i]),"type"));
        if (!kind || !now) continue;
        if (!strcmp(kind,"toggle")) {
            bool want = !cJSON_IsTrue(now);
            for (int k=0; k<2; k++, want = !want) {
                snprintf(out,sizeof out,"{\"cmd\":\"ctl\",\"id\":\"%s\",\"value\":%s}",ids[i],want ? "true" : "false");
                tell(out);
                SAY(cJSON_IsBool(value_of(ids[i])) && cJSON_IsTrue(value_of(ids[i])) == want,"control `%s` didn't switch %s",ids[i],want ? "on" : "off");
            }
        } else if (!strcmp(kind,"slider")) {
            int back = now->valueint;
            static const int to[] = {35,0,100,250,-40};
            for (int k=0; k<5; k++) {
                snprintf(out,sizeof out,"{\"cmd\":\"ctl\",\"id\":\"%s\",\"value\":%d}",ids[i],to[k]);
                tell(out);
                int want = to[k] > 100 ? 100 : to[k] < 0 ? 0 : to[k];
                SAY(cJSON_IsNumber(value_of(ids[i])) && value_of(ids[i])->valueint == want,"control `%s` was set to %d and should now say %d",ids[i],to[k],want);
            }
            snprintf(out,sizeof out,"{\"cmd\":\"ctl\",\"id\":\"%s\",\"value\":%d}",ids[i],back);
            tell(out);
        }
    }
}

// The louder it plays, the higher the low-cut, and never less than the speaker needs.
static void protection(void)
{
    static const uint8_t table[] = BASS_GUARD;
    if (!table[0]) return;
    OK(control("guard"),"the bass protection has no switch in the app");
    tell("{\"cmd\":\"ctl\",\"id\":\"guard\",\"value\":true}");
    int before = -1;
    bool rises = true, enough = true;
    for (int v=0; v<=100; v+=5) {
        char out[64];
        snprintf(out,sizeof out,"{\"cmd\":\"vol\",\"value\":%d}",v);
        tell(out);
        int top = driver_top(mix.driver,mix.output,mix.speaker);
        if (mix.output == TWO_WAY) top = mix.driver[0];
        float under = (TOP-driver_level(volume_level(v),top))/2.f-dsp_boost(&mix); // dB under full output
        int step = under <= 0 ? 0 : (int)(under/3);
        int need = step < (int)sizeof table ? table[step] : 0;
        rises = rises && mix.low_cut >= before;
        enough = enough && mix.low_cut >= need;
        before = mix.low_cut;
    }
    OK(rises && enough && before > 0,"the low-cut doesn't rise with the volume as BASS_GUARD in speaker.h asks for");
    tell("{\"cmd\":\"ctl\",\"id\":\"guard\",\"value\":false}");
    OK(mix.low_cut == 0,"the bass protection stays on when it is switched off");
    tell("{\"cmd\":\"ctl\",\"id\":\"guard\",\"value\":true}");
}

static void first(void)
{
    run(100);
    OK(sent,"nothing was published after the start");
    connected = true;
    now_state();
    OK(seen,"the answer to `sync` isn't JSON");
    whole_state();
    OK(no("on"),"the board has to start in standby");
    run(7000);
    OK(kept == 1 && !dropped,"the new firmware has to confirm itself about 5 s after an update, or the board goes back to the old one");

    // The speaker's own values come with the first start.
    static const int tone[5] = SPEAKER_EQ, levels[2] = SPEAKER_LEVELS;
    now_state();
    if (SPEAKER_ID[0]) {
        OK(list("eq",5,tone),"the EQ doesn't start as speaker.h has it");
        OK(list("drv",2,levels),"the speakers' levels don't start as speaker.h has them");
        OK(text("ch",SPEAKER_OUTPUT == STEREO ? "stereo" : "mono") && num("ways") == (SPEAKER_OUTPUT == TWO_WAY ? 2 : 1),"the outputs don't start as speaker.h has them");
        if (SPEAKER_OUTPUT == TWO_WAY) OK(num("xo") == SPEAKER_CROSSOVER && mix.crossover == SPEAKER_CROSSOVER,"the crossover doesn't start as speaker.h has it");
    }

    tell("{\"cmd\":\"on\",\"value\":true}");
    if (!fits) { whole_state(); return; }
    OK(yes("on") && mix.active,"`on` doesn't switch the board on (§5)");
    controls();
    protection();

    tell("{\"cmd\":\"vol\",\"value\":37}");      OK(num("vol") == 37 && level == volume_level(37),"`vol` (§5)");
    tell("{\"cmd\":\"vol\",\"value\":400}");     OK(num("vol") == 100,"`vol` has to stop at 100");
    tell("{\"cmd\":\"vol\",\"value\":-3}");      OK(num("vol") == 0,"`vol` has to stop at 0");
    tell("{\"cmd\":\"vol\",\"value\":\"loud\"}"); OK(num("vol") == 0,"`vol` took a word for a number");
    tell("{\"cmd\":\"vol\",\"value\":42}");
    tell("{\"cmd\":\"led\",\"value\":61}");      OK(num("led") == 61,"`led` (§5)");
    tell("{\"cmd\":\"chime\",\"value\":20}");    OK(num("chime") == 20,"`chime` (§5)");
    tell("{\"cmd\":\"lbass\",\"value\":35}");    OK(num("lbass") == 35,"`lbass` (§5)");
    tell("{\"cmd\":\"eq\",\"value\":[4,-2,0,6,-24]}");
    OK(list("eq",5,(const int[]){4,-2,0,6,-24}) && mix.eq[3] == 6,"`eq` (§5)");
    tell("{\"cmd\":\"eq\",\"value\":[4,-2,0,60,-24]}");
    OK(list("eq",5,(const int[]){4,-2,0,24,-24}),"`eq` has to stop at `eqmax`");
    tell("{\"cmd\":\"drv\",\"value\":[-7,-9]}");
    OK(list("drv",2,(const int[]){-7,-9}) && no("drvauto") && mix.driver[0] == -7,"`drv` (§5)");
    tell("{\"cmd\":\"drv\",\"value\":[5,-90]}"); OK(list("drv",2,(const int[]){0,-30}),"`drv` has to stay from -30 to 0 dB");
    tell("{\"cmd\":\"drv\",\"value\":[-7,-9]}");
    tell("{\"cmd\":\"xo\",\"value\":2500}");     OK(num("xo") == 2500 && mix.crossover == 2500,"`xo` (§5)");
    tell("{\"cmd\":\"xo\",\"value\":300}");      OK(num("xo") == 1000,"`xo` has to stay at 1000 Hz or more, or the tweeter gets bass");
    tell("{\"cmd\":\"xo\",\"value\":2500}");
    tell("{\"cmd\":\"ch\",\"value\":\"stereo\",\"ways\":1}"); OK(text("ch","stereo") && mix.output == STEREO,"`ch` stereo (§5)");
    tell("{\"cmd\":\"ch\",\"value\":\"mono\",\"ways\":1}");   OK(text("ch","mono") && num("ways") == 1 && mix.output == MONO,"`ch` mono (§5)");
    tell("{\"cmd\":\"spk\",\"value\":\"b\"}");   OK(text("spk","b") && mix.speaker == 1,"`spk` (§5)");
    tell("{\"cmd\":\"spk\",\"value\":\"a\"}");
    tell("{\"cmd\":\"ch\",\"value\":\"mono\",\"ways\":2}");   OK(num("ways") == 2 && mix.output == TWO_WAY,"`ch` with `ways` 2 (§5)");
    tell("{\"cmd\":\"ch\",\"value\":\"stereo\"}");
    OK(num("ways") == 2 && mix.output == TWO_WAY,"in two-way, a `ch` without `ways` has to be ignored: it could send bass to a tweeter (§5)");
    tell("{\"cmd\":\"karaoke\",\"value\":true}"); OK(yes("karaoke") && mix.stem == BACKING,"`karaoke` (§5)");
    tell("{\"cmd\":\"karaoke\",\"value\":false}"); OK(no("karaoke") && mix.stem == ORIGINAL,"`karaoke` off (§5)");
    for (int i=0; i<3; i++) {
        static const char *const to[] = {"line","usb","bt"};
        char out[64];
        snprintf(out,sizeof out,"{\"cmd\":\"in\",\"value\":\"%s\"}",to[i]);
        tell(out);
        SAY(text("in",to[i]),"`in` with `%s` (§5)",to[i]);
    }
    tell("{\"cmd\":\"play\"}");  OK(keys == ESP_AVRC_PT_CMD_PLAY,"`play` (§5)");
    tell("{\"cmd\":\"pause\"}"); OK(keys == ESP_AVRC_PT_CMD_PAUSE,"`pause` (§5)");
    tell("{\"cmd\":\"next\"}");  OK(keys == ESP_AVRC_PT_CMD_FORWARD,"`next` (§5)");
    tell("{\"cmd\":\"prev\"}");  OK(keys == ESP_AVRC_PT_CMD_BACKWARD,"`prev` (§5)");
    tell("{\"cmd\":\"phone\",\"id\":\"7f3a09c1\",\"value\":\"ac:bf:71:00:11:22\"}"); OK(hellos == 1,"`phone` (§5)");
    tell("{\"cmd\":\"link\"}");  OK(calls == 1,"`link` (§5)");
    tell("{\"cmd\":\"nonce\"}"); OK(cJSON_IsString(key("nonce")),"`nonce` (§10)");
    tell("{\"cmd\":\"load\"}");  OK(cJSON_GetArraySize(key("load")) == 4,"`load` (§5)");
    tell("{\"cmd\":\"power\"}"); OK(cJSON_GetArraySize(key("power")) == 6,"`power`");
    tell("{\"cmd\":\"measure\",\"value\":1}"); OK(num("meas") == 1 && mix.measure == 1,"`measure` (§8)");
    tell("{\"cmd\":\"measure\",\"value\":0}"); OK(num("meas") == 0,"`measure` 0 (§8)");
    tell("{\"cmd\":\"calset\",\"pre\":-1.5,\"value\":[[92,4.32,-6.1],[260,2.1,4.8]]}");
    tell("{\"cmd\":\"calkeep\"}"); OK(yes("cal") && yes("calon") && mix.correction.n == 2,"`calset` and `calkeep` (§8)");
    tell("{\"cmd\":\"calon\",\"value\":false}"); OK(no("calon") && !mix.correction.n,"`calon` (§8)");
    tell("{\"cmd\":\"calon\",\"value\":true}");

    // Nonsense changes nothing and doesn't stop the board.
    static const char *const rubbish[] = {"","{","{}","[]","null","{\"cmd\":5}","{\"cmd\":\"later\"}","{\"cmd\":\"ctl\"}",
        "{\"cmd\":\"ctl\",\"id\":\"no such thing\",\"value\":1}","{\"cmd\":\"eq\",\"value\":[1,2]}","{\"cmd\":\"calset\"}",
        "{\"cmd\":\"vol\",\"value\":[[[[[[1]]]]]]}"};
    for (unsigned i=0; i<sizeof rubbish/sizeof *rubbish; i++) tell(rubbish[i]);
    now_state();
    OK(num("vol") == 42 && list("eq",5,(const int[]){4,-2,0,24,-24}),"a line that makes no sense changed a setting");

    // The longest state there can be still reaches the app: 511 bytes when it is read, and all of it after `sync`.
    connected = false; // and with that, what only the Mac's tool asks for is out of it again
    run(20);
    connected = true;
    snprintf(song.title,sizeof song.title,"\"%0*d\"",46,7);
    snprintf(song.artist,sizeof song.artist,"\"%0*d\"",46,7);
    snprintf(song.album,sizeof song.album,"\"%0*d\"",46,7);
    song.pos = 3599999; song.dur = 3600000; song.playing = true;
    who = "other"; whose = "Somebody's rather long na";
    now_state();
    SAY(!fits || (*reads && strlen(reads) <= 511),"a read of the state is %d bytes long, and 511 fit (§4)",(int)strlen(reads));
    whole_state();
    memset(&song,0,sizeof song); song.rate = 44100; song.linked = true;
    who = "this"; whose = "";

    // Both buttons for 3 seconds let the next firmware in. Nothing else may take their place.
    pressed[KEY_POWER] = pressed[KEY_INPUT] = true;
    run(3200);
    pressed[KEY_POWER] = pressed[KEY_INPUT] = false;
    run(500);
    OK(armed == 1,"SW3 and SW4 held for 3 seconds have to open the update window (§10)");
    now_state();
    bool was = yes("on");
    updating = true;
    update_begins();
    run(20);
    OK(!mix.active,"an update has to put the board in standby (§10)");
    updating = false;
    update_ends(false);
    run(20);
    now_state();
    OK(yes("on") == was,"after an update that failed, the board has to come back as it was (§10)");
    tell("{\"cmd\":\"ctl\",\"id\":\"guard\",\"value\":false}");
#ifdef CUSTOM
    int before = checks;
    custom();
    own = checks-before;
    OK(own,"firmware/tests/custom.c doesn't check anything");
#endif
    run(3000); // whatever waits to be saved
}

static void again(void)
{
    trial = false;
    run(100);
    connected = true;
    now_state();
    OK(seen,"no state after a second start");
    OK(list("eq",5,(const int[]){4,-2,0,24,-24}),"the EQ is forgotten when the power goes, or the speaker's own values come back each time");
    OK(list("drv",2,(const int[]){-7,-9}),"the speakers' levels are forgotten when the power goes");
    OK(text("ch","mono") && num("ways") == 2 && num("xo") == 2500,"two-way and its crossover are forgotten when the power goes. A tweeter could burn out");
    OK(num("lbass") == 35 && num("chime") == 20,"the low-volume bass or the chimes' volume is forgotten");
    OK(yes("cal") && yes("calon"),"the room correction is forgotten");
    if (control("guard")) OK(cJSON_IsFalse(value_of("guard")),"the bass protection's switch is forgotten");
    OK(!kept && !dropped,"a normal start isn't an update");
}

static void stuck(void)
{
    starts = false;
    run(16000);
    OK(!kept && dropped,"without Bluetooth, the board has to go back to the firmware it had after 15 s, or no phone can reach it again");
}

int main(int argc, char **argv)
{
    const char *how = argc > 1 ? argv[1] : "first", *file = argc > 2 ? argv[2] : NULL;
    FILE *f = file && !strcmp(how,"again") ? fopen(file,"rb") : NULL;
    if (f) {
        if (fread(flash,sizeof flash,1,f) != 1) puts("FAIL  could not read the settings back");
        fclose(f);
    }
    pthread_t thread;
    pthread_create(&thread,NULL,board,NULL);
    if (!strcmp(how,"stuck")) stuck();
    else if (f) again();
    else first();
    if (file && !strcmp(how,"first") && (f = fopen(file,"wb"))) {
        fwrite(flash,sizeof flash,1,f);
        fclose(f);
    }
    printf("%s: %d checks, ",how,checks);
    if (own) printf("%d of them your own, ",own);
    printf("%d failed\n",faults);
    exit(faults != 0);
}
