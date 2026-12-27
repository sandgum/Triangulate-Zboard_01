#include "board.h"
#include <string.h>
#include "esp_bt.h"
#include "esp_bt_main.h"
#include "esp_bt_device.h"
#include "esp_gap_bt_api.h"
#include "esp_avrc_api.h"
#include "esp_a2dp_api.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

static SemaphoreHandle_t lock;
static track_t track = {.rate = 48000};
static esp_avrc_conn_hdl_t controller, target;
static bool connected, volume_subscribed, reports; // reports: the phone says when it pauses
static int volume = 8, requested = -1;
static uint8_t peer[ADDRESS];
static char peer_name[NAME];

// Copies text from the phone and never ends in the middle of a character.
static void copy(char *dst, int size, const uint8_t *src, int n)
{
    if (n >= size) {
        n = size-1;
        while (n && (src[n] & 0xc0) == 0x80) --n;
    }
    memcpy(dst,src,n);
    dst[n] = 0;
}

static void gap(esp_bt_gap_cb_event_t event, esp_bt_gap_cb_param_t *p)
{
    if (event != ESP_BT_GAP_READ_REMOTE_NAME_EVT || p->read_rmt_name.stat != ESP_BT_STATUS_SUCCESS) return;
    xSemaphoreTake(lock, portMAX_DELAY);
    if (!memcmp(p->read_rmt_name.bda,peer,ADDRESS))
        copy(peer_name,sizeof peer_name,p->read_rmt_name.rmt_name,
             strnlen((char *)p->read_rmt_name.rmt_name,ESP_BT_GAP_MAX_BDNAME_LEN));
    xSemaphoreGive(lock);
}

static void a2dp(esp_a2d_cb_event_t event, esp_a2d_cb_param_t *p)
{
    xSemaphoreTake(lock, portMAX_DELAY);
    switch (event) {
    case ESP_A2D_AUDIO_CFG_EVT:
        switch (p->audio_cfg.mcc.cie.sbc_info.samp_freq) {
        case ESP_A2D_SBC_CIE_SF_44K: track.rate = 44100; break;
        case ESP_A2D_SBC_CIE_SF_32K: track.rate = 32000; break;
        case ESP_A2D_SBC_CIE_SF_16K: track.rate = 16000; break;
        default: track.rate = 48000;
        }
        break;
    case ESP_A2D_AUDIO_STATE_EVT:
        // A phone also starts the stream for its own clicks and alerts.
        if (!reports) track.playing = p->audio_stat.state == ESP_A2D_AUDIO_STATE_STARTED;
        break;
    case ESP_A2D_CONNECTION_STATE_EVT:
        if (p->conn_stat.state == ESP_A2D_CONNECTION_STATE_DISCONNECTED)
            track = (track_t){.rate = 48000};
        else if (p->conn_stat.state == ESP_A2D_CONNECTION_STATE_CONNECTED) {
            track.linked = true;
            memcpy(peer,p->conn_stat.remote_bda,ADDRESS);
            peer_name[0] = 0;
            esp_bt_gap_read_remote_name(peer);
        }
        break;
    default: break;
    }
    xSemaphoreGive(lock);
}

static void metadata(void)
{
    esp_avrc_ct_send_metadata_cmd_by_handle(controller, 1,
        ESP_AVRC_MD_ATTR_TITLE | ESP_AVRC_MD_ATTR_ARTIST | ESP_AVRC_MD_ATTR_ALBUM);
    esp_avrc_ct_send_register_notification_cmd_by_handle(controller, 2, ESP_AVRC_RN_TRACK_CHANGE, 0);
}

// Each request brings a single answer, when the phone next plays or pauses.
static void watch(void)
{
    esp_avrc_ct_send_register_notification_cmd_by_handle(controller, 4, ESP_AVRC_RN_PLAY_STATUS_CHANGE, 0);
}

static void remote(esp_avrc_ct_cb_event_t event, esp_avrc_ct_cb_param_t *p)
{
    xSemaphoreTake(lock, portMAX_DELAY);
    switch (event) {
    case ESP_AVRC_CT_CONNECTION_STATE_EVT:
        connected = p->conn_stat.connected;
        reports = false;
        controller = p->conn_stat.conn_hdl;
        if (connected) esp_avrc_ct_send_get_rn_capabilities_cmd_by_handle(controller, 0);
        break;
    case ESP_AVRC_CT_GET_RN_CAPABILITIES_RSP_EVT:
        metadata();
        watch();
        break;
    case ESP_AVRC_CT_CHANGE_NOTIFY_EVT:
        if (p->change_ntf.event_id == ESP_AVRC_RN_PLAY_STATUS_CHANGE) {
            reports = true;
            track.playing = p->change_ntf.event_parameter.playback == ESP_AVRC_PLAYBACK_PLAYING;
            watch();
        }
        if (p->change_ntf.event_id == ESP_AVRC_RN_TRACK_CHANGE) {
            track.title[0] = track.artist[0] = track.album[0] = 0;
            track.pos = track.dur = 0;
            metadata();
        }
        break;
    case ESP_AVRC_CT_METADATA_RSP_EVT: {
        char *dst = NULL;
        switch (p->meta_rsp.attr_id) {
        case ESP_AVRC_MD_ATTR_TITLE: dst = track.title; break;
        case ESP_AVRC_MD_ATTR_ALBUM: dst = track.album; break;
        case ESP_AVRC_MD_ATTR_ARTIST: dst = track.artist; break;
        }
        const uint8_t *src = p->meta_rsp.attr_text;
        int n = p->meta_rsp.attr_length;
        if (dst && src && n >= 0) copy(dst,sizeof track.title,src,n);
        break;
    }
    case ESP_AVRC_CT_PLAY_STATUS_RSP_EVT:
        reports = true;
        track.playing = p->play_status_rsp.play_status == ESP_AVRC_PLAYBACK_PLAYING;
        if (p->play_status_rsp.song_length != UINT32_MAX) track.dur = p->play_status_rsp.song_length;
        if (p->play_status_rsp.song_position != UINT32_MAX) track.pos = p->play_status_rsp.song_position;
        break;
    default: break;
    }
    xSemaphoreGive(lock);
}

