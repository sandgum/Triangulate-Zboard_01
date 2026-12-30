---
name: zboard-speaker
description: Designs a complete DIY speaker around the Zboard_01 smart amplifier board (TAS5825M amp, ESP32-S31, Z_UI app). Finds and shortlists drivers at live prices in the user's region, calculates the box, models a 3D-printable or wooden enclosure, checks and slices it, prices the full bill of materials, renders every assembly step and writes a build-guide PDF in Z_UI's design. Also holds the board's specs, dimensions, 3D models, GPIO table and Bluetooth LE protocol, and compiles custom firmware that keeps working with Z_UI and its wireless updates. Use it whenever someone mentions the Zboard, Zboard_01 or Z_UI, or wants to build, design, print or price a speaker or enclosure for it. Also for single questions such as which driver, charger, battery or screw fits it, which GPIO a button, LED, header pin or chip is on, how the app talks to the board, or how to change its firmware, even if the word "skill" or "speaker" never comes up.
metadata:
  short-description: Design, price and build a speaker around the Zboard_01
  needs: A shell with Python, and internet access for prices, datasheets and packages. About 1 GB of disk, and 4 GB more for custom firmware
---

# Speakers around the Zboard_01

The Zboard_01 is a two-channel smart amplifier that people build their own speaker around. Its app, Z_UI, controls it from an iPhone or Android phone. This skill takes someone from "I'd like a speaker" to a folder with everything to build it: a driver that they picked, an enclosure that fits their printer or their sheet of wood, a priced shopping list, a PDF that shows every step, and firmware for exactly this speaker if they want it.

## Which job is it?

| The user wants | Do this |
|---|---|
| A speaker, or "what can I build with it?" | The whole workflow below |
| To know a spec, a size, a connector, or what to buy for the board | Answer from `references/board.md`. No setup needed |
| To know what a pin, button, LED or chip is connected to | `references/gpio.md` |
| To know how the app and the board talk | `references/ble-protocol.md` |
| Changed firmware only | `references/firmware.md`. An empty folder is enough, no speaker needed |
| A document or picture in Z_UI's look | `references/pdf-style.md` |
| To go on with a speaker from before | Its folder holds everything. `references/project-files.md` says what depends on what |

Read a reference when you reach its step, not all of them at the start.

## Get ready

```bash
python3 scripts/setup.py        # from this skill's folder (Windows: py). Prints the Python to use, such as ~/.cache/zboard/python/bin/python
```

It takes a minute or two the first time, so start it in the background while you ask the first questions. In this skill's files, `python scripts/x.py` is short for that Python with this folder's full path, run **from the speaker's own project folder**. Quote both paths: they may have spaces.

**If your commands run in a sandbox**, as they do in Codex and Antigravity, read `references/agents.md` now. This one has to leave the sandbox, once: it downloads 250 MB and writes to `~/.cache/zboard`. Ask the user for that one command. If the sandbox hides the home folder, as Antigravity's does, add `--into .zboard/python`, which keeps the tools in the workspace. Nearly everything after it works inside.

Make one folder for the speaker, where the user keeps their projects, and write `project.json` early. Every script reads and writes there.

## The workflow

The order matters. The printer decides what can be modelled, the driver decides the box, and the box decides the model. Going back costs hours, so clear up each step before the next one.

### 1. What should it be?

Ask in one go, with the question tool if there is one, and offer a sensible default for each. Leave out what the user has said already, and put step 2's question about the printer into the same round:

- **Where will it stand, and how loud should it be?** Desk, living room, garden. It gives the size and the kind.
- **Which country are you in?** For prices, shipping, plugs and language. A country is enough: no address.
- **Mains or battery?** USB-C is simpler and louder. A battery adds a pack, its charger and a fuse.
- **What may it cost?** Everything together, without the board, which they may already have: ask that too. The drivers can take about a third of it.

Stereo in one box from two full-range drivers is the best first speaker. Offer mono 2-way to someone who puts clarity above stereo.

Say in a sentence what comes next, so that they know what is theirs to decide: a few drivers to choose from, then a picture of the box to agree to, then the shopping list and the guide.

### 2. How will it be made? Ask before any 3D model exists

> Which 3D printer do you have, or which 3D printing service do you want to use?

