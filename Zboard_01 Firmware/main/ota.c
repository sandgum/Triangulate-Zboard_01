#include "board.h"
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include "esp_ota_ops.h"
#include "esp_app_desc.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_system.h"
#include "psa/crypto.h"
#include "version.h"
#ifdef UPDATE_KEY
#include "update_key.h"
#endif

// Only the main task touches flash or these variables. The GATT response is the ACK.
static const esp_partition_t *slot;
static esp_ota_handle_t handle;
static uint32_t expected, received;
static int64_t arm_until, idle_until, restart_at;
static psa_hash_operation_t hash = PSA_HASH_OPERATION_INIT;
static uint8_t digest[32], challenge[16];
static atomic_bool fresh;
static bool release; // must be newer than what runs now

bool update_active(void) { return slot || restart_at; }
bool update_armed(void) { return esp_timer_get_time() < arm_until; }

void update_arm(void)
{
    if (!update_active() && ble_connected()) arm_until = esp_timer_get_time() + 60000000;
}

void update_abort(void)
{
    arm_until = 0;
    if (slot) {
        esp_ota_abort(handle);
        psa_hash_abort(&hash);
        slot = NULL;
        update_ends(false);
    }
}

void update_poll(void)
{
    int64_t now = esp_timer_get_time();
    if (slot && now >= idle_until) update_abort();
    if (restart_at && now >= restart_at) esp_restart();
}

static uint32_t little32(const uint8_t *p)
{
    return p[0] | p[1]<<8 | p[2]<<16 | (uint32_t)p[3]<<24;
}

// Every connection gets a new random number, good for one signature. A recorded
// update cannot be sent again.
void update_connected(void)
{
    esp_fill_random(challenge,sizeof challenge);
    fresh = true;
}

bool update_nonce(char hex[33])
{
#ifdef UPDATE_KEY
    for (int i=0; i<sizeof challenge; i++) sprintf(hex+2*i,"%02x",challenge[i]);
    return true;
#else
    return false; // this build trusts no computer, so only the buttons allow an update
#endif
}

bool update_trusts(void)
{
#ifdef UPDATE_KEY
    return true;
#else
    return false;
#endif
}

static bool signed_by_owner(const uint8_t *text, size_t len, const uint8_t *signature)
{
#ifdef UPDATE_KEY
    if (psa_crypto_init() != PSA_SUCCESS) return false;
    psa_key_attributes_t key = PSA_KEY_ATTRIBUTES_INIT;
    psa_set_key_type(&key,PSA_KEY_TYPE_ECC_PUBLIC_KEY(PSA_ECC_FAMILY_SECP_R1));
    psa_set_key_bits(&key,256);
    psa_set_key_usage_flags(&key,PSA_KEY_USAGE_VERIFY_MESSAGE);
    psa_set_key_algorithm(&key,PSA_ALG_ECDSA(PSA_ALG_SHA_256));
    psa_key_id_t id;
    if (psa_import_key(&key,update_key,sizeof update_key,&id) != PSA_SUCCESS) return false;
    psa_status_t result = psa_verify_message(id,PSA_ALG_ECDSA(PSA_ALG_SHA_256),
                                             text,len,signature,64);
    psa_destroy_key(id);
    return result == PSA_SUCCESS;
#else
    return false;
#endif
}

// From the computer that holds the key, for this connection only.
static bool signed_update(const uint8_t *start, const uint8_t *signature)
{
    uint8_t text[16+sizeof challenge+36] = "zboard_01 update";
    memcpy(text+16,challenge,sizeof challenge);
    memcpy(text+16+sizeof challenge,start,36);
    return atomic_exchange(&fresh,false) && signed_by_owner(text,sizeof text,signature);
}

// Signed once, for every board. Anyone may bring it, so only the version stops an old one.
static bool signed_release(const uint8_t *start, const uint8_t *signature)
{
    uint8_t text[17+36] = "zboard_01 release";
    memcpy(text+17,start,36);
    return signed_by_owner(text,sizeof text,signature);
}

static bool open_slot(const uint8_t *start)
{
    const esp_partition_t *next = esp_ota_get_next_update_partition(NULL);
    expected = little32(start);
    if (!next || expected < 256 || expected > next->size) return false;
    update_begins();
    if (esp_ota_begin(next, OTA_WITH_SEQUENTIAL_WRITES, &handle) != ESP_OK) {
        update_ends(false);
        return false;
    }
    slot = next;
    received = 0;
    memcpy(digest, start+4, sizeof digest);
    return psa_crypto_init() == PSA_SUCCESS && psa_hash_setup(&hash, PSA_ALG_SHA_256) == PSA_SUCCESS;
}

static bool finish(void)
{
    const esp_partition_t *done = slot;
    slot = NULL; // esp_ota_end consumes the handle even on failure
    esp_app_desc_t app;
    const esp_app_desc_t *running = esp_app_get_description();
    bool good = esp_ota_end(handle) == ESP_OK &&
                esp_ota_get_partition_description(done, &app) == ESP_OK &&
                !strncmp(app.project_name, running->project_name, sizeof app.project_name) &&
                (!release || version_newer(app.version, running->version)) &&
                esp_ota_set_boot_partition(done) == ESP_OK;
    if (good) restart_at = esp_timer_get_time() + 1500000;
    update_ends(good);
    return good;
}

bool update_frame(const uint8_t *data, size_t len)
{
    if (restart_at || !len) return false;
    idle_until = esp_timer_get_time() + 30000000;
    // Someone is holding the board, or the computer it trusts has signed this.
    if (!slot && ((data[0] == 0x01 && len == 37 && update_armed()) ||
                  (data[0] == 0x05 && len == 101 && signed_update(data+1,data+37)) ||
                  (data[0] == 0x06 && len == 101 && signed_release(data+1,data+37)))) {
        arm_until = 0;
        release = data[0] == 0x06;
        if (open_slot(data+1)) return true;
    } else if (data[0] == 0x02 && slot && len > 5 && little32(data+1) == received &&
               len-5 <= expected-received) {
        if (esp_ota_write(handle, data+5, len-5) == ESP_OK &&
            psa_hash_update(&hash, data+5, len-5) == PSA_SUCCESS) {
            received += len-5;
            return true;
        }
    } else if (data[0] == 0x03 && len == 1 && slot && received == expected &&
               psa_hash_verify(&hash, digest, sizeof digest) == PSA_SUCCESS) return finish();
    update_abort();
    return data[0] == 0x04 && len == 1;
}