static void volume_reply(esp_avrc_rn_rsp_t response)
{
    esp_avrc_rn_param_t param = {.volume = (volume * 127 + 50)/100};
    esp_avrc_tg_send_rn_rsp_by_handle(target, ESP_AVRC_RN_VOLUME_CHANGE, response, &param);
}

static void speaker(esp_avrc_tg_cb_event_t event, esp_avrc_tg_cb_param_t *p)
{
    xSemaphoreTake(lock, portMAX_DELAY);
    if (event == ESP_AVRC_TG_SET_ABSOLUTE_VOLUME_CMD_EVT) {
        requested = volume = (p->set_abs_vol.volume * 100 + 63)/127;
    } else if (event == ESP_AVRC_TG_REGISTER_NOTIFICATION_EVT &&
               p->reg_ntf.event_id == ESP_AVRC_RN_VOLUME_CHANGE) {
        target = p->reg_ntf.conn_hdl;
        volume_subscribed = true;
        volume_reply(ESP_AVRC_RN_RSP_INTERIM);
    } else if (event == ESP_AVRC_TG_CONNECTION_STATE_EVT) {
        volume_subscribed = false;
    }
    xSemaphoreGive(lock);
}

track_t classic_poll(bool tick, int *remote_volume)
{
    xSemaphoreTake(lock, portMAX_DELAY);
    track_t copy = track;
    *remote_volume = requested;
    requested = -1;
    if (tick && connected) esp_avrc_ct_send_get_play_status_cmd_by_handle(controller, 3);
    xSemaphoreGive(lock);
    return copy;
}

void classic_volume(int value)
{
    xSemaphoreTake(lock, portMAX_DELAY);
    if (volume != value && volume_subscribed) {
        volume = value;
        volume_reply(ESP_AVRC_RN_RSP_CHANGED);
        volume_subscribed = false;
    }
    volume = value;
    xSemaphoreGive(lock);
}

void classic_key(uint8_t key)
{
    static uint8_t label;
    xSemaphoreTake(lock, portMAX_DELAY);
    if (connected) {
        for (int state = 0; state <= 1; state++)
            esp_avrc_ct_send_passthrough_cmd_by_handle(controller, 5 + (label++ % 11), key, state);
    }
    xSemaphoreGive(lock);
}

bool classic_peer(uint8_t address[ADDRESS], char name[NAME])
{
    xSemaphoreTake(lock, portMAX_DELAY);
    bool linked = track.linked;
    memcpy(address,peer,ADDRESS);
    strcpy(name,linked ? peer_name : "");
    xSemaphoreGive(lock);
    return linked;
}

void classic_join(const uint8_t address[ADDRESS])
{
    uint8_t phone[ADDRESS];
    memcpy(phone,address,ADDRESS);
    esp_a2d_sink_connect(phone);
}

void classic_address(uint8_t own[ADDRESS]) { memcpy(own,esp_bt_dev_get_address(),ADDRESS); }

void classic_init(void)
{
    lock = xSemaphoreCreateMutex();
    assert(lock);
    esp_bt_controller_config_t cfg = BT_CONTROLLER_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_bt_controller_init(&cfg));
    ESP_ERROR_CHECK(esp_bt_controller_enable(ESP_BT_MODE_BTDM));
    esp_bluedroid_config_t host = BT_BLUEDROID_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_bluedroid_init_with_cfg(&host));
    ESP_ERROR_CHECK(esp_bluedroid_enable());
    ESP_ERROR_CHECK(esp_bt_gap_set_device_name(BOARD_NAME));
    esp_bt_io_cap_t io = ESP_BT_IO_CAP_NONE;
    ESP_ERROR_CHECK(esp_bt_gap_set_security_param(ESP_BT_SP_IOCAP_MODE, &io, sizeof(io)));
    ESP_ERROR_CHECK(esp_bt_gap_register_callback(gap));
    ESP_ERROR_CHECK(esp_avrc_ct_register_callback(remote));
    ESP_ERROR_CHECK(esp_avrc_ct_init());
    ESP_ERROR_CHECK(esp_avrc_tg_register_callback(speaker));
    esp_avrc_tg_cfg_t tg = ESP_AVRC_TG_CFG_DEFAULT();
    ESP_ERROR_CHECK(esp_avrc_tg_init_with_cfg(&tg));
    esp_avrc_rn_evt_cap_mask_t mask = {0};
    esp_avrc_rn_evt_bit_mask_operation(ESP_AVRC_BIT_MASK_OP_SET, &mask, ESP_AVRC_RN_VOLUME_CHANGE);
    ESP_ERROR_CHECK(esp_avrc_tg_set_rn_evt_cap(&mask));
    ESP_ERROR_CHECK(esp_a2d_register_callback(a2dp));
    ESP_ERROR_CHECK(esp_a2d_sink_init());
    ESP_ERROR_CHECK(esp_a2d_sink_register_data_callback(audio_feed));
    ESP_ERROR_CHECK(esp_bt_gap_set_scan_mode(ESP_BT_CONNECTABLE, ESP_BT_GENERAL_DISCOVERABLE));
}
