<!-- boardrepo-badge:v1 -->
[![View on BoardRepo](https://boardrepo.com/badge/github.svg?v=2)](https://boardrepo.com/b/8b1500c8-3ac5-4464-a3dc-79c66504b8c5?ref=github-readme)
<!-- /boardrepo-badge:v1 -->

Paste this into your AI agent to install the skill (Claude Code, ChatGPT Codex, Google Antigravity) ↓

```
Install the skill "Zboard Speaker Skill/zboard-speaker" from https://github.com/sandgum/Triangulate-Zboard_01
```

# Triangulate Zboard_01 Smart Amplifier

<img width="1920" height="1025" alt="Zboard_01 Enclosure and PCB Outline-2026-12-12 232346" src="https://github.com/user-attachments/assets/4769c9ec-0df5-4e24-be2c-98933d3be6ec" />

## Pitch
Smart amplifier designed to make DIY speaker prototyping easier than ever before, while achieving sound quality, UX, and a featureset that approaches or even surpasses big-name speaker brands.

Zboard_01 is an all-in-one solution that makes it easy for complete beginners to make or modify their own speakers, while being infinitely customisable and full of potential for advanced tinkerers and makers.

How? The hardware and firmware in this product is open-source, and the companion app (Android and iOS) can be customised to support extra functions through custom firmware on the board. All hardware on the board is easy to take advantage of for any function, and now there's even an AI agent skill that can design an entire Zboard-based speaker from scratch.

<img width="1920" height="1025" alt="Zboard_01 Enclosure and PCB Outline-2026-12-12 232247" src="https://github.com/user-attachments/assets/59926727-e86f-47f4-98ed-07098491062b" />

## Features

* **38W per channel output into 4 ohms, screw terminal blocks**
* **Bluetooth 5.4 Classic, Bluetooth LE, WiFi, Thread 1.4, and Zigbee 3.0 support**
* Firmware has built-in DSP algorithms
* ESD-protected USB-PD input support, from 9V to 20V 5A
* Voltage and current-protected DC input support from 9V to 21V 5A (supports 3S-5S Li-ion/LiPo battery packs)
* Stereo single-ended 3.5mm audio jack input, alternate input through DuPont connectors
* USB digital audio input via second USB-C port
* Precise current and voltage monitoring
* **Ability to switch between stereo and mono (2-way) output**
* **Pair multiple Zboard_01s together for true wireless stereo and multi-room audio (coming soon)**
* **iOS and Android companion app with ability to add custom controls**
* **Fully-featured AI agent skill for end-to-end Zboard speaker designs**
* 21 free GPIOs to ESP32-S31 broken out
* UART/JTAG pins to ESP32-S31 broken out
* Test pads for almost every signal on board
* **Experimental on-device AI karaoke mode with adjustable microphone mixing during Bluetooth playback**

<img width="1920" height="1025" alt="Zboard_01 Enclosure and PCB Outline-2026-12-12 232525" src="https://github.com/user-attachments/assets/24faa2aa-dd68-4bef-b739-d76517e465bd" />

## Usages With Stock Firmware

* Two Zboard_01s can be used to retrofit a pair of existing 2-way bookshelf speakers to turn them into smart active speakers. The very small footprint of the board coupled with enclosures designed to fit into existing speaker terminal cutouts makes installation very easy.
* One Zboard_01 can also be used as a standalone stereo streaming amplifier for off-the-shelf speakers, coupled with an amplifier enclosure. Can also have a small screen attached to it, which will be supported in future firmware.
* Can also be used as the heart of a mono speaker, custom or off-the-shelf. Examples include a power tool battery-powered Bluetooth speaker, a Sonos-style singular active speaker etc.
* Can even be used as an exciter driver, being used for sound panel speakers or enabling strong haptic feedback on gaming chairs, immersive theatres etc.

## Potential Usage Ideas With Custom Firmware

* Guitar amp with advanced signal processing and other settings, tuneable via the app or external potentiometers
* Speaker test bench, measuring TS parameters with current monitoring, enabling speaker driver prototyping
* Speaker or amp hosting its own music library through an external SD card or USB drive. Could even stream this to other speakers, acting as a mini music server
* Literally anything you (or your AI agent) can think of!!

### NOTE:
If you are building a battery-powered speaker with Zboard_01, be advised that the board **DOES NOT** have any form of battery charging circuitry, and **CANNOT** output power from any USB-C port.

That is why any batteries are **MUST HAVE EXTERNAL CHARGING AND BATTERY MANAGEMENT CIRCUITS** for your safety

The easiest way to get these is by using **power tool batteries**, which already have BMS systems built-in, and an easy way to charge them

## Get Started

* Wire in your speaker drivers to the screw terminal blocks. Ensure the polarity is correct.
* Wire in either your choice of battery (power tool battery highly recommended), DC power supply, or plug a suitable PD power supply to the USB port
* Switch the two switches on the board to select either from battery or PD supplies, and to select between 1-way stereo or 2-way mono modes
* Install the app and follow set up instructions

## Firmware

The [ESP32-S31 firmware guide](Zboard_01%20Firmware/README.md) covers the prototype's supported inputs, controls, initial flash, companion app updates and hardware checks.

## PCB

### Schematics
<img width="1123" height="794" alt="Zboard_01 Audio Board" src="https://github.com/user-attachments/assets/9cb39e4c-3d7f-4a2c-a747-694f3c475f07" />
<img width="1123" height="794" alt="Zboard_01 Audio Board-Power" src="https://github.com/user-attachments/assets/fec8d2f4-ff88-4d91-8c21-5a7b4505bcaa" />

### PCB Layout

PCB layers (left to right, going top to bottom)
* Front copper
* Inner copper 1
* Inner copper 2
* Back copper
* Front soldermask
* Back soldermask
* Front silkscreen
* Back silkscreem

<img width="247" height="232" alt="Zboard_01 Audio Board_Front_Layer" src="https://github.com/user-attachments/assets/26f1106a-f0a7-4b3d-bd5a-b71175c15222" />
<img width="247" height="232" alt="Zboard_01 Audio Board_In1_Layer" src="https://github.com/user-attachments/assets/e7c66a44-7b5c-433b-bf32-51b7236ca225" />
<img width="247" height="232" alt="Zboard_01 Audio Board_In2_Layer" src="https://github.com/user-attachments/assets/661ad32c-de10-4878-a49d-5b514718c238" />
<img width="247" height="232" alt="Zboard_01 Audio Board_Back_Layer" src="https://github.com/user-attachments/assets/c9ae26f2-9b4c-4d8d-b7f2-32aae9abc9b9" />
<img width="247" height="232" alt="Zboard_01 Audio Board_Front_Solder_Mask_Layer" src="https://github.com/user-attachments/assets/b8a6fdd6-d671-41f9-9b40-eb94611b2bf2" />
<img width="247" height="232" alt="Zboard_01 Audio Board_Back_Solder_Mask_Layer" src="https://github.com/user-attachments/assets/e5a9b60e-e335-4eb1-8149-5f410871fc11" />
<img width="247" height="232" alt="Zboard_01 Audio Board_Front_Silkscreen_Layer" src="https://github.com/user-attachments/assets/1d9be4b6-9836-45cb-8fa1-962729283fa6" />
<img width="247" height="232" alt="Zboard_01 Audio Board_Back_Silkscreen_Layer" src="https://github.com/user-attachments/assets/a6b12769-070a-46ba-8f5d-fd2d78d8a59c" />






