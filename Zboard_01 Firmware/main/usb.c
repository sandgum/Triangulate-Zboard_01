#include "board.h"
#include "usb_level.h"
#include <stdatomic.h>
#include <stdio.h>
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_private/usb_phy.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "soc/usb_otghs_struct.h"
#include "tusb.h"
#include "device/dcd.h"

// J6 is a USB Audio Class 1 speaker, which computers, phones and tablets drive
// without installing anything. It asks the computer for slightly more or less
// audio to keep its buffer half full, so the amplifier's clock sets the pace.
enum { CONTROL, STREAM, INTERFACES };
enum { USB_IN = 1, SPEAKER, VOLUME }; // audio units
enum { DATA_EP = 0x01, FEEDBACK_EP = 0x81 };
enum { RATE = 48000, FRAME = 4, TARGET = CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ/2 };

extern usb_otghs_dev_t USB_OTGHS; // placed by IDF's linker script, but not declared
static level_t level = {.db=LEVEL_LEAST};
static portMUX_TYPE guard = portMUX_INITIALIZER_UNLOCKED;
static atomic_bool listening;

static const tusb_desc_device_t device = {
    .bLength = sizeof device, .bDescriptorType = TUSB_DESC_DEVICE, .bcdUSB = 0x0200,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = 0x303a, .idProduct = 0x4010, // Espressif's IDs, for prototypes only
    .bcdDevice = 0x0100, .iManufacturer = 1, .iProduct = 2, .iSerialNumber = 3,
    .bNumConfigurations = 1
};

#define UNITS_LEN (TUD_AUDIO10_DESC_INPUT_TERM_LEN + TUD_AUDIO10_DESC_OUTPUT_TERM_LEN + \
    TUD_AUDIO10_DESC_FEATURE_UNIT_LEN(2))
#define TOTAL_LEN (TUD_CONFIG_DESC_LEN + TUD_AUDIO10_DESC_STD_AC_LEN + \
    TUD_AUDIO10_DESC_CS_AC_LEN(1) + UNITS_LEN + 2*TUD_AUDIO10_DESC_STD_AS_LEN + \
    TUD_AUDIO10_DESC_CS_AS_INT_LEN + TUD_AUDIO10_DESC_TYPE_I_FORMAT_LEN(1) + \
    TUD_AUDIO10_DESC_STD_AS_ISO_EP_LEN + TUD_AUDIO10_DESC_CS_AS_ISO_EP_LEN + \
    TUD_AUDIO10_DESC_STD_AS_ISO_SYNC_EP_LEN)

static const uint8_t configuration[] = {
    TUD_CONFIG_DESCRIPTOR(1,INTERFACES,0,TOTAL_LEN,TUSB_DESC_CONFIG_ATT_SELF_POWERED,0),
    TUD_AUDIO10_DESC_STD_AC(CONTROL,0,0),
    TUD_AUDIO10_DESC_CS_AC(0x0100,UNITS_LEN,STREAM),
    TUD_AUDIO10_DESC_INPUT_TERM(USB_IN,AUDIO_TERM_TYPE_USB_STREAMING,0,2,
        AUDIO10_CHANNEL_CONFIG_LEFT_FRONT | AUDIO10_CHANNEL_CONFIG_RIGHT_FRONT,0,0),
    TUD_AUDIO10_DESC_OUTPUT_TERM(SPEAKER,AUDIO_TERM_TYPE_OUT_GENERIC_SPEAKER,0,VOLUME,0),
    TUD_AUDIO10_DESC_FEATURE_UNIT(VOLUME,USB_IN,0,
        AUDIO10_FU_CONTROL_BM_MUTE | AUDIO10_FU_CONTROL_BM_VOLUME,0,0),
    // Setting 0 is silence and uses no bandwidth. Setting 1 streams.
    TUD_AUDIO10_DESC_STD_AS_INT(STREAM,0,0,0),
    TUD_AUDIO10_DESC_STD_AS_INT(STREAM,1,2,0),
    TUD_AUDIO10_DESC_CS_AS_INT(USB_IN,0,AUDIO10_DATA_FORMAT_TYPE_I_PCM),
    TUD_AUDIO10_DESC_TYPE_I_FORMAT(2,2,16,RATE),
    TUD_AUDIO10_DESC_STD_AS_ISO_EP(DATA_EP,
        (uint8_t)TUSB_XFER_ISOCHRONOUS | (uint8_t)TUSB_ISO_EP_ATT_ASYNCHRONOUS,
        CFG_TUD_AUDIO_FUNC_1_EP_OUT_SZ_MAX,1,FEEDBACK_EP),
    TUD_AUDIO10_DESC_CS_AS_ISO_EP(0,0,0),
    TUD_AUDIO10_DESC_STD_AS_ISO_SYNC_EP(FEEDBACK_EP,0)
};
_Static_assert(sizeof configuration == TOTAL_LEN,"USB descriptor length");

const uint8_t *tud_descriptor_device_cb(void) { return (const uint8_t *)&device; }
const uint8_t *tud_descriptor_configuration_cb(uint8_t index) { return configuration; }

const uint16_t *tud_descriptor_string_cb(uint8_t index, uint16_t language)
{
    static uint16_t out[32];
    char serial[13] = "";
    const char *strings[] = {NULL,"Triangulate",BOARD_NAME,serial};
    int n = 0;
    if (index >= TU_ARRAY_SIZE(strings)) return NULL;
    if (index == 3) {
        uint8_t mac[6];
        if (esp_read_mac(mac,ESP_MAC_BASE) != ESP_OK) return NULL;
        for (int i=0; i<6; i++) snprintf(serial+2*i,3,"%02X",mac[i]);
    }
    if (!index) out[++n] = 0x0409; // US English
    else for (const char *p=strings[index]; *p && n<31; p++) out[++n] = *p;
    out[0] = TUSB_DESC_STRING<<8 | (2*n+2);
    return out;
}

