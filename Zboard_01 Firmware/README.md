# Zboard_01 firmware 0.9.0

Prototype for the **ESP32-S31-WROOM-1-N16R16V** shown as U2 in the KiCad project. The build selects 16 MB flash and enables octal PSRAM with automatic size detection. The expected PSRAM size is 16 MB. The application logs the detected size on startup.

**Bench status.** The code builds for the S31. Audio, RF, switches, current readings and recovery after a real power interruption still require board tests. Start with the amplifier disconnected from speakers. Use only a suitable bench supply or the prototype's approved non-EPR power setup. U4's [BB001 ordering option](https://datasheet.lcsc.com/datasheet/pdf/4ea6514a52a5c41dd654270022eda65d.pdf?productCode=C24833806#page=19) specifies a 28 V profile. The project's power review flags negotiation before the ESP boots. Avoid EPR power on this revision. This firmware leaves the PD controller’s own settings and AUXOFF at their hardware defaults.

## Using the board

Power application starts in standby. Hold SW3 to enable audio. The ESP and radios stay on in standby so another long press can wake the amplifier. Z_UI has a power switch too, while the board runs on USB power.

The board has two Bluetooth connections. **Zboard_01** is the speaker: pair it once in the phone's Bluetooth settings. **Zboard_01 App-Control** is for Z_UI, which finds it by itself. After that first pairing the board connects the phone's music on its own whenever Z_UI connects, and Z_UI shows whether the music comes from this phone, another device or nowhere. The board never cuts off a device that is connected. `main/phones.c` holds these rules, and the [BLE contract](../Z_UI%20Speaker%20Interface%20App/iPhone%20App/BLE_PROTOCOL.md) explains how the board tells which phone is which.

| Button | Short press | Double press | Hold for 1.2 seconds |
|---|---|---|---|
| SW3, GPIO2 | Volume +5, or +2 below 20% | Play or pause Bluetooth | Amplifier on or standby |
| SW4, GPIO46 | Volume −5, or −2 from 20% down | Two volume steps | Cycle Bluetooth, line-in and USB |

SW2 resets the module. Buttons are active low. Debounce is 25 ms and the SW3 double-press window is 320 ms. Hold **both** buttons for 3 seconds with Z_UI connected to arm OTA. The LEDs turn amber. The default volume is 8%.

### Volume, bass and EQ

**The volume is a share of the loudness.** At 50% music sounds half as loud as at 100%, and at 25% a quarter: 10 dB less each time (`main/volume.h`). 1% is −66.5 dB, and 0 is silent. Before 0.8 each percent was half a decibel, so 50% was −25 dB instead of −10. **The same number is now louder**, except at the very bottom. At 25% that is 17.5 dB.

**The bass comes up as the volume goes down**, because the ear hears less of it in quiet music. Z_UI's **Low-volume bass** sets by how much. 50%, the default, gives back what the ear loses by ISO 226:2003: .48 dB in the deepest bass for each dB the volume goes down, and less and less up to about 500 Hz. 100% gives twice that, and 0 turns it off. It adds 24 dB at most, and never more than the volume took away, so the bass doesn't get louder than it is at full volume.

**The five EQ bands go from −24 to +24 dB.** To keep a boost from clipping, the board turns the amplifier's volume register up by as much as the highest boost and the music down by as much digitally. Near full volume the register has no room left. A limiter then turns the music down while it would clip, and lets go at 25 dB a second. A big boost still asks a lot of a small speaker, so raise it at low volume first.

**Each speaker has a level of its own**, from 0 down to −30 dB under full output, whatever the volume is (`main/drivers.h`). It covers all that the speaker plays: music, chimes and the measurement sweep. Z_UI has a row for each speaker that plays.

**The board lowers the levels by itself** when music draws more current than the power supply allows. The limiter described under Power limits acts at once. While it holds the sound down, the board works out what the current would have been without it, and a second later it lowers the speakers that play by as much as the music was over, in whole decibels. The volume stays where it is. So once music has played at 100%, the levels are the loudest that the speakers can play there. Only setting them by hand brings them up again. A single wild reading doesn't count, and nor does anything during a measurement.

**Each current limit has levels of its own**, five sets in all, and the board changes over one second after the power supply does. A limit without a set starts with the balance between the speakers in use so far, less what a weaker supply took off.

**The board remembers** the speakers' levels, the EQ, the low-volume bass, stereo or mono, the speaker for mono, two-way and its crossover, the room correction, karaoke and the chimes' volume. It writes them about a second after the last change. It does not remember the volume or the input.

### Lights and sounds

D4 to D7 show the input: Bluetooth is blue, line-in blue-green and USB purple. One color melts into the next. The LED slider in Z_UI sets the brightness of everything but the amber.

| Event | Lights | Sound |
|---|---|---|
| Switched on | Open from the middle outwards | A long, low “wooo” that rises like a reactor starting |
| Switched off | Close into the middle, which glows once more | The same “wooo” sliding down as it powers down. None after a fault. |
| Bluetooth without a phone | Slow, soft pulse | None |
| Phone connects | Brighten, then stay solid | Two soft notes, sliding up |
| Phone disconnects | Back to the pulse | One long note, sliding down |
| Input changed | Fade to the new color | A short “woo”, which ends on a different note for each input |
| Volume changed | A light swells and glides to the right for louder, to the left for quieter | None |
| Play or pause (Bluetooth) | Light spreads outwards, or shade draws inwards | None |

The sounds mix with the music and peak between −10 and −17 dBFS. They stay off in standby and during a room measurement.

They have a volume of their own, whatever the master is, even when it is muted. It starts at 50 and Z_UI sets it. Its scale is half a decibel for each percent, so at 50 they are as loud as music at 18%. At 0 there are none. The board remembers the setting, and plays the current input's sound once, half a second after the last change, so that you can judge it.

The amplifier has one volume register for everything, so while a sound plays the register holds the louder of the two volumes, and the board turns the other one down digitally (`main/blend.h`). It never raises the register while a block of music that expects the lower value is still waiting to be played, so the music cannot jump. It can dip by up to 3.5 dB for a few hundredths of a second as the register moves.

Each is a stack of up to nine synth layers with a quiet hum behind it, too much to work out during playback. The board draws all seven into PSRAM once, just after it starts. `main/lights.c` and `main/chime.c` hold the animations and the sounds. Both run on a computer too, for the tests.

### Output modes

Z_UI's **Output** row steps through three modes.

| Mode | Speaker A | Speaker B |
|---|---|---|
| Stereo 1-way | Left, full range | Right, full range |
| Mono 1-way | (L + R)/2, full range | Silent. Z_UI’s **Plays on** row swaps the two. |
| Mono 2-way | (L + R)/2 below the crossover, for a woofer | (L + R)/2 above the crossover, for a tweeter |

The crossover is a fourth-order Linkwitz-Riley at 24 dB per octave. It defaults to 3 kHz and the **Crossover** row sets it from 1 to 8 kHz in 100 Hz steps. It is the last step before the amplifier, so the chimes and the room measurement go through it too. Set it at or above the lowest crossover frequency the tweeter's datasheet allows.

In Mono 1-way the board sends the unused output digital silence, which the amplifier then mutes. The [TAS5825M](https://www.ti.com/lit/ds/symlink/tas5825m.pdf) cannot switch off one output on its own, so that output still idles.

**Choose Mono 2-way before connecting a tweeter to speaker B.** Both other modes send it bass, and so does firmware older than 0.5. Two-way and the crossover survive a power cut. A capacitor in series with the tweeter is still worth having, because it also blocks faults the firmware cannot.

SW5 sets stereo or mono, with high for stereo. The app can override it until the switch moves again, and the board remembers that through a power cut. Moving the switch while the power is off counts too. In two-way the board ignores SW5, so that a bump cannot send bass to the tweeter.

### USB audio

Connect J6 to a computer, phone or tablet and choose **Zboard_01** as its sound output. Then hold SW4 until the LEDs turn purple, or pick USB-C Audio in Z_UI. The button cycle skips USB unless a host is connected and awake. J6 carries data only, so the board still needs its own power on J2 or a battery. Use a USB cable with data wires. With a charge-only cable the board never shows up, although GPIO25 still reports J6 as plugged in.

The host's volume and mute set the board's volume while USB is the active input. It works in 0.5 dB steps from −50 dB, which is silent, to 0 dB, and the board shows the percentage that sounds as loud. Changing the volume on the board or in Z_UI also works, but the host's slider does not move to match, and its next change takes over from there. Choosing USB keeps the current board volume. Play, pause and track names stay with Bluetooth.

### Line-in

Nothing on the board tells the ESP32 whether a plug is in J1. With an empty jack, U3's inputs float and pick up USB traffic from J6. While a computer streams audio over J6, that reaches −61 dBFS and sounds like a 1 kHz whine. A connected source holds the inputs steady and stops it.

A gate therefore sends pure silence until music plays. USB leakage comes in short bursts, once a millisecond, and music fills the time between them, so the gate opens on sound that is both continuous and above −80 dBFS. It opens in about 15 ms and closes after 1.5 seconds of quiet. To stop the noise at its source, bridge all three pins of J10. That grounds both inputs whenever J1 is empty, and plugging into J1 disconnects J10 again. Leave J10 open if you wire another input to it.

### Singing and source separation

Turn on **Karaoke** in Mode for the estimated backing, or **A cappella** under Custom Elements for the estimated vocals. Turning the active option off restores the original. The last selection persists. The model processes any input. While it runs, the music plays 15,360 samples late, about a third of a second, so a video's picture runs ahead of its sound, and switching it on starts with a third of a second of silence. The mic skips the model and stays immediate. Expect some vocal remnants and slightly duller cymbals.

This is the centre network of [Zieve_02](model/karaoke/Zieve_02/README.md), in `main/zieve`. Measured on the board at 48 kHz, it takes 51% of the time there is on average and 62% at worst, without a gap. The full model does not run in real time on this board. It took 307% of the time there is, about 64 ms for every 21.3 ms of music. Reading the 4 MB of weights in its stereo network took 37 ms of that, because the processor gets 112 MB/s from PSRAM (DMA reached 205 MB/s). The rest took 27 ms, which is too long by itself. The simulator behind its earlier estimate of 63% treats memory as free. Its code for this chip is kept in `model/karaoke/Zieve_02/simulation/realtime`.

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

## Update from a Mac

`tools/zboard.swift` sends updates over Bluetooth LE. Once the board trusts a Mac, that Mac can update it without anyone touching the buttons.

```sh
mkdir -p build
swiftc -O tools/zboard.swift -o build/zboard
build/zboard key build/update_key.h
idf.py --preview -DZBOARD_UPDATE_KEY="$PWD/build/update_key.h" build
build/zboard send build/zboard_01.bin
```

`key` makes a P-256 key in the Mac's Secure Enclave the first time and writes its public half for the build. The private half cannot leave that Mac. The first build with the key still needs both buttons held when `send` asks for it. From then on the board checks the Mac's signature instead. Each signature covers a random number that the board makes for that connection, so a recorded update cannot be sent again.

Keep building with the same key. A build without `ZBOARD_UPDATE_KEY` trusts no computer, and the board then goes back to needing its buttons. Any board with the key in its firmware lets this Mac update it, so think before giving such a build to someone else.

Close Z_UI on the phone first, since the board takes one BLE connection at a time. macOS asks once whether the app running the tool may use Bluetooth. After the restart, the tool reads the version back to check that the update held. `build/zboard state` prints the board's state, and `build/zboard tell '{"cmd":"vol","value":20}'` sends a command. An update is about 1.9 MB and takes about a minute and a half.

## Publish a release for Z_UI

Z_UI looks for new firmware in this repository's GitHub releases and installs it over Bluetooth. A release is signed once, by the Mac that holds the key, and every board built with that key takes it without its buttons. The board also refuses a release that isn't newer than what it runs, so nobody can send an old one again.

1. Set `PROJECT_VER` in `CMakeLists.txt` to three numbers, higher than the last release. Build with `ZBOARD_UPDATE_KEY`, as above.
2. Try the image on a board with `build/zboard send`.
3. Sign it. This writes `zboard_01.bin` and `zboard_01.json` into the folder, and refuses an image that doesn't contain this Mac's key.

   ```sh
   build/zboard release build/zboard_01.bin build/release
   ```

4. Make a release with the tag `firmware-` and the version, with those two files as its assets. Keep their names. Z_UI shows the release's text as the notes.

   ```sh
   gh release create firmware-0.9.0 build/release/zboard_01.bin build/release/zboard_01.json \
     --repo sandgum/Triangulate-Zboard_01 --title "Zboard_01 firmware 0.9.0" --notes "What changed"
   ```

   GitHub's website does the same: Releases, then Draft a new release. GitHub keeps its list for a minute, and Z_UI looks when it opens and then at most once an hour. So reopen Z_UI if it misses a new release.

`build/zboard install build/release` installs such a folder the way Z_UI does. It needs a board that runs an older version, 0.6.0 or later. To go back to an older version, use `send`.

A release carries this Mac's public key, so a board that installs it accepts this Mac's updates from then on. Someone building their own firmware should make their own key.

If the board was on when an update began, it comes back on by itself with the same input and volume. That happens about five seconds after the restart, once the new firmware has passed its checks. It also comes back on if the update stops half way. A board that was in standby stays there. Music from a phone stays paused.

## Update from either app

1. Build the same project with the new `PROJECT_VER` and transfer **only `build/zboard_01.bin`** to the phone. Keep the project name `zboard_01` and the partition layout. Bootloader and partition changes need a wired installation.
2. Open the connected board's device sheet. Hold both buttons until amber, then tap **⋯** and **Choose a file…** within 60 seconds. Keep the phone nearby, the app in the foreground and power stable.
3. The board goes into standby and accepts one acknowledged BLE write at a time. If interrupted, reconnect and repeat from the beginning. After acceptance, reconnect after restart and check the firmware version. If the board was on, it comes back on by itself.
4. First boot confirms the candidate after startup, BLE advertising and the PSRAM size check. Failure to meet these checks within 15 seconds requests rollback. A reset before confirmation also permits bootloader rollback if a valid earlier image exists. There is no automatic check of speaker output.

The [BLE contract](../Z_UI%20Speaker%20Interface%20App/iPhone%20App/BLE_PROTOCOL.md) documents the binary update frames, JSON controls and room calibration. Physical arming or a signature from the trusted computer, SHA-256, ESP image validation and project name matching protect against mistakes and corruption. With the buttons held, the prototype accepts unsigned custom images. It does not restrict normal BLE commands to a bonded owner. Use trusted builds and a controlled environment. For deployment, provision signed image verification and authenticated control access.

## Power limits

U5 cuts the board's power when the current stays above its limit for longer than about 5 ms, which a loud bass note can do. Two things in `main/power.c` prevent that.

**The limit follows the power supply.** On USB power, U4 asks the charger for a voltage and takes it only if the charger offers enough current with it. R25 and R26 set both, so the voltage that U6 measures says how much current there is. At any other voltage, and on a battery, U5 stays at 1.5 A and the board under 1.3 A.

| R25 | R26 | U4 asks for | U5 | The board keeps under |
|---|---|---|---|---|
| 10k, as drawn | 10k, as drawn | 15 V at 2.25 A or more | 3.0 A | 2.1 A, about 32 W |
| 19.1k | 21k | 20 V at 3 A | 3.0 A | 2.55 A, about 51 W |

Change both resistors or neither: at 20 V the board counts on 3 A. With the second pair, a charger that has no 3 A at 20 V gives 15 V if it has 3 A there, and the board keeps to the first row's limit. Never leave R25 off, since U4 then asks for as much as 28 V. U4 needs 18.05–19.95k for 20 V and 19.95–22.05k for 3 A. The second pair has not been tried on a board yet.

**R22 must be left off the board.** With R22 fitted, U4 starts in its I²C mode and waits at 5 V for the ESP32 to choose a voltage. It keeps Q4 off meanwhile, and U5 needs about 7.9 V to switch on, so the ESP32 never gets power and the board can't start from USB-C. Without R22, U4 reads R25 and R26 as its settings and negotiates by itself, but no longer answers on I²C. If U4 does answer, say on a board that also has a battery, the firmware reads the contract from it and picks the highest of U5's four limits that the contract covers: 1.5 A, 3.0 A, 3.5 A or 5.0 A.

**The sound turns down before U5 acts.** U6 raises its alert pin about half a millisecond after the current passes the board's own limit. The board then lowers the amplifier's volume register at once, by as much as the reading calls for. It holds that for 1.5 seconds and comes back up half a decibel at a time. `main/limit.c` holds the arithmetic. Measured on the board with full-volume bass at the 1.5 A limit, the current stayed above U5's lowest possible limit for at most 2.0 ms, and the supply stayed above 13.9 V. At the 3.0 A limit, bass thumps at volume 94 peaked at 2.33 A, below the 2.69 A where U5 can first act.

A charger that can't give any of these leaves the board at its lowest limit. `build/zboard tell '{"cmd":"power"}'` prints `power`: the contract in mV and mA, U5's limit and the board's own in mA, the highest volume allowed at the moment in percent, and how often the sound was turned down.

## Hardware and signal path

| Circuit | ESP32-S31 GPIOs | Behavior |
|---|---|---|
| U1 [TAS5825M](https://www.ti.com/lit/ds/symlink/tas5825m.pdf) | 42 data, 43 BCLK, 44 LRCLK, 53 PDN | Philips I²S stereo, 16-bit, 0x4c on the audio bus. Volume register 0x4c runs from mute to 0 dB. |
| U3 [PCM1862](https://www.ti.com/lit/ds/symlink/pcm1862.pdf) | 8 MCLK, 9 data, 10 LRCLK, 11 BCLK | 0x4a, slave I²S in 32-bit slots at 48 kHz. Uses reset VINL1/R1 input selection. MCLK must come from the audio PLL. U3 cannot lock to the uneven clock divided from the 40 MHz crystal, and line-in is then silent. Availability means U3 acknowledged a probe. J1 has no GPIO jack detector, so `main/gate.c` mutes line-in while nothing plays. |
| Audio I²C | 48 SDA, 49 SCL | U1 and U3 |
| Power I²C | 12 SDA, 13 SCL | U6 [INA226](https://www.ti.com/lit/ds/symlink/ina226.pdf) at 0x40. A shunt reading every 0.3 ms using R5 = 2 mΩ, and its alert on GPIO24. U4 [HUSB238A](https://github.com/Pythonic-Rainbow/HUSB238A) at 0x42, only with R22 fitted. |
| J6 USB | USB OTG D+ and D−, 25 USB_AUDIO_PRESENT | USB Audio Class 1 speaker at full speed, 48 kHz 16-bit stereo. U11 pulls GPIO25 low when J6 has no 5 V. |
| U5 [TPS259470A](https://www.ti.com/lit/ds/symlink/tps25947.pdf) | 22 and 23 current limit, 21 fault | 1.5 A, 3.0 A, 3.5 A or 5.0 A. A fault puts the amplifier in standby. |
| Status | 55 SW5, 56 BAT_MODE_N | Battery mode active low |
| D4–D7 | 57 | Four GRB WS2812 LEDs |

Bluetooth Classic uses the IDF SBC A2DP sink, AVRCP controller for transport and metadata, and AVRCP target for absolute volume. Track position comes from the phone. Previous sends the standard backward command. The phone decides whether to restart or skip. Arbitrary Bluetooth seek is unavailable. BLE runs alongside audio. The DSP applies room trim and up to eight correction filters before five EQ bands, the low-volume bass and the limiter. Room calibration replaces playback with a six-second sweep at the current volume. Start low. Settings persist in NVS.

USB audio runs on the amplifier's clock. The board tells the host to send slightly more or less audio so that a 43 ms buffer stays half full, which adds about 21 ms of latency. The link is held at full speed although the port is capable of high speed. Packets then arrive every 1 ms instead of every 125 µs, so a late interrupt does not cost audio. The USB vendor and product IDs are Espressif's and only suit prototypes. A product needs its own.

Wi-Fi streaming and multi-board playback are outside this draft. The firmware works out what U4 negotiated and leaves the choice of voltage to it.

## Verification

Run the portable tests from this directory with a C11 compiler.

```sh
cc -std=c11 -O2 -Imain tests/core.c main/buttons.c main/chime.c main/dsp.c main/gate.c main/lights.c main/limit.c main/separator.c -lm -o core-test
./core-test
```

For the first hardware test, check the PSRAM log, SW5 polarity, GPIO53 standby level and INA226 readings against bench instruments. Check BCLK and LRCLK at 44.1 and 48 kHz, then test line-in, Bluetooth and USB at low volume. Leave USB playing for several minutes to check that its clock stays in step. Verify the board name, metadata, volume changes from every source and reconnect behavior on both platforms. Exercise a cancelled transfer before a complete update and check rollback with a deliberately unconfirmed test build on a recoverable board.