- **A printer of their own** → ask for access to its slicer on this computer, or to install one, or for an MCP connector to it. `scripts/slicer.py` then reads the real build plate and slices for real times and weights. Read `references/printing.md`.
- **A service** → its largest part, its materials and its tolerances. Same reference.
- **Neither** → don't ask more about printing. Ask which sheet material they have, and how thick. If they have none, search for the best one for the money in their region. Read `references/sheet.md`.

### 3. Find drivers, and let the user pick

Read `references/drivers.md` and `references/sourcing.md`. Search the web in the user's region for drivers with real datasheets, cheap ones first, and keep eight or so. Put them into `drivers.json`, and let `acoustics.py` find each one's best box on this board.

Then show three or four that really differ, with `shortlist.py`: first its page, then a question with the same choices. **Wait for the answer.** The driver is the user's choice, since it sets the sound, the size and most of the cost. Say which one you'd take, and why.

### 4. Calculate the box

`acoustics.py design` with their driver, litres and power supply. It gives the volume, the port, what limits the loudness, and the settings for Z_UI. Read `references/acoustics.md` before you judge its notes. Tell the user in one or two sentences what to expect: about how low, how loud, how big.

### 5. Model the enclosure

Read `references/enclosure.md`. Start from `assets/examples/printed.py` or `sheet.py`, and make it the user's: size, shape, colours, a handle, whatever they asked for. Every joint, screw and wire goes into the model, because the pictures and the shopping list come from it.

```bash
python enclosure.py
python scripts/check_parts.py cad/assembly.json      # until it says "all good". NOT CHECKED means just that
python scripts/render.py cad/assembly.json --out renders --only hero --draft
```

Look at the picture yourself, then **show it to the user and ask if they like it**, before anything is priced or explained. When they do: run `acoustics.py design` once more with the volume and port as built, then `slicer.py slice` for a printer or `cut.py` for sheets.

### 6. Price everything

Every driver, screw, insert, metre of wire, gram of filament and drop of glue goes into `bom.json`, with offers from the user's region that are **in stock today**. Open each product's page: no price from memory, none from a search result's text, and none from a saved copy of the web. `bom.py` then finds the cheapest set of shops with shipping. `references/sourcing.md` has the list of what people forget.

Shops rarely have exactly the screws, inserts and tape that the model started with. Put what they do have into `project.json`, then run `enclosure.py` and `check_parts.py` again: the model and its pictures follow the shopping list.

### 7. Firmware for this speaker

Offer it. It holds the cone back below the box's tuning, so the speaker can play louder, and it brings the right settings along. It is also the place for the user's own ideas: a sensor, a knob, another light effect.

```bash
python scripts/firmware.py new .
python scripts/firmware.py setup        # once per computer, in the background. Ask first: it's a big download
python scripts/firmware.py build .      # checks, compiles, looks at the image. After every change
```

A firmware is done when `build` has made the `.bin` file, not before. The check makes sure that it still speaks Z_UI's protocol and can be updated wirelessly. Read `references/firmware.md` before you change a line, with `gpio.md` for pins and `ble-protocol.md` for controls in the app.

### 8. Make the guide

```bash
python scripts/render.py cad/assembly.json --out renders     # every step, every part, both themes: a few minutes
python scripts/make_pdf.py .                                 # guide-dark.pdf for screens, guide-light.pdf for paper
```

The guide has the shopping list with links, what to print or cut, a picture for every step, the first start, the settings, and how to install the firmware through Z_UI. Its fonts, corner radii, colours and spacing all come from `scripts/style.py`, which is Z_UI's design in numbers. If you add a page, build it from the same pieces, as `references/pdf-style.md` and `assets/pdf-style-guide.pdf` show.

`make_pdf.py` ends with **what stands in the way of handing it over**: open problems, checks that didn't run, and pictures, times, prices or a firmware from an older version of the speaker. Clear that list, or tell the user what is left on it.

**Turn every page into an image and look at it** (`pypdfium2` is installed) before you hand it over: is each picture clear, does each step follow from the last, is anything cut off, would you know what to do with a screwdriver in your hand?

### 9. Hand it over

The PDF first, then the folder: STL or DXF files, STEP files, the firmware. Send the files if you have a tool for that, or else link them with their full paths. Then in a few lines:

