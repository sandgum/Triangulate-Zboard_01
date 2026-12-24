# Zboard_01 firmware 0.2.0

Prototype for the **ESP32-S31-WROOM-1-N16R16V** shown as U2 in the KiCad project. The build selects 16 MB flash and enables octal PSRAM with automatic size detection. The expected PSRAM size is 16 MB. The application logs the detected size on startup.

**Bench status.** The code builds for the S31. Audio, RF, switches, current readings and recovery after a real power interruption still require board tests. Start with the amplifier disconnected from speakers. Use only a suitable bench supply or the prototype's approved non-EPR power setup. U4's [BB001 ordering option](https://datasheet.lcsc.com/datasheet/pdf/4ea6514a52a5c41dd654270022eda65d.pdf?productCode=C24833806#page=19) specifies a 28 V profile. The project's power review flags negotiation before the ESP boots. Avoid EPR power on this revision. This firmware leaves the PD controller, AUXOFF and current-limit pins at hardware defaults.

## Using the board

Power application starts in standby. Hold SW3 to enable audio. The ESP and radios stay on in standby so another long press can wake the amplifier. On a phone, pair **Zboard_01** in Bluetooth settings for audio and connect separately inside Z_UI for control. The service UUID is in the advertisement and the name is in the scan response.

| Button | Short press | Double press | Hold for 1.2 seconds |
|---|---|---|---|
| SW3, GPIO2 | Volume +5 | Play or pause Bluetooth | Amplifier on or standby |
| SW4, GPIO46 | Volume −5 | Two volume steps | Cycle Bluetooth, line-in and USB |

SW2 resets the module. Buttons are active low. Debounce is 25 ms and the SW3 double-press window is 320 ms. Hold **both** buttons for 3 seconds with Z_UI connected to arm OTA. The LEDs turn amber. Otherwise Bluetooth is blue, line-in blue-green and USB purple. The default volume is 25%. The brightness slider controls normal indication.

SW5 sets stereo or mono at startup and on each switch change. The app can override it until the switch moves again. The firmware assumes high means stereo. Mono sends (L + R)/2 to both channels. There is **no tweeter crossover**. Use full-range loads for bring-up.

### USB audio

Connect J6 to a computer, phone or tablet and choose **Zboard_01** as its sound output. Then hold SW4 until the LEDs turn purple, or pick USB-C Audio in Z_UI. The button cycle skips USB unless a host is connected and awake. J6 carries data only, so the board still needs its own power on J2 or a battery.

The host's volume and mute set the board's volume while USB is the active input. Its 0.5 dB steps match the board's, from mute to 0 dB. Changing the volume on the board or in Z_UI also works, but the host's slider does not move to match, and its next change takes over from there. Choosing USB keeps the current board volume. Play, pause and track names stay with Bluetooth.

### Singing and source separation

Turn on **Karaoke** in Mode for the estimated backing, or **A cappella** under Custom Elements for the estimated vocals. Turning the active option off restores the original. The last selection persists. The [local neural model](model/README.md) processes any input. It adds 1,024 samples of music latency, about 21 ms at 48 kHz. Expect some drum leakage and vocal remnants.

With Bluetooth or USB selected and the board on, plug an unbalanced mic or a microphone preamp into J1. Start with **Mic volume** at zero and the master low, with the mic pointed away from the speakers. Increase gradually to avoid feedback. The jack is an AC-coupled stereo line input. A passive dynamic mic may be quiet, and mics needing bias or phantom power need external hardware. A balanced TRS mic output needs an appropriate adapter or preamp because summing opposite phases cancels the voice.

Mic volume at 70% gives unity input gain. Above 70% the [PCM1862](https://www.ti.com/lit/ds/symlink/pcm1862.pdf) adds up to 30 dB. The mono sum is mixed into both outputs after the separator, before EQ and master volume. Mic gain resets to mute on standby, source change or measurement. Line-in as the main source uses the same ADC and disables the separate mic mix. J10 shares J1's switched contacts.

## Build and first installation

Use an ESP-IDF environment with S31 support. Tested against [ESP-IDF 6.3 development commit 2ef4b3a9](https://github.com/espressif/esp-idf/tree/2ef4b3a9efb42740056f535aa2ff3312f8434c38). This uses the per-connection AVRCP APIs in that checkout. On Windows, copy this directory to a short local path without spaces before building. Start in a shell with that IDF's environment exported. The component manager fetches cJSON, led_strip and TinyUSB on the first build.

```sh
idf.py --preview set-target esp32s31
idf.py --preview build
idf.py --preview -p PORT flash monitor
```

Replace `PORT` with the board's serial port. For a blank board using the supplied first-flash ZIP, extract it, open an ESP-IDF shell in the folder containing `flash_args`, and run the following command. It initializes OTA selection and installs app slot 0.

```sh
python -m esptool --chip esp32s31 -p PORT --no-stub write-flash "@flash_args"
```

| Region | Offset | Size |
|---|---|---|
| Bootloader | 0x2000 | Up to partition table |
| Partition table | 0x8000 | 4 KiB |
| NVS | 0x9000 | 20 KiB |
| OTA selection | 0xe000 | 8 KiB |
| ota_0 | 0x10000 | 8128 KiB |
| ota_1 | 0x800000 | 8128 KiB |

## Update from either app

1. Build the same project with the new `PROJECT_VER` and transfer **only `build/zboard_01.bin`** to the phone. Keep the project name `zboard_01` and the partition layout. Bootloader and partition changes need a wired installation.
2. Open the connected board's device sheet. Hold both buttons until amber, then tap **Update firmware** and choose the file within 60 seconds. Keep the phone nearby, the app in the foreground and power stable.
3. The board goes into standby and accepts one acknowledged BLE write at a time. If interrupted, reconnect and repeat from the beginning. After acceptance, reconnect after restart and check the firmware version. Hold SW3 to enable audio.
4. First boot confirms the candidate after startup, BLE advertising and the PSRAM size check. Failure to meet these checks within 15 seconds requests rollback. A reset before confirmation also permits bootloader rollback if a valid earlier image exists. There is no automatic check of speaker output.

The [BLE contract](../Z_UI%20Speaker%20Interface%20App/iPhone%20App/BLE_PROTOCOL.md) documents the binary update frames, JSON controls and room calibration. Physical arming, SHA-256, ESP image validation and project name matching protect against mistakes and corruption. The prototype accepts unsigned custom images and does not restrict normal BLE commands to a bonded owner. Use trusted builds and a controlled environment. For deployment, provision signed image verification and authenticated control access.

## Hardware and signal path

| Circuit | ESP32-S31 GPIOs | Behavior |
|---|---|---|
| U1 [TAS5825M](https://www.ti.com/lit/ds/symlink/tas5825m.pdf) | 42 data, 43 BCLK, 44 LRCLK, 53 PDN | Philips I²S stereo, 16-bit, 0x4c on the audio bus. Volume register 0x4c runs from mute to 0 dB. |
| U3 [PCM1862](https://www.ti.com/lit/ds/symlink/pcm1862.pdf) | 8 MCLK, 9 data, 10 LRCLK, 11 BCLK | 0x4a, slave I²S in 32-bit slots at 48 kHz. Uses reset VINL1/R1 input selection. Availability means U3 acknowledged a probe. J1 has no GPIO jack detector. |
| Audio I²C | 48 SDA, 49 SCL | U1 and U3 |
| Power I²C | 12 SDA, 13 SCL | U6 [INA226](https://www.ti.com/lit/ds/symlink/ina226.pdf) at 0x40. Bus and signed shunt readings every 400 ms using R5 = 2 mΩ. |
| J6 USB | USB OTG D+ and D−, 25 USB_AUDIO_PRESENT | USB Audio Class 1 speaker at full speed, 48 kHz 16-bit stereo. U11 pulls GPIO25 low when J6 has no 5 V. |
| Status | 55 SW5, 56 BAT_MODE_N, 21 FUSE_FAULT | Battery mode and fault active low. A fault puts the amplifier in standby. |
| D4–D7 | 57 | Four GRB WS2812 LEDs |

Bluetooth Classic uses the IDF SBC A2DP sink, AVRCP controller for transport and metadata, and AVRCP target for absolute volume. Track position comes from the phone. Previous sends the standard backward command. The phone decides whether to restart or skip. Arbitrary Bluetooth seek is unavailable. BLE runs alongside audio. The DSP applies room trim and up to eight correction filters before five EQ bands, with saturation at the 16-bit output. Avoid aggressive combined boosts. Room calibration replaces playback with a six-second sweep at the current volume. Start low. Saved room correction, bypass and karaoke settings persist in NVS.

USB audio runs on the amplifier's clock. The board tells the host to send slightly more or less audio so that a 43 ms buffer stays half full, which adds about 21 ms of latency. The link is held at full speed although the port is capable of high speed. Packets then arrive every 1 ms instead of every 125 µs, so a late interrupt does not cost audio. The USB vendor and product IDs are Espressif's and only suit prototypes. A product needs its own.

Wi-Fi streaming, multi-board playback and a two-way crossover are outside this draft. There is no firmware PD negotiation or active current limiting.

## Verification

Run the portable tests from this directory with a C11 compiler.

```sh
cc -std=c11 -O2 -Imain tests/core.c main/buttons.c main/dsp.c main/separator.c -lm -o core-test
./core-test
```

For the first hardware test, check the PSRAM log, SW5 polarity, GPIO53 standby level and INA226 readings against bench instruments. Check BCLK and LRCLK at 44.1 and 48 kHz, then test line-in, Bluetooth and USB at low volume. Leave USB playing for several minutes to check that its clock stays in step. Verify the board name, metadata, volume changes from every source and reconnect behavior on both platforms. Exercise a cancelled transfer before a complete update and check rollback with a deliberately unconfirmed test build on a recoverable board.
