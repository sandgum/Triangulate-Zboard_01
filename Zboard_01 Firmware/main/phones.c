#include "phones.h"
#include "board.h"
#include <string.h>
#include "esp_log.h"
#include "esp_timer.h"

enum { KNOWN = 8, TRIES = 3, APART = 7000000 }; // microseconds between calls. One can take 5 s.
typedef struct { uint32_t app; uint8_t address[ADDRESS]; } phone_t;
static phone_t known[KNOWN]; // the latest first, and no app is 0
static nvs_handle_t nvs;
static uint32_t here; // the app that is connected now
static uint8_t peer[ADDRESS];
static char name[NAME];
static bool linked, was_wanted, asked;
static const char *told = ""; // the state and name that phones_poll last reported
static char told_name[NAME];
static int tries;
static int64_t next_at;

static const phone_t *find(uint32_t app)
{
    for (int i=0; app && i<KNOWN; i++) if (known[i].app == app) return &known[i];
    return NULL;
}

static void remember(uint32_t app, const uint8_t *address)
{
    const phone_t *old = find(app);
    if (old && !memcmp(old->address,address,ADDRESS)) return;
    int at = old ? old-known : KNOWN-1;
    memmove(known+1,known,at*sizeof *known);
    known[0].app = app;
    memcpy(known[0].address,address,ADDRESS);
    if (nvs_set_blob(nvs,"phones1",known,sizeof known) != ESP_OK || nvs_commit(nvs) != ESP_OK)
        ESP_LOGE("settings","NVS write failed");
}

void phones_init(nvs_handle_t store)
{
    nvs = store;
    size_t size = sizeof known;
    if (nvs_get_blob(nvs,"phones1",known,&size) != ESP_OK || size != sizeof known)
        memset(known,0,sizeof known);
}

void phones_hello(uint32_t app, const uint8_t *speaker)
{
    if (!app) return;
    if (here != app) {
        here = app;
        tries = TRIES;
        next_at = 0;
    }
    uint8_t own[ADDRESS];
    classic_address(own);
    linked = classic_peer(peer,name);
    if (linked && speaker && !memcmp(speaker,own,ADDRESS)) remember(app,peer);
}

void phones_gone(void)
{
    here = 0;
    tries = 0;
    asked = false;
}

void phones_call(void)
{
    tries = TRIES;
    next_at = 0;
    asked = true;
}

bool phones_poll(bool wanted)
{
    linked = classic_peer(peer,name);
    if (linked) { // whoever it is, nobody is cut off
        tries = 0;
        next_at = 0;
        asked = false;
    }
    if (wanted && !was_wanted && here && !linked) {
        tries = TRIES;
        next_at = 0;
    }
    was_wanted = wanted;
    int64_t now = esp_timer_get_time();
    const phone_t *phone = find(here);
    if (tries && phone && (wanted || asked) && now >= next_at) {
        tries--;
        next_at = now+APART;
        classic_join(phone->address);
    } else if (!tries && now >= next_at) asked = false;
    const char *state = phones_state();
    bool changed = strcmp(told,state) || strcmp(told_name,name);
    told = state;
    strcpy(told_name,name);
    return changed;
}

const char *phones_state(void)
{
    const phone_t *phone = find(here);
    if (linked) return phone && !memcmp(phone->address,peer,ADDRESS) ? "this" : "other";
    if (!phone) return "pair";
    bool calling = esp_timer_get_time() < next_at || tries;
    return calling && (was_wanted || asked) ? "joining" : "off";
}

const char *phones_name(void) { return linked ? name : ""; }
