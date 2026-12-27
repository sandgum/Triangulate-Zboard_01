#include "board.h"
#include <string.h>
#include <stdatomic.h>
#include "esp_gap_ble_api.h"
#include "esp_gatts_api.h"
#include "esp_gatt_common_api.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"

#define UUID(n) {1,0,0x5e,0x2d,0x0a,0x0b,0x21,0x9e,0x3b,0x4c,0x1d,0x7a,n,0,0x0b,0x5a}
enum { SERVICE, STATE_DEF, STATE, CCC, CMD_DEF, CMD, OTA_DEF, OTA, COUNT };
static uint8_t service[] = UUID(1), state[] = UUID(2), cmd[] = UUID(3), ota[] = UUID(4);
static uint16_t primary = ESP_GATT_UUID_PRI_SERVICE, decl = ESP_GATT_UUID_CHAR_DECLARE;
static uint16_t ccc = ESP_GATT_UUID_CHAR_CLIENT_CONFIG;
static uint8_t read_notify = ESP_GATT_CHAR_PROP_BIT_READ | ESP_GATT_CHAR_PROP_BIT_NOTIFY;
static uint8_t write_cmd = ESP_GATT_CHAR_PROP_BIT_WRITE | ESP_GATT_CHAR_PROP_BIT_WRITE_NR;
static uint8_t write_ack = ESP_GATT_CHAR_PROP_BIT_WRITE;
#define DECLARE(prop) {{ESP_GATT_AUTO_RSP},{2,(uint8_t *)&decl,ESP_GATT_PERM_READ,1,1,&prop}}
#define VALUE(id,perm) {{ESP_GATT_RSP_BY_APP},{16,id,perm,512,0,NULL}}
static const esp_gatts_attr_db_t attrs[COUNT] = {
    [SERVICE] = {{ESP_GATT_AUTO_RSP},{2,(uint8_t *)&primary,ESP_GATT_PERM_READ,16,16,service}},
    [STATE_DEF] = DECLARE(read_notify),
    [STATE] = VALUE(state,ESP_GATT_PERM_READ),
    [CCC] = {{ESP_GATT_RSP_BY_APP},{2,(uint8_t *)&ccc,ESP_GATT_PERM_READ|ESP_GATT_PERM_WRITE,2,0,NULL}},
    [CMD_DEF] = DECLARE(write_cmd),
    [CMD] = VALUE(cmd,ESP_GATT_PERM_WRITE),
    [OTA_DEF] = DECLARE(write_ack),
    [OTA] = VALUE(ota,ESP_GATT_PERM_WRITE)
};
static const esp_ble_gap_ext_adv_t advertising = {0};
static const esp_ble_gap_ext_adv_params_t params = {
    .interval_min=0x40, .interval_max=0x80, .type=ESP_BLE_GAP_SET_EXT_ADV_PROP_LEGACY_IND,
    .own_addr_type=BLE_ADDR_TYPE_PUBLIC, .channel_map=ADV_CHNL_ALL, .tx_power=0x7f,
    .primary_phy=ESP_BLE_GAP_PHY_1M, .secondary_phy=ESP_BLE_GAP_PHY_1M,
    .filter_policy=ADV_FILTER_ALLOW_SCAN_ANY_CON_ANY
};
static uint16_t handles[COUNT];
static esp_gatt_if_t server;
static atomic_bool ready, online, subscribed, congested;
static atomic_uint generation, mtu = 23, connection;
static SemaphoreHandle_t guard;
static char latest[1024] = "{}\n", snapshot[1024];

typedef struct {
    unsigned session;
    uint16_t conn, len;
    uint32_t transaction;
    bool firmware, ack;
    uint8_t bytes[512];
} packet_t;
static QueueHandle_t inbox;
static atomic_bool overflow;

bool ble_ready(void) { return ready; }
bool ble_connected(void) { return online; }