- What it costs, and from how many shops. What you couldn't find or check.
- **Buy the drivers first, and measure them** before printing or cutting the front.
- Print the small test piece before the big parts.
- What is calculated and what is proven: nobody has built this very speaker yet. A new shape, a new driver and a firmware feature that ran only on a computer are worth a careful first try.

## What has to be right

These break hardware, or are found out only when the speaker is glued shut.

- **4 Ω or more on each output.** Never join the two outputs, and never connect a speaker's wire to ground: both wires carry the signal.
- **The charger offers 15 V by USB-C PD**, 45 to 100 W. **A battery pack has its own protection board, its own charger, and a 3 A fuse in its positive wire.** The board has no battery fuse and can't charge.
- **The board sits outside the air chamber**, its antenna 15 mm from metal and magnets, its heat able to get out.
- **SW3 and SW4 stay reachable from outside.** Holding both is the only way to install firmware wirelessly.
- **SW1 and SW5 are set before the board disappears inside.** In a two-way speaker SW5 is on Mono, which keeps bass from the tweeter until two-way is on.
- **Speaker levels from `acoustics.json`.** At 0 dB, loud music clips well before full volume.
- **Real data only.** No driver without Thiele-Small parameters, no invented dimension, price or stock. If you can't find something, say so and ask.
- **Nothing leaves without a yes**: no order, no upload to a printing service, no print job, no installation.

## Working with the user

- Plain words. "Goes down to about 60 Hz, so a kick drum has weight" says more than "F3 = 61.4 Hz". Explain a term when it first comes up.
- Units, currency and language of their region. The guide too: `words.json` translates its fixed texts.
- Show pictures early: the shortlist, the first render, the finished pages. A picture settles in seconds what a paragraph can't.
- Long steps run in the background: setup, compiling, rendering. Say what is running and go on with the next question.
- If they already know something (a driver on the shelf, a drawing, a sheet of plywood), start from that and skip the search for it.

## If something isn't available

| Missing | Do this |
|---|---|
| Permission: a host or a folder is refused | `references/agents.md`. Ask the user for that one command, and don't work around it |
| A shell or Python | Do the research, the choice and the plan in the chat. Say that model, checks, prices and PDF need a place where scripts can run |
| Web search, or one with live pages | Ask the user for links or datasheets. Leave prices open rather than guess |
| Packages can't be installed | The board, pin and protocol references still work. `scripts/slicer.py` and `scripts/firmware.py` only need plain Python |
| A question tool, or a way to show pages | Numbered choices in the chat, and `shortlist.md` as the table |
| The user's slicer | Build plate from the maker's page, and no print times in the guide |
| The compiler | `firmware.py check` still runs. Say that the firmware isn't compiled, and give the one command for it. Make the guide for the official firmware |
| Embree, on some computers | `render.py` falls back by itself, and takes longer |

## References

| File | What is in it |
|---|---|
| `references/board.md` | Specs, power, connectors and their mates, search terms, every dimension in X, Y and Z, how to fit it into an enclosure |
| `references/gpio.md` | Each header pin, button, LED, switch and chip with its ESP32 GPIO, free pins, and what each can do |
| `references/ble-protocol.md` | Services, framing, state, commands, custom controls, room correction, wireless updates |
| `references/drivers.md` | What suits the board, where to look, `drivers.json`, the shortlist |
| `references/acoustics.md` | The calculator, sealed, ported and passive boxes, ports, two-way, walls, filling |
| `references/sourcing.md` | Complete BoMs, searching by region, `bom.json`, pricing |
| `references/printing.md` | Printers, slicers, connectors, services, materials, settings |
| `references/sheet.md` | Wood and other sheets: choosing, buying, cutting, gluing |
| `references/enclosure.md` | The CAD helpers, joints, tolerances, sealing, splitting parts, the guide's steps |
| `references/firmware.md` | Getting the source, adding features, the rules, compiling, installing through Z_UI |
| `references/pdf-style.md` | Z_UI's design on paper: colours, type, radii, components, page by page |
| `references/project-files.md` | Every file in the project folder, field by field |
| `references/agents.md` | What differs between Claude, Codex, Antigravity and others: permissions, live search, showing things |

`assets/` has the board as `zboard_01.glb` (coloured) and `zboard_01.step` (simple solids), the same numbers as `board.json`, two example enclosures, the fonts with their licences, the visual style guide, the firmware patch, and ready code for a volume knob.
