#include "board.h"
#include <string.h>
#include "esp_ota_ops.h"
#include "esp_app_desc.h"
#include "esp_timer.h"
#include "esp_system.h"
#include "psa/crypto.h"

// Only the main task touches flash or these variables. The GATT response is the ACK.
static const esp_partition_t *slot;
static esp_ota_handle_t handle;
static uint32_t expected, received;
static int64_t arm_until, idle_until, restart_at;
static psa_hash_operation_t hash = PSA_HASH_OPERATION_INIT;
static uint8_t digest[32];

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

bool update_frame(const uint8_t *data, size_t len)
{
    if (restart_at || !len) return false;
    idle_until = esp_timer_get_time() + 30000000;
    if (data[0] == 0x01 && len == 37 && update_armed() && !slot) {
        arm_until = 0;
        const esp_partition_t *next = esp_ota_get_next_update_partition(NULL);
        expected = little32(data+1);
        if (!next || expected < 256 || expected > next->size) return false;
        standby();
        if (esp_ota_begin(next, OTA_WITH_SEQUENTIAL_WRITES, &handle) != ESP_OK) return false;
        slot = next;
        received = 0;
        memcpy(digest, data+5, sizeof digest);
        if (psa_crypto_init() == PSA_SUCCESS &&
            psa_hash_setup(&hash, PSA_ALG_SHA_256) == PSA_SUCCESS) return true;
    } else if (data[0] == 0x02 && slot && len > 5 && little32(data+1) == received &&
               len-5 <= expected-received) {
        if (esp_ota_write(handle, data+5, len-5) == ESP_OK &&
            psa_hash_update(&hash, data+5, len-5) == PSA_SUCCESS) {
            received += len-5;
            return true;
        }
    } else if (data[0] == 0x03 && len == 1 && slot && received == expected &&
               psa_hash_verify(&hash, digest, sizeof digest) == PSA_SUCCESS) {
        const esp_partition_t *done = slot;
        slot = NULL; // esp_ota_end consumes the handle even on failure
        esp_app_desc_t app;
        if (esp_ota_end(handle) != ESP_OK ||
            esp_ota_get_partition_description(done, &app) != ESP_OK ||
            strncmp(app.project_name, esp_app_get_description()->project_name, sizeof app.project_name) ||
            esp_ota_set_boot_partition(done) != ESP_OK) return false;
        restart_at = esp_timer_get_time() + 1500000;
        return true;
    }
    update_abort();
    return data[0] == 0x04 && len == 1;
}
