#pragma once
// TinyUSB settings for the USB speaker on J6. Descriptors and callbacks are in usb.c.
#define CFG_TUSB_OS OPT_OS_FREERTOS
#define CFG_TUD_ENABLED 1
// The S31 only has a high-speed PHY. usb.c then holds the link at full speed.
#define CFG_TUSB_RHPORT0_MODE (OPT_MODE_DEVICE | OPT_MODE_HIGH_SPEED)
#define CFG_TUD_ENDPOINT0_SIZE 64

#define CFG_TUD_AUDIO 1
#define CFG_TUD_AUDIO_ENABLE_EP_OUT 1
#define CFG_TUD_AUDIO_ENABLE_FEEDBACK_EP 1
// 1 ms of 16-bit stereo at 48 kHz, plus the extra frame feedback can ask for.
#define CFG_TUD_AUDIO_FUNC_1_EP_OUT_SZ_MAX 196
// 43 ms, held half full to ride out pauses in the render task.
#define CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ 8192
