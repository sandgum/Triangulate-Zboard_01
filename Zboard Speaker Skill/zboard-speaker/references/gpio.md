# Zboard_01: which pin is what

Contents: [By GPIO](#by-gpio) · [Header J5](#header-j5) · [Buttons, switches and LEDs](#buttons-switches-and-leds) · [Chips](#chips) · [Free pins and what they can do](#free-pins-and-what-they-can-do) · [Rules](#rules) · [What the firmware already uses](#what-the-firmware-already-uses)

The processor is U2, an ESP32-S31-WROOM-1-N16R16V. This table is the board's own netlist, checked against `main/board.h` in the firmware 0.9.0. GPIO26–32 belong to the flash memory inside the module, and GPIO29 and 41 don't exist.

## By GPIO

| GPIO | Goes to | Direction | Notes | In `board.h` |
|---|---|---|---|---|
| 0 | J5 pin 13 | free | | |
| 1 | J5 pin 15 | free | | |
| 2 | **SW3**, volume up | in | Low when pressed. R7 pulls it up | `KEY_POWER` |
| 3 | J5 pin 7 | free | | |
| 4 | J5 pin 9 | free | DAC 0 | |
| 5 | J5 pin 11 | free | DAC 1 | |
| 6 | J5 pin 17 | free | Touch 0 | |
| 7 | J5 pin 19 | free | Touch 1 | |
| 8 | U3 line-in converter, MCLK | out | Test point TP15 | `ADC_MCLK` |
| 9 | U3, audio data | in | TP16 | `ADC_DATA` |
| 10 | U3, LRCLK | out | TP17 | `ADC_WS` |
| 11 | U3, BCLK | out | TP18 | `ADC_BCLK` |
| 12 | Power I²C **SDA**: U6, U4. Also J5 pin 25 | both | R25 pulls it up. It also sets U4's voltage: add nothing that pulls it | `PD_SDA` |
| 13 | Power I²C **SCL**: U6, U4. Also J5 pin 26 | both | R26, the same | `PD_SCL` |
| 14 | J5 pin 8 | free | Touch 8 | |
| 15 | J5 pin 10 | free | Touch 9 | |
| 16 | J5 pin 18 | free | Touch 10 | |
| 17 | J5 pin 20 | free | Touch 11 | |
| 18 | J5 pin 22 | free | Touch 12 | |
| 19 | J5 pin 16 | free | Touch 13 | |
| 20 | U5 electronic fuse, AUXOFF | out | High cuts the board's own power. R17 holds it low. Leave it alone. TP25 | |
| 21 | U5, fault | in | Low means that the fuse tripped. TP24 | `FUSE_FAULT_N` |
| 22 | Q1: 1.5 A more for U5's limit | out | TP23 | `ILIM_1A5` |
| 23 | Q2: 2 A more for U5's limit | out | TP22 | `ILIM_2A0` |
| 24 | U6 power monitor, alert | in | Low when the current is over the board's limit. TP21 | `CURR_ALERT` |
| 25 | U11: a computer is plugged into J6 | in | High when it is. TP26 | `USB_PRESENT` |
| 33 | J5 pin 23 | free | | |
| 34 | J5 pin 24 | free | | |
| 35 | J5 pin 21 | free | | |
| 36, 37 | R40 and R41 only | – | Set how the chip starts. Not usable | |
| 38 | U4 USB-PD chip, INT | in | Unused. TP27 | |
| 39 | U4, FAULT | in | Unused. TP28 | |
| 40 | J5 pin 14 | free | | |
| 42 | U1 amplifier, audio data | out | TP10 | `AMP_DATA` |
| 43 | U1, BCLK | out | TP11 | `AMP_BCLK` |
| 44 | U1, LRCLK | out | TP12 | `AMP_WS` |
| 45 | J5 pin 5 | free | Analog in: ADC1 channel 3 | |
| 46 | **SW4**, volume down | in | Low when pressed. R8 pulls it up | `KEY_INPUT` |
| 47 | J5 pin 6 | free | Analog in: ADC1 channel 5 | |
| 48 | Audio I²C **SDA**: U1, U3 | both | TP14 | `AUDIO_SDA` |
| 49 | Audio I²C **SCL**: U1, U3 | out | TP13 | `AUDIO_SCL` |
| 50 | U1, GPIO2 | – | Unused. TP6 | |
| 51 | U1, GPIO1 | – | Unused. TP7 | |
| 52 | U1, GPIO0 | – | Unused. TP8 | |
| 53 | U1, PDN | out | High lets the amplifier run. TP9 | `AMP_PDN` |
| 54 | J5 pin 4 | free | Analog in: ADC2 channel 4 | |
| 55 | **SW5**, stereo or mono | in | High is stereo. TP5 | `STEREO_SEL` |
| 56 | **SW1**, battery or USB | in | Low is battery | `BAT_MODE_N` |
| 57 | **LEDs** D4 → D5 → D6 → D7 | out | One data line, WS2812, colours in GRB order | `LED_DATA` |
| 58 | J5 pin 28, serial **TX** | out | UART0: the firmware's log, 115200 baud | |
| 59 | J5 pin 27, serial **RX** | in | UART0 | |
| 60 | J5 pin 12 | free, with care | Read while the chip starts. Whatever hangs on it must leave it alone until then | |
| 61 | TP1 | – | Held low against TP2 (GND) at reset, the chip waits for a wired update | |
| USB D−, D+ | J6 | both | USB audio and wired flashing | |
| EN | SW2, reset | – | | |

## Header J5

2 × 15 male pins, 2.54 mm. **Pin 1 is at the terminals' end**, on the board's outer edge. Odd pins run down the outer row and even pins down the inner one. Looking at the parts with the USB-C sockets towards you:

| Outer row | | | Inner row |
|---|---|---|---|
| GND | **1** | **2** | GND |
| 3.3 V | **3** | **4** | GPIO54 · ADC2_4 |
| GPIO45 · ADC1_3 | **5** | **6** | GPIO47 · ADC1_5 |
| GPIO3 | **7** | **8** | GPIO14 · touch |
| GPIO4 · DAC0 | **9** | **10** | GPIO15 · touch |
| GPIO5 · DAC1 | **11** | **12** | GPIO60 · read at startup |
| GPIO0 | **13** | **14** | GPIO40 |
| GPIO1 | **15** | **16** | GPIO19 · touch |
| GPIO6 · touch | **17** | **18** | GPIO16 · touch |
| GPIO7 · touch | **19** | **20** | GPIO17 · touch |
| GPIO35 | **21** | **22** | GPIO18 · touch |
| GPIO33 | **23** | **24** | GPIO34 |
| SDA, GPIO12 | **25** | **26** | SCL, GPIO13 |
| RX, GPIO59 | **27** | **28** | TX, GPIO58 |
| 3.3 V | **29** | **30** | GND |

The other headers and terminals carry no GPIOs:

| Ref | Pins |
|---|---|
| J10, AUX in | 1 GND (nearest SW4), 2 left, 3 right. They share J1's switched contacts, so a plug in J1 disconnects them |
| J3, speakers | 1 B+, 2 B−, 3 A−, 4 A+, from the board's corner inwards |
| J8, battery | 1 −, 2 + |

## Buttons, switches and LEDs

| Part | GPIO | Reads | What the official firmware does |
|---|---|---|---|
| SW3 | 2 | low when pressed | Short: volume up. Double: play or pause. 1.2 s: amplifier on or standby |
| SW4 | 46 | low when pressed | Short: volume down. 1.2 s: next input |
| SW3 + SW4 | 2, 46 | both low | **3 s: gets ready for an update, LEDs amber.** Keep this in custom firmware |
| SW2 | EN | – | Resets the chip. Not readable |
| SW5 | 55 | high is stereo, low is mono | Output mode |
| SW1 | 56 | low is battery | In the USB position it also switches on the USB-PD chip |
| D4–D7 | 57 | – | D4 is on the left, by SW4's side, D7 on the right |

## Chips

| Chip | Bus | Address | Pins |
|---|---|---|---|
| U1 TAS5825M, amplifier | Audio I²C: SDA 48, SCL 49 | 0x4C | I²S: data 42, BCLK 43, LRCLK 44. PDN 53. Its GPIO0, 1, 2 at 52, 51, 50 |
| U3 PCM1862, line-in | Audio I²C | 0x4A | I²S: MCLK 8, data 9, LRCLK 10, BCLK 11 |
| U6 INA226, current | Power I²C: SDA 12, SCL 13 | 0x40 | Alert 24. Shunt R5, 2 mΩ |
| U4 HUSB238A, USB-PD | Power I²C, only with R22 fitted, which it must not be | 0x42 | INT 38, FAULT 39 |
| U5 TPS259470A, fuse | – | – | Limit 22 and 23, fault 21, AUXOFF 20 |
| U11 TPS3808G01 | – | – | 25 |

U5's limit: both pins low 1.5 A, 22 high 3.0 A, 23 high 3.5 A, both high 5.0 A. The firmware sets it from the charger's offer. Raising it by hand can overload a charger or a battery.

## Free pins and what they can do

21 GPIOs are on J5 for your own use, plus the serial pins if you don't need the log.

| For | Use | Why these |
|---|---|---|
| Buttons, encoders, a remote's receiver | 33, 34, 35, 40, 0, 1, 3 | No special function to lose. Code for a volume knob on 33, 34 and 35 is ready: "A volume knob" in `firmware.md` |
| Potentiometer, battery voltage through a divider | 45, 47, 54 | The only free analog inputs. 0–3.3 V |
| Touch buttons behind the enclosure's wall | 6, 7, 14, 15, 16, 17, 18, 19 | Touch sensor. Keep the wires short |
| Real analog out | 4, 5 | 12-bit DAC |
| Waking from deep sleep | 0–7 | The low-power pins |
| I²C sensors and displays | 25 and 26 of J5 are the **power** bus: don't. Make a third bus on two free pins | Pull-ups on GPIO12 and 13 would change the voltage that the board asks a charger for |
| Display, SD card, more LEDs | Any free pins | SPI, RMT and PWM signals reach every pin |

## Rules

- **3.3 V only.** 5 V on any pin damages the ESP32. LEDs or sensors that need 5 V need a supply of their own and a level shifter.
- **20 mA from a pin at most, and 500 mA from the header's 3.3 V pins together.** A relay, a motor or an LED strip needs a transistor and its own supply. Both figures are cautious choices of this project, not a datasheet's.
- **GPIO60 is read at startup.** Leave it alone, or use it for something that floats at power-on.
- **Don't drive** 20, 22, 23, 53 or anything else with a chip on it.
- **GPIO12 and 13 carry the current limiter's readings** three thousand times a second. Extra traffic there delays the board's protection.
- Interrupts and tasks of your own go on core 0, away from the audio and the limiter on core 1.

## What the firmware already uses

| Resource | Used for |
|---|---|
| I²S 0 | Amplifier, out |
| I²S 1 | Line-in, in |
| I²C port 0 | Audio I²C: U1, U3 |
| I²C port 1 | Power I²C: U6, U4 |
| RMT, one TX channel | LEDs |
| USB OTG, high-speed PHY | USB audio |
| UART 0 | Log |
| Bluetooth controller and Bluedroid, both classic and LE | Music and Z_UI |
| Core 1 | `power` at priority 20, `render` (audio) at 8, `chimes` at 1 |
| Core 0 | Bluetooth, `usb` at 5, `lights` at 2, `main` |
| NVS, namespace `zboard` | Every setting. Use a namespace of your own |

The chip still has the low-power I²C, 2 SPI ports, 4 UARTs, 8 PWM channels, pulse counters, motor PWM, 2 CAN ports, an LCD interface and an SD card interface.
