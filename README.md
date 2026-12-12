# Triangulate Zboard_01 Smart Amplifier
## Pitch
Smart amplifier designed to make DIY speaker prototyping easier than ever before, while achieving sound quality, UX, and a feature-set that approaches or even surpasses big-name speaker brands.

Zboard_01 is an all-in-one solution that makes it easy for complete beginners to make or modify their own speakers, while being infinitely customisable and full of potential for advanced tinkerers and makers.

How? The hardware and firmware in this product is open-source, and the companion app (Android and iOS) can be customised to support extra functions through custom firmware on the board. All hardware on the board is easy to take advantage of for any function, enabling unbounded possibilities.

## Features

* 38W per channel output into 4 ohms, screw terminal blocks
* Bluetooth 5.4 Classic, Bluetooth LE, WiFi, Thread 1.4, and Zigbee 3.0 support
* Firmware has built-in DSP algorithms
* ESD-protected USB-PD input support, from 9V to 20V 5A
* Voltage and current-protected DC input support from 9V to 21V 5A (supports 3S-5S Li-ion/LiPo battery packs)
* Stereo single-ended 3.5mm audio jack input, alternate input through DuPont connectors
* USB digital audio input via second USB-C port
* Precise current and voltage monitoring
* Ability to switch between stereo and mono (2-way) output
* Pair multiple Zboard_01s together for true wireless stereo and multi-room audio (coming soon)
* iOS and Android companion app support
* 21 free GPIOs to ESP32-S31 broken out
* UART/JTAG pins to ESP32-S31 broken out
* Test pads for almost every signal on board
* Possible future feature: Karaoke/acapella mode that isolates instruments/vocals using onboard ML model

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

## PCB

### Schematic