static void gap(esp_gap_ble_cb_event_t event, esp_ble_gap_cb_param_t *p)
{
    // Sequential setup avoids advertising before the scan response and table exist.
    if (event == ESP_GAP_BLE_EXT_ADV_SET_PARAMS_COMPLETE_EVT && !p->ext_adv_set_params.status) {
        static uint8_t ad[21] = {2,0x01,0x02,17,0x07};
        memcpy(ad+5,service,16);
        ESP_ERROR_CHECK(esp_ble_gap_config_ext_adv_data_raw(0,sizeof ad,ad));
    } else if (event == ESP_GAP_BLE_EXT_ADV_DATA_SET_COMPLETE_EVT && !p->ext_adv_data_set.status) {
        static uint8_t name[sizeof CONTROL_NAME+1] = {sizeof CONTROL_NAME,0x09};
        memcpy(name+2,CONTROL_NAME,sizeof CONTROL_NAME-1);
        ESP_ERROR_CHECK(esp_ble_gap_config_ext_scan_rsp_data_raw(0,sizeof name,name));
    } else if (event == ESP_GAP_BLE_EXT_SCAN_RSP_DATA_SET_COMPLETE_EVT && !p->scan_rsp_set.status) {
        ESP_ERROR_CHECK(esp_ble_gap_ext_adv_start(1,&advertising));
    } else if (event == ESP_GAP_BLE_EXT_ADV_START_COMPLETE_EVT) {
        ready = p->ext_adv_start.status == ESP_BT_STATUS_SUCCESS;
    }
}

static void read_value(esp_ble_gatts_cb_param_t *p)
{
    esp_gatt_rsp_t rsp = {0};
    rsp.attr_value.handle = p->read.handle;
    unsigned offset = p->read.offset;
    rsp.attr_value.offset = offset;
    uint8_t flags[] = {subscribed, 0};
    if (!offset) {
        xSemaphoreTake(guard, portMAX_DELAY);
        strcpy(snapshot, latest);
        xSemaphoreGive(guard);
    }
    bool descriptor = p->read.handle == handles[CCC];
    size_t size = descriptor ? 2 : strlen(snapshot);
    if (offset < size) {
        size_t n = size-offset;
        if (n > mtu-1) n = mtu-1;
        rsp.attr_value.len = n;
        memcpy(rsp.attr_value.value, (descriptor ? flags : (uint8_t *)snapshot)+offset, n);
    }
    esp_ble_gatts_send_response(server,p->read.conn_id,p->read.trans_id,
        offset > size ? ESP_GATT_INVALID_OFFSET : ESP_GATT_OK,&rsp);
}

static void write_value(esp_ble_gatts_cb_param_t *p)
{
    const struct gatts_write_evt_param *w = &p->write;
    esp_gatt_status_t status = ESP_GATT_INVALID_ATTR_LEN;
    if (!w->is_prep && !w->offset && w->conn_id == connection) {
        if (w->handle == handles[CCC] && w->len == 2 && w->value[0] <= 1 && !w->value[1]) {
            subscribed = w->value[0];
            status = ESP_GATT_OK;
        } else if (w->len && w->len <= 512 &&
                   (w->handle == handles[CMD] || (w->handle == handles[OTA] && w->need_rsp))) {
            packet_t item = {.session=generation,.conn=w->conn_id,.transaction=w->trans_id,
                             .firmware=w->handle == handles[OTA],.ack=w->need_rsp,.len=w->len};
            memcpy(item.bytes,w->value,w->len);
            if (xQueueSend(inbox,&item,0)) return;
            overflow = true;
            status = ESP_GATT_INSUF_RESOURCE;
        }
    }
    if (w->need_rsp) esp_ble_gatts_send_response(server,w->conn_id,w->trans_id,status,NULL);
}

