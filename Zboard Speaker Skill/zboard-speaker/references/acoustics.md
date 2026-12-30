# Acoustics

Contents: [The tool](#the-tool) · [What to put in](#what-to-put-in) · [Reading the answer](#reading-the-answer) · [Sealed, ported or passive radiator](#sealed-ported-or-passive-radiator) · [Ports](#ports) · [Stereo in one box](#stereo-in-one-box) · [Two-way](#two-way) · [The enclosure's shape](#the-enclosures-shape) · [Walls that keep still](#walls-that-keep-still) · [Filling](#filling) · [What the model can't know](#what-the-model-cant-know)

## The tool

`scripts/acoustics.py` does the maths, with the board's real limits in it. Use it in place of rules of thumb: a small driver in a small box is decided by a few millimetres of excursion and a few hertz of tuning.

```bash
python scripts/acoustics.py check drivers.json                          # do the numbers of each driver agree with each other?
python scripts/acoustics.py compare drivers.json --litres 5             # every driver in its best sealed, ported and passive box
python scripts/acoustics.py design drivers.json ID --litres 5 --box ported --out acoustics.json
# once the enclosure is drawn, for the box as it really is:
python scripts/acoustics.py design drivers.json ID --net 4.62 --port-d 35 --port-length 9.8 --out acoustics.json
python scripts/acoustics.py panel 220 140 4 petg                        # a wall's resonance
python scripts/acoustics.py room 180 120 95                             # standing waves inside
```

**Run `design` twice.** First to find the box, then again with the volume and the port that the CAD model ended up with. The second `acoustics.json` is what the guide prints and what the firmware is tuned with. `check_parts.py` refuses if it isn't about the box that was built.

## What to put in

| Option | For |
|---|---|
| `--litres` | The most air that the user's size allows, for all chambers together. Outside volume less walls, board bay and drivers: about half of the outside volume for a small printed speaker |
| `--supply` | `usb15` as the board is built. `3s`, `4s`, `5s` for a battery. `usb20` only after the resistor change in `board.md` |
| `--channels` | 2 for stereo. 1 for mono and for two-way, where only output A plays bass |
| `--chambers` | 2 if each side of a stereo speaker has air of its own. 1, the default, if they share it |
| `--count`, `--series` | More than one driver on an output. Two 8 Ω drivers in parallel are `--count 2` and 4 Ω. Four 4 Ω in series-parallel are `--count 4 --series 2` |
| `--width` | The front's width in mm, for the baffle step |
| `--longest` | The longest port in cm that fits the box |
| `--tweeter`, `--spacing` | For a two-way: the tweeter's id, and the distance between the two centres in mm |
| `--radiator` | A passive radiator's id |

## Reading the answer

| Key | Means | Good |
|---|---|---|
| `f3`, `f10` | Where the bass is 3 and 10 dB down. Rooms lift the bass, so `f10` is about what one hears as the lowest note | 3-inch driver: f3 of 60–90 Hz. 4-inch: 45–65 Hz |
| `hump_db` | The highest bump in the bass | Under 1.5 |
| `delay_ms` | How long the tuning rings on | Under 20 |
| `loudest_db` | At 1 m, at 100% volume with the levels in `settings`: what the user really gets, and what the shortlist shows. A driver with little travel needs a lower level, so it plays quieter than its watts suggest | 90 fills a desk, 95 a living room, 100 a party |
| `loudest_at` | The same at 50, 60, 80, 100 and 200 Hz, and never more than the cone and the port can do | Within 10 dB of `loudest_db` at 80 Hz |
| `watts`, `limited_by` | The most that an output can give this driver, and why not more: `supply`, `current` or `power` (the driver's) | |
| `bass_held_below` | Under this, the cone or the port gives up before the amplifier does | |
| `excursion_at_full` | × Xmax at full level | Up to 1. Above that the level has to come down, or the box protects better |
| `port_speed` | Air in the port, m/s peak | Under 17 |
| `settings` | Speaker levels, EQ and crossover for Z_UI with the **official** firmware | |
| `custom` | The same for the custom firmware, with its own `loudest_db`, and `guard`, its bass protection | |
| `notes` | What is wrong with this box | Act on each one, or tell the user |

**The speaker levels are not a matter of taste.** With them at 0 dB the amplifier would like to give 29.5 V, and no supply of this board goes that far. Music then clips long before 100% volume. At the level in `settings`, 100% is the loudest that is still clean, and no volume setting can hurt the driver much. An EQ boost comes on top of the level, which `settings` already counts for the suggested EQ. Tell the user that big boosts of their own cost headroom.

## Sealed, ported or passive radiator

| | Take it when | Costs |
|---|---|---|
| **Sealed** | The box is tiny, precision matters more than depth, or it's the user's first build. Hard to get wrong | Half an octave or more of bass |
| **Ported** | There are 3 litres or more, and room for a port of 8–20 cm | Needs an airtight box and the right length. Nothing holds the cone below the tuning: offer the custom firmware's bass protection |
| **Passive radiator** | Under about 3 litres, where a port would be too long, or for a clean look | More money, a second big hole, and weight to add to its cone. Its Xmax has to be 2 × the driver's or more, at the same area |

`compare` shows all of them for each driver. Prefer the one with fewer notes over the one with 3 Hz more bass.

The driver's own data points the way: Fs/Qes under about 50 wants a sealed box, over about 90 a ported one, and between them both work. A Qts over 0.6 booms in a small ported box.

## Ports

- **Speed.** Under 17 m/s at full level. Above that it hisses. A bigger port has to be longer, so small boxes force a compromise. The tool takes the biggest that fits and says what it costs.
- **Flare both ends**, with a radius of at least a sixth of the diameter. `tube_port()` does.
- **Its inner end** needs a diameter of free space, to a wall or a driver's magnet.
- **Where it opens** hardly matters for the bass. The back hides noise, but then the speaker needs 5 cm to the wall. Not next to the board's bay, and never opening into it.
- **A slot port** is `--port-area` in cm². Keep its sides under 8:1, and count a slot along a wall as 15% longer than it is.
- **A folded port** keeps its area through the bend and has its length measured along the middle.
- A port's first pipe resonance is at 17,000 / length in cm, in hertz. Keep it above 1 kHz: under 17 cm.

## Stereo in one box

Records have their bass on both sides, so both cones push at the same time, and in one shared chamber **each has only half of the air**. The tool counts that. One shared chamber is simpler and needs one port, tuned for the whole volume. Two chambers need a dividing wall and two ports, and keep the sides apart above the bass, where a shared chamber lets one cone shake the other a little. For a small speaker on a desk, share.

Two drivers less than about 40 cm apart don't sound like two speakers across a room. Say so when somebody expects a wide stereo image from one box. Turning the drivers 15–30° outwards helps.

## Two-way

The board splits the sound itself: output A gets the bass, B the treble, 24 dB an octave, 1–8 kHz. No crossover parts are needed, but **each output plays one thing, so a two-way speaker is mono.** For stereo, build two.

- The crossover has to be at least 2 × the tweeter's Fs, and not under what its maker allows. `design --tweeter` picks it, and says if no frequency suits both.
- Mount both as close together as their frames let you, the tweeter on top, at the listener's ear height if possible.
- Tweeters are usually louder. The tool turns B down to match.
- **Protect the tweeter from the first start.** Bass would destroy it. With SW5 on *Mono*, a board that starts for the first time keeps output B silent until the app picks *Mono 2-way*, or the custom firmware does. The guide's switch step sets it. If the board has played before, pick *Mono 2-way* first and connect the tweeter after that.
- A tweeter of 4–8 Ω on B is fine. As a second line of defence, a film capacitor in series with it blocks any bass: C = 1,000,000 / (2π × Z × f) µF with f at a third of the crossover, so about 27 µF for 6 Ω and 3 kHz.

## The enclosure's shape

- **Inside dimensions with no common factor.** Two equal ones pile up a resonance. `room` checks that. A ratio of 1 : 1.26 : 1.59 is a safe start.
- The first standing wave is at 171,600 / the longest inside length in mm, in hertz. Under 40 cm that is above 430 Hz, where filling still helps.
- **Round the front's edges**, or put a big radius there. Sharp ones bend the sound at 2–5 kHz. 15 mm or more does something, 5 mm is only for the looks.
- **Not in the middle of the front**: a driver off centre by a tenth of the width has smoother mids. For looks, the middle is fine too, and most people won't hear it.
- **Baffle step.** Below about 115,000 / width in mm, in hertz, sound bends around the box and the bass gets up to 6 dB weaker, about 3 dB in a room. The suggested EQ counts it.
- At the ear's height the treble is best. A small speaker for a desk should lean back 5–10°.

## Walls that keep still

A wall that sings along colours the sound more than a few hertz of tuning. Aim for its lowest resonance above 350 Hz, better 500.

- `panel A B T MATERIAL` gives it for a flat wall held at its edges, in millimetres. For 3D prints add `--skin` (mm of solid wall on each side) and `--infill`.
- Curves, ribs and braces are worth more than thickness. A brace across the middle of the longest wall raises its resonance two- to threefold. It can be a rib of 4 × 15 mm, or a bar from side to side with holes in it.
- The front carries the drivers, so make it the thickest: 8–12 mm printed, 12–18 mm wood.
- Printed walls: 4 mm with 5 perimeters is about right up to 20 cm of free wall. MDF: 9 mm up to 25 cm, 12 mm up to 40 cm.

## Filling

- **Sealed**: fill it loosely with polyester wadding, about 10 g a litre. The box then acts up to 10% bigger. Don't stuff it.
- **Ported and passive**: only line the walls, 10–20 mm thick, and keep it away from the port, the radiator and the back of the driver.
- Not on the board, and not in its bay: it keeps the heat in.

## What the model can't know

- Everything above a few hundred hertz: the driver's own response, its breakup and its off-axis sound come from its maker's graph. Look at the graph before you recommend a driver.
- The room. It changes the bass by up to 10 dB either way. Z_UI's room correction measures and evens that out.
- How far makers' data is off: Fs and Qts of a new driver are often 10–20% away from the sheet. A ported box should still work with that. If a design only works with the exact numbers, tune it a little lower.

So say "about 60 Hz" and not "60.8 Hz" to the user, and don't promise a frequency response.
