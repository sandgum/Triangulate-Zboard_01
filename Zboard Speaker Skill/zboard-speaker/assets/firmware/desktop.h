// The parts of ESP-IDF that main/main.c uses, for running it on a computer. scripts/firmware.py lets every ESP-IDF header
// that main.c includes point here. If custom firmware uses more of ESP-IDF in main.c, add it in the project's
// firmware/tests/desktop_extra.h, which is included at the end if it exists.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef int esp_err_t;
enum { ESP_OK = 0, ESP_FAIL = -1, ESP_ERR_NVS_NOT_FOUND = 0x1102 };
#define ESP_ERROR_CHECK(x) do { if ((x) != ESP_OK) { puts("FAIL  ESP_ERROR_CHECK(" #x ")"); exit(1); } } while (0)
#define ESP_LOGI(tag, ...) ((void)(tag))
#define ESP_LOGW(tag, ...) ((void)(tag))
#define ESP_LOGD(tag, ...) ((void)(tag))
#define ESP_LOGE(tag, ...) (printf("board  %s: ", tag), printf(__VA_ARGS__), puts(""))

typedef uint32_t nvs_handle_t;
enum { NVS_READONLY, NVS_READWRITE };
esp_err_t nvs_flash_init(void);
esp_err_t nvs_open(const char *space, int mode, nvs_handle_t *out);
esp_err_t nvs_commit(nvs_handle_t h);
esp_err_t nvs_get_blob(nvs_handle_t h, const char *key, void *out, size_t *size);
esp_err_t nvs_set_blob(nvs_handle_t h, const char *key, const void *value, size_t size);
esp_err_t nvs_get_str(nvs_handle_t h, const char *key, char *out, size_t *size);
esp_err_t nvs_set_str(nvs_handle_t h, const char *key, const char *value);
esp_err_t nvs_get_u8(nvs_handle_t h, const char *key, uint8_t *out);
esp_err_t nvs_set_u8(nvs_handle_t h, const char *key, uint8_t value);
esp_err_t nvs_get_i32(nvs_handle_t h, const char *key, int32_t *out);
esp_err_t nvs_set_i32(nvs_handle_t h, const char *key, int32_t value);
esp_err_t nvs_erase_key(nvs_handle_t h, const char *key);

typedef int gpio_num_t;
enum { GPIO_MODE_INPUT = 1, GPIO_MODE_OUTPUT = 2, GPIO_PULLUP_ENABLE = 1, GPIO_PULLDOWN_ENABLE = 1, GPIO_INTR_DISABLE = 0 };
typedef struct { uint64_t pin_bit_mask; int mode, pull_up_en, pull_down_en, intr_type; } gpio_config_t;
esp_err_t gpio_config(const gpio_config_t *c);
int gpio_get_level(int pin);
esp_err_t gpio_set_level(int pin, uint32_t level);

typedef struct { char version[32], project_name[32]; } esp_app_desc_t;
const esp_app_desc_t *esp_app_get_description(void);
enum { ESP_AVRC_PT_CMD_PLAY = 0x44, ESP_AVRC_PT_CMD_STOP, ESP_AVRC_PT_CMD_PAUSE,
       ESP_AVRC_PT_CMD_FORWARD = 0x4b, ESP_AVRC_PT_CMD_BACKWARD };
enum { MALLOC_CAP_8BIT = 4, MALLOC_CAP_SPIRAM = 1024, MALLOC_CAP_INTERNAL = 2048 };
size_t heap_caps_get_free_size(uint32_t caps);
size_t esp_psram_get_size(void);
int64_t esp_timer_get_time(void);

typedef struct { int slot; } esp_partition_t;
typedef enum { ESP_OTA_IMG_NEW, ESP_OTA_IMG_PENDING_VERIFY, ESP_OTA_IMG_VALID } esp_ota_img_states_t;
const esp_partition_t *esp_ota_get_running_partition(void);
esp_err_t esp_ota_get_state_partition(const esp_partition_t *p, esp_ota_img_states_t *state);
esp_err_t esp_ota_mark_app_valid_cancel_rollback(void);
esp_err_t esp_ota_mark_app_invalid_rollback_and_reboot(void);

typedef uint32_t TickType_t;
typedef int BaseType_t;
#define pdMS_TO_TICKS(ms) (ms)
#define portMAX_DELAY 0xffffffffu
#define pdTRUE 1
#define pdFALSE 0
void vTaskDelay(TickType_t ticks);

#if __has_include("desktop_extra.h")
#include "desktop_extra.h"
#endif