static void gatt(esp_gatts_cb_event_t event, esp_gatt_if_t iface, esp_ble_gatts_cb_param_t *p)
{
    switch (event) {
    case ESP_GATTS_REG_EVT:
        server = iface;
        ESP_ERROR_CHECK(esp_ble_gap_set_device_name(CONTROL_NAME));
        ESP_ERROR_CHECK(esp_ble_gatts_create_attr_tab(attrs,iface,COUNT,0));
        break;
    case ESP_GATTS_CREAT_ATTR_TAB_EVT:
        if (p->add_attr_tab.status != ESP_GATT_OK || p->add_attr_tab.num_handle != COUNT) break;
        memcpy(handles,p->add_attr_tab.handles,sizeof handles);
        ESP_ERROR_CHECK(esp_ble_gatts_start_service(handles[SERVICE]));
        break;
    case ESP_GATTS_START_EVT: {
        if (p->start.status == ESP_GATT_OK) ESP_ERROR_CHECK(esp_ble_gap_ext_adv_set_params(0,&params));
        break;
    }
    case ESP_GATTS_CONNECT_EVT:
        connection = p->connect.conn_id;
        mtu = 23;
        subscribed = congested = false;
        generation++;
        update_connected();
        online = true;
        break;
    case ESP_GATTS_DISCONNECT_EVT:
        online = subscribed = false;
        generation++;
        esp_ble_gap_ext_adv_start(1,&advertising);
        break;
    case ESP_GATTS_MTU_EVT: mtu = p->mtu.mtu; break;
    case ESP_GATTS_CONGEST_EVT: congested = p->congest.congested; break;
    case ESP_GATTS_READ_EVT: read_value(p); break;
    case ESP_GATTS_WRITE_EVT: write_value(p); break;
    case ESP_GATTS_EXEC_WRITE_EVT:
        esp_ble_gatts_send_response(server,p->exec_write.conn_id,p->exec_write.trans_id,
                                    ESP_GATT_REQ_NOT_SUPPORTED,NULL);
        break;
    default: break;
    }
}

void ble_init(void)
{
    inbox = xQueueCreate(16,sizeof(packet_t));
    guard = xSemaphoreCreateMutex();
    assert(guard && inbox);
    ESP_ERROR_CHECK(esp_ble_gatt_set_local_mtu(500));
    ESP_ERROR_CHECK(esp_ble_gap_register_callback(gap));
    ESP_ERROR_CHECK(esp_ble_gatts_register_callback(gatt));
    ESP_ERROR_CHECK(esp_ble_gatts_app_register(0));
}

// Send a whole line before switching to a newer snapshot, even at MTU 23.
static char outgoing[sizeof latest], queued[sizeof latest];
static size_t sent;
static bool pending;
void ble_publish(const char *json, const char *patch)
{
    if (strlen(json) + 2 > sizeof latest) return;
    xSemaphoreTake(guard, portMAX_DELAY);
    strcpy(latest,json);
    strcat(latest,"\n");
    xSemaphoreGive(guard);
    // A pending change may affect unrelated keys. Coalesce to the latest full
    // snapshot instead of silently losing it under congestion.
    if (!patch || strlen(patch)+2 > sizeof queued || (pending && strstr(patch,"\"name\"")==NULL)) strcpy(queued,latest);
    else {
        strcpy(queued,patch);
        strcat(queued,"\n");
    }
    pending = true;
}

void ble_poll(void)
{
    static char line[4097];
    static size_t used;
    static unsigned session;
    if (session != generation) {
        session = generation;
        update_abort();
        used = sent = 0;
        outgoing[0] = 0;
        pending = false; // the app reads State and then sends sync
    }
    if (atomic_exchange(&overflow,false)) {
        xQueueReset(inbox);
        used = sizeof line;
        update_abort();
    }
    packet_t p;
    for (int i=0; i<8 && xQueueReceive(inbox,&p,0); i++) {
        if (!online || p.session != session || session != generation) continue;
        bool ok = true;
        if (p.firmware) {
            ok = update_frame(p.bytes,p.len);
        } else if (update_active()) {
            // Command takes writes without a response, so image data goes faster here.
            if (p.bytes[0] == 0x02) update_frame(p.bytes,p.len);
        } else {
            for (int j=0; j<p.len; j++) {
                uint8_t ch = p.bytes[j];
                if (ch == '\n') {
                    if (used && used < sizeof line) {
                        line[used] = 0;
                        command(line);
                    }
                    used = 0;
                } else if (!ch || used >= sizeof line-1) used = sizeof line;
                else line[used++] = ch;
            }
        }
        if (p.ack && session == generation)
            esp_ble_gatts_send_response(server,p.conn,p.transaction,ok ? ESP_GATT_OK : ESP_GATT_ERROR,NULL);
    }
    if (!online || !subscribed || congested || update_active()) return;
    if (!outgoing[sent] && pending) {
        strcpy(outgoing,queued);
        sent = 0;
        pending = false;
    }
    size_t n = strlen(outgoing+sent);
    if (n > mtu-3) n = mtu-3;
    if (n && esp_ble_gatts_send_indicate(server,connection,handles[STATE],n,
                                        (uint8_t *)outgoing+sent,false) == ESP_OK) sent += n;
}
