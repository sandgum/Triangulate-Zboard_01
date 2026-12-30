# Zboard_01: specs and dimensions

Contents: [What it is](#what-it-is) · [Specs](#specs) · [What limits the loudness](#what-limits-the-loudness) · [Power](#power) · [Connectors and their mates](#connectors-and-their-mates) · [Search terms](#search-terms) · [Dimensions](#dimensions) · [Fitting it into an enclosure](#fitting-it-into-an-enclosure) · [Chips](#chips) · [Not known yet](#not-known-yet)

The same numbers are in `assets/board.json`, which the scripts read. The 3D models are `assets/zboard_01.glb` (coloured, 139 named parts, for renders) and `assets/zboard_01.step` (simple solids, for CAD). Everything here comes from the board's KiCad files, its firmware 0.9.0 and the makers' datasheets.

## What it is

A two-channel smart amplifier for building your own speaker: a TAS5825M class-D amplifier and an ESP32-S31 with Bluetooth, on one 65.4 × 61.4 mm board. It plays Bluetooth audio, USB audio and line-in. The Z_UI app (iPhone and Android) controls it over Bluetooth LE. The firmware is on GitHub in `sandgum/Triangulate-Zboard_01` and can be changed.

## Specs

| | |
|---|---|
| Speaker outputs | 2, bridge-tied (BTL). Neither wire of a speaker may touch ground or the other speaker's wires |
| Speaker impedance | 4 Ω or more on each output, by the drivers' **nominal** rating. The outputs can't be joined for more power |
| Output modes | Stereo; mono on one output; mono 2-way: A plays below the crossover, B above it |
| Crossover | Linkwitz-Riley, 24 dB an octave, 1–8 kHz in 100 Hz steps, 3 kHz by default |
| EQ | 5 bands at 60, 250, 1000, 4000 and 12000 Hz, Q 1, ±24 dB in 2 dB steps |
| Other sound settings | Volume, low-volume bass, a level for each speaker (0 to −30 dB), room correction with 8 filters, karaoke |
| Inputs | Bluetooth (SBC, A2DP), USB audio (48 kHz, 16-bit, full speed), 3.5 mm line-in. A microphone preamp can use line-in too |
| Radio | ESP32-S31: Bluetooth 5.4 classic and LE, Wi-Fi, Thread and Zigbee. The firmware uses only Bluetooth |
| Memory | 16 MB flash, 16 MB PSRAM |
| Free pins | 21 GPIOs on a 2 × 15 pin header, 3.3 V only: see `gpio.md` |
| Lights, buttons, switches | 4 RGB LEDs; 2 buttons and a reset button; 2 slide switches |
| Board | 65.4 × 61.386 × 1.6 mm, 4 layers, 20.4 mm tall at the highest part |

## What limits the loudness

Work these out for the driver and the power supply before choosing anything. `scripts/acoustics.py` does it.

1. **The supply's voltage.** The outputs reach about 0.915 × the supply voltage at 1% distortion into 6 Ω ([TAS5825M](https://www.ti.com/lit/ds/symlink/tas5825m.pdf): 14.5 W at 14.4 V). At 15 V that is 13.8 V peak.

   | Supply | 8 Ω | 6 Ω | 4 Ω | Watts for each speaker, sine at 1% distortion |
   |---|---|---|---|---|
   | 12 V | 7.7 | 10 | 15 | 3S battery |
   | 15 V | 12 | 16 | 23 | USB-C as built, or a 4S battery |
   | 18 V | 17 | 23 | 33 | 5S battery |
   | 20 V | 21 | 28 | 38 | USB-C after the resistor change |

2. **The supply's current.** The board keeps its own draw under a limit and turns the sound down at once above it. As built on USB-C that is 2.1 A at 15 V, about 32 W in and 28 W out for both speakers together. On a battery it is 1.3 A, so 14–23 W in, depending on its voltage. Music's average is far below its peaks, but the limiter acts on peaks of a few milliseconds.
3. **The driver**: its thermal power, and its excursion below the box's tuning.

**Full volume is too much for any supply.** At 0 dB the amplifier wants 29.5 V peak, and the board has at most 21 V. So with every level at 0 dB, loud music clips above about 63% volume at 15 V. The **speaker levels** in Z_UI fix that: at −7 dB for 15 V, 100% volume is the most that the board can play cleanly. The acoustics script works out the levels for the driver, and the guide has to tell the user to set them.

## Power

| | USB-C, J2 | Battery, J8 |
|---|---|---|
| Voltage | 9–20 V by USB PD. The board asks for 15 V | 9–21 V: 3S, 4S or 5S lithium-ion |
| Charger | At least 15 V at 2.25 A, so a 45 W or bigger PD charger | Its own charger: the board can't charge a battery |
| Not usable | Chargers that only give 5 V. Any charger above 100 W (28 V "EPR"): the PD chip on the board could take 28 V, which is beyond the other parts | Bare cells without a protection board (BMS) |
| Current limit of the board | 2.1 A, about 32 W | 1.3 A, 14–23 W |
| SW1, the slide switch | On USB | On battery |

- Below about 8 V the board switches off, and above about 22.3 V too.
- **There is no fuse on the battery input.** Put a 3 A fuse in the battery's positive wire, close to the battery. This belongs in the BoM of every battery speaker.
- Use packs with a protection board and a matching charger. Cordless-tool packs (18 V, 5S) are the simplest safe choice: adapters with wires are cheap, and the pack charges in its own charger.
- Don't connect USB-C and a battery to share the load. SW1 picks one.
- Idle, the board draws about 1–2 W. A battery speaker should have a real off switch, or the pack's own.
- **A 20 V option exists but is untested**: R25 at 19.1 kΩ and R26 at 21 kΩ make the board ask for 20 V at 3 A, and its limit becomes 2.55 A, about 51 W. Mention it only to someone who solders 0402 parts and asks for more power, and say that it hasn't been tried.
- R22 has to be missing from the board. With it fitted, the board stays at 5 V and never starts from USB-C.

## Connectors and their mates

| Ref | What | On the board | What fits it |
|---|---|---|---|
| J2 | USB-C power | HRO TYPE-C-31-M-12 | Any USB-C cable rated for the charger |
| J6 | USB-C audio, and wired flashing. No power | HRO TYPE-C-31-M-12 | A USB-C cable with data wires |
| J1 | 3.5 mm stereo line-in, about 1 V RMS | Same Sky SJ1-3525N | 3.5 mm TRS plug |
| J3 | Speakers: **B+, B−, A−, A+** from the board's corner inwards | Phoenix 1715747, 4 screw terminals, 5.08 mm | 0.13–2.5 mm² (AWG 26–14) wire, 6 mm stripped |
| J8 | Battery: + nearer the ESP32, − nearer D8 | Phoenix 1715721, 2 screw terminals, 5.08 mm | the same |
| J5 | GPIO header, 2 × 15 pins | Ckmtw B-2100S30P-B110, 2.54 mm male | 2.54 mm Dupont sockets, or a 2 × 15 IDC ribbon |
| J10 | A second line input: GND, left, right | PZ254-1-03-W-8.5, 3 pins at a right angle, 2.54 mm | 3-way Dupont socket. Bridging all three pins silences an empty J1 |

The printing on the board says which terminal is which. Trust it over any table.

## Search terms

Ready for a shop's search box. Add the region's own words and units.

| Part | Search for | Must have |
|---|---|---|
| Full-range driver | "full range speaker driver 4 ohm 3 inch", "2.5 inch full range neodymium 4 ohm" | 4–8 Ω, 10–40 W, a datasheet with Fs, Qts, Vas, Xmax and Sd |
| Woofer and tweeter | "4 inch woofer 4 ohm", "19 mm dome tweeter 4 ohm" | The same for the woofer. For the tweeter: Fs, and the lowest crossover frequency its maker allows |
| Passive radiator | "passive radiator 3 inch", "4 inch passive radiator" | Fs, moving mass, Sd, Xmax, and a way to add weight |
| Charger | "USB-C PD charger 45W 15V 3A", "65W GaN PD charger" | 15 V at 2.25 A or more. Not above 100 W |
| Battery | "18V 5S tool battery adapter with wires", "14.8V 4S BMS pack 5A" | A protection board, 3 A or more, its own charger |
| Fuse | "inline fuse holder 16 AWG", "3A blade fuse" | In the positive wire, by the battery |
| Speaker wire | "18 AWG speaker wire", "0.75 mm² speaker cable" | Copper, not copper-clad aluminium |
| Board screws | "M2.5 x 6 pan head screw", "M2.5 heat set insert" | See the two holes below |
| USB-C panel port | "USB-C panel mount extension 100W 20 cm" | Only if the board can't sit at the enclosure's wall. All wires present, 5 A, for J2 |

## Dimensions

Millimetres. Look at the side with the parts, the two USB-C sockets towards you. **The origin is the corner nearest you on the left**, by J6. X goes right, Y away from you, Z up. Z = 0 is the underside of the board and 1.6 its top.

```
 y=61.4  ┌──────[antenna, U2]──[J8 + −]─[D8]─[J3 A+ A− B− B+]┐   rear: terminals and antenna
         │ J5    ESP32-S31                                    │
         │ 2×15  module             L1 L2 L3 L4               │
         │ pins                     U1 amplifier              │
         │       SW5                C46   C45                 │
 y=12.8  │ (O)   SW1            ● ● ● ● LEDs               (O)│   two holes
         └─[J6]───[J1]───[J10]──[SW4]──[SW3]──────────[J2]────┘   front: ports and buttons
 x=0       USB-C  3.5 mm  AUX    vol −  vol +        USB-C power   x=65.4
```

| Feature | X | Y | Z | Size |
|---|---|---|---|---|
| Outline | 0 – 65.4 | 0 – 61.386 | 0 – 1.6 | Corners R2. A 4.8 × 1.5 notch in the front edge at x 16.2–21.0, for J1 |
| Mounting holes | 3.1 and 62.3 | 12.8 | through | Ø3.0, 59.2 apart, room for a Ø6 head. **There are only two** |
| J2, USB-C power | centre 59.08 | face 0.93 inside the edge | centre 3.33 | Shell 8.94 × 3.16 |
| J6, USB-C audio | centre 5.80 | the same | 3.33 | Shell 8.94 × 3.16 |
| J1, line-in | centre 18.60 | nose ends at −2.3 | 4.10 | Nose Ø6 |
| J10, AUX | 25.4 – 33.0 | pins point forwards, end at 0.44 | to 4.1 | Pin 1 (GND) at x 31.74, left 29.20, right 26.66 |
| SW3, volume up | 47.50 | 4.70 | top 6.6 | Cap Ø3.5, 0.25 travel, 250 gf |
| SW4, volume down | 38.60 | 4.75 | top 6.6 | the same |
| SW2, reset | 15.50 | 16.30 | top 6.6 | the same |
| SW1, power source | 24.75 | 15.35 | top 3.0 | Its lever is on the side towards the terminals. With the ports towards you: **left is battery, right is USB** |
| SW5, stereo or mono | 24.70 | 21.70 | top 3.0 | The same: **left is mono, right is stereo** |
| D4, D5, D6, D7 | 35.3, 39.7, 44.0, 48.3 | 10.90 | top 2.44 | 2.2 × 2.1, shining upwards |
| J5, GPIO | 0.69 – 5.77 | 20.18 – 58.28 | top 10.14 | Pin 1 at (1.96, 57.01) |
| J3, speakers | 43.95 – 65.01 | 50.4 – 60.2 | top 15.4 | Poles at x 46.49 A+, 51.57 A−, 56.65 B−, 61.73 B+. Screws at y 55.6 |
| J8, battery | 27.48 – 38.38 | 50.4 – 60.2 | top 15.4 | + at x 30.02, − at 35.10 |
| U2, ESP32 module | 7.3 – 25.3 | 35.9 – 61.4 | top 4.74 | The antenna is its last 6 mm, at the rear edge |
| D8, battery diode | 38.46 – 42.91 | 50.28 – 60.53 | top **20.38** | The tallest part. Its metal tab is live |
| C45 and C46 | 43.2 – 55.2, 29.9 – 41.9 | 12.7 – 23.0 | top 12.1 | |
| L1 to L4 | 36.5 – 64.6 | 29.3 – 46.9 | top 6.6 | |
| Underside | | | to −2 | No parts, only the ends of leads |

The space it needs is 65.4 × 63.7 × 26 mm including J1's nose, 5 mm standoffs and trimmed leads, plus about 25 mm behind the terminals to bend wire.

## Fitting it into an enclosure

- **Two screws hold one edge only.** The front edge has the holes. Support the rear edge too, or pushing a cable in bends the board: a ledge or hook at x 25.5–27.3 (free on both sides of the board, between U2 and J8) and a rest from below at x 57–63. `scripts/zcad.py` makes all of this (`board_posts` and `board_rests`).
- **Standoffs of 5 mm or more** clear the leads underneath. The holes are Ø3.0, so M3 screws bind. Use M2.5.
- **Ports sit 0.93 mm inside the edge.** A cable's plug has to reach them through the wall, so the opening must let in the plug's plastic body: 13 × 8 mm for USB-C and Ø10 for the jack, or keep the wall there under 1.5 mm.
- **SW3 and SW4 must stay reachable.** Holding both for 3 seconds is the only way to install custom firmware and to recover. They point up from the board, so give them plungers or a flexible tongue in the panel above them.
- **The LEDs should show**, since they turn amber when the board is ready for an update. A light pipe, a slot or 0.8 mm of white plastic is enough.
- **Keep the antenna clear**: nothing metal, magnetic or carbon-filled within 15 mm of the rear edge at x 7–25. That includes the driver's magnet, foil, batteries and wires. Never wrap the board in metal.
- **Keep the board out of the speaker's air volume.** Openings for cables leak, and a leak ruins a sealed or ported box. Give it a bay of its own, with the speaker wires through a sealed hole. Air pressure also makes loose parts buzz.
- **Heat**: the amplifier loses 10–15% of its power as heat, some 4 W at full tilt. Put slots low and high in the bay. PLA goes soft at 55–60 °C, so print the parts that touch the board in PETG or ASA, or keep them on standoffs.
- **D8's tab carries the battery's positive side.** Keep 3 mm of air around it, or cover it.
- Remove J5's jumper wires before closing the box if they can touch the inductors.

## Chips

| Ref | Part | Job |
|---|---|---|
| U1 | [TAS5825MRHBR](https://www.ti.com/lit/ds/symlink/tas5825m.pdf) | Amplifier |
| U2 | ESP32-S31-WROOM-1-N16R16V | Processor, radio, memory |
| U3 | [PCM1862DBTR](https://www.ti.com/lit/ds/symlink/pcm1862.pdf) | Line-in converter |
| U4 | HUSB238A-BB001 | Asks the USB-C charger for its voltage |
| U5 | [TPS259470ARPWR](https://www.ti.com/lit/ds/symlink/tps25947.pdf) | Electronic fuse: 1.5, 3.0, 3.5 or 5.0 A |
| U6 | [INA226](https://www.ti.com/lit/ds/symlink/ina226.pdf) | Measures the board's voltage and current through R5, 2 mΩ |
| U7 | TPS563300 | Makes 3.3 V |
| U11 | TPS3808G01 | Tells whether a computer is plugged into J6 |
| D4–D7 | WS2812B-2020 | LEDs, on 3.3 V |
| D8 | STPS2045CT | Keeps USB power out of the battery |

## Not known yet

Say so when one of these matters, and don't fill the gap with a guess.

- The board's exact weight. `board.json` has an estimate of 45 g.
- How warm the board gets in a closed bay at full power.
- The 20 V resistor change: calculated, not tried.
- 20 mA for a GPIO and 500 mA for the header's 3.3 V pins are this project's cautious figures, not a datasheet's.