bool tud_audio_get_req_entity_cb(uint8_t port, const tusb_control_request_t *r)
{
    if (r->wIndex>>8 != VOLUME || r->wValue & 0xff) return false;
    portENTER_CRITICAL(&guard);
    level_t now = level;
    portEXIT_CRITICAL(&guard);
    if (r->wValue>>8 == AUDIO10_FU_CTRL_MUTE && r->bRequest == AUDIO10_CS_REQ_GET_CUR) {
        uint8_t muted = now.muted;
        return tud_audio_buffer_and_schedule_control_xfer(port,r,&muted,1);
    }
    if (r->wValue>>8 != AUDIO10_FU_CTRL_VOLUME) return false;
    int16_t db;
    switch (r->bRequest) {
    case AUDIO10_CS_REQ_GET_CUR: db = level_db(&now); break;
    case AUDIO10_CS_REQ_GET_MIN: db = LEVEL_LEAST; break;
    case AUDIO10_CS_REQ_GET_MAX: db = 0; break;
    case AUDIO10_CS_REQ_GET_RES: db = 128; break;
    default: return false;
    }
    return tud_audio_buffer_and_schedule_control_xfer(port,r,&db,sizeof db);
}

bool tud_audio_set_req_entity_cb(uint8_t port, const tusb_control_request_t *r, uint8_t *data)
{
    if (r->wIndex>>8 != VOLUME || r->wValue & 0xff ||
        r->bRequest != AUDIO10_CS_REQ_SET_CUR) return false;
    bool mute = r->wValue>>8 == AUDIO10_FU_CTRL_MUTE && r->wLength == 1;
    bool volume = r->wValue>>8 == AUDIO10_FU_CTRL_VOLUME && r->wLength == 2;
    portENTER_CRITICAL(&guard);
    if (mute) level_mute(&level,data[0]);
    if (volume) level_set(&level,(int16_t)(data[0] | data[1]<<8));
    portEXIT_CRITICAL(&guard);
    return mute || volume;
}

void tud_audio_feedback_params_cb(uint8_t function, uint8_t setting, audio_feedback_params_t *p)
{
    p->method = AUDIO_FEEDBACK_METHOD_FIFO_COUNT;
    p->sample_freq = RATE;
    p->fifo_count.fifo_threshold = TARGET;
}

bool tud_audio_rx_done_isr(uint8_t port, uint16_t bytes, uint8_t function, uint8_t ep, uint8_t setting)
{
    uint16_t held = tud_audio_available();
    // Half a frame would swap left and right from here on. Start again instead.
    if (bytes % FRAME) tud_audio_clear_ep_out_ff();
    // While another input plays, keep only the newest audio. The computer then
    // carries on at the normal rate, and switching to USB starts at once.
    else if (!listening && held > TARGET)
        tu_fifo_discard_n(tud_audio_get_ep_out_ff(),held-TARGET);
    return true;
}

// The render task calls this at the amplifier's pace. It leaves silence in the
// block until the buffer is half full, both at the start and after a dropout.
void usb_play(int16_t *stereo, int frames)
{
    static bool primed;
    if (tud_audio_available() >= TARGET) primed = true;
    if (primed) primed = tud_audio_read(stereo,frames*FRAME) == frames*FRAME;
}

void usb_listen(bool on) { listening = on; }
bool usb_ready(void) { return tud_ready(); }

int usb_poll(void)
{
    portENTER_CRITICAL(&guard);
    int volume = level_take(&level);
    portEXIT_CRITICAL(&guard);
    return volume;
}

void usb_volume(int volume)
{
    portENTER_CRITICAL(&guard);
    level_report(&level,volume);
    portEXIT_CRITICAL(&guard);
}

static void run(void *arg)
{
    const usb_phy_config_t config = {.controller=USB_PHY_CTRL_OTG,.target=USB_PHY_TARGET_UTMI,
        .otg_mode=USB_OTG_MODE_DEVICE,.otg_speed=USB_PHY_SPEED_HIGH};
    const tusb_rhport_init_t role = {.role=TUSB_ROLE_DEVICE,.speed=TUSB_SPEED_HIGH};
    usb_phy_handle_t phy;
    if (usb_new_phy(&config,&phy) != ESP_OK || !tusb_init(0,&role)) {
        ESP_LOGE("usb","USB audio setup failed");
        vTaskDelete(NULL);
    }
    tud_disconnect();
    // Full speed on the high-speed PHY. Packets then come every 1 ms, not every
    // 125 us, so a late interrupt does not cost audio.
    USB_OTGHS.dcfg.dcfg_devspd = 1;
    bool plugged = false;
    for (;;) {
        tud_task_ext(20,false);
        // The controller cannot see J6's VBUS. U11 reports it on GPIO25.
        if (plugged == gpio_get_level(USB_PRESENT)) continue;
        plugged = !plugged;
        if (plugged) tud_connect();
        else {
            tud_disconnect();
            dcd_event_bus_signal(0,DCD_EVENT_UNPLUGGED,false);
        }
    }
}

void usb_init(void)
{
    BaseType_t result = xTaskCreatePinnedToCore(run,"usb",4096,NULL,5,NULL,0);
    ESP_ERROR_CHECK(result == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
