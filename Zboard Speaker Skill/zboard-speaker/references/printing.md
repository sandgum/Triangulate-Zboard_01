# 3D printing the enclosure

Contents: [Ask first](#ask-first) · [The user's own printer](#the-users-own-printer) · [Getting at the slicer](#getting-at-the-slicer) · [slicer.py](#slicerpy) · [Slicers that the script doesn't drive](#slicers-that-the-script-doesnt-drive) · [Connectors (MCP)](#connectors-mcp) · [A printing service](#a-printing-service) · [Material](#material) · [Settings](#settings) · [Designing for the printer](#designing-for-the-printer)

## Ask first

**Before any 3D model exists**, find out how it will be made, because the bed, the nozzle and the material decide the design:

> Which 3D printer do you have, or which printing service do you want to use? If neither, I'll design it for wood or another sheet material.

- **Own printer** → the next section.
- **Service** → [A printing service](#a-printing-service).
- **Neither** → no more questions about printing. Go to `sheet.md`.
- "Not sure, what's cheaper?" → A service costs several times what the filament does. For more than 3 litres, sheet material is nearly always cheaper. Say so.

## The user's own printer

Ask for the exact model, the nozzle, and what filament is at hand. Then ask for one of these, in this order, and say why: *so that I design for your real build plate, and can tell you hours and grams that are right*.

1. **Access to the slicer** that they already use on this computer. `slicer.py find` looks for it, reads the printer's own profile and slices without opening a window.
2. **Permission to install one**, if there is none: OrcaSlicer covers most brands, Bambu Studio is for Bambu Lab, PrusaSlicer for Prusa. Link the official page and let the user say yes before anything is installed. Download only from there: [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer/releases), [Bambu Studio](https://github.com/bambulab/BambuStudio/releases), [PrusaSlicer](https://github.com/prusa3d/PrusaSlicer/releases).
3. **A connector (MCP)** for the slicer or printer, where the session can't reach the user's computer, or they want the job sent to the printer.

If none of that is possible, look up the build volume on the maker's page, write it into `project.json` by hand, and leave out `prints.json`: the guide then shows no times and weights. Say that they are missing. Don't estimate them as if they were sliced.

## Getting at the slicer

| Where you run | What works |
|---|---|
| The user's own computer: Claude Code, Codex, Antigravity, an editor | `slicer.py` directly, inside a sandbox too. If the slicer still stops there, ask to run it outside |
| A cloud machine: Cowork, Codex or Antigravity in the cloud | The user's slicer is out of reach. A Linux slicer (AppImage) may run there, if downloads are allowed. Otherwise a connector, or the files by hand |
| A chat without a computer | Send the STL files and the settings. The user slices, and tells you time and grams |

Slicers' command lines, if something has to be done by hand: [OrcaSlicer](https://www.orcaslicer.com/wiki/cli/cli_mode), [Bambu Studio](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage), [PrusaSlicer](https://github.com/prusa3d/PrusaSlicer/wiki/Command-Line-Interface).

## slicer.py

```bash
python scripts/slicer.py find                                      # what is installed
python scripts/slicer.py printers --match "ender 3"                # the exact names that it knows
python scripts/slicer.py printer "Bambu Lab P1S 0.4 nozzle"        # goes into project.json as "printer"
python scripts/slicer.py slice cad/assembly.json --printer "Bambu Lab P1S 0.4 nozzle" --material PETG --walls 5 --infill 20
```

`printer` gives the bed, its height, places that are taken (`exclude`), round beds and the nozzle. `check_parts.py` holds every part against them. `slice` writes G-code next to the STL files, and `prints.json` with the real time and weight of each part, which the guide and the filament's line in the BoM use.

It never sends anything to a printer. The G-code is for the times: tell the user to open the STL or STEP files in their own slicer and to press print there, with their own start code and their eyes on the preview.

If `find` misses a slicer, `--app PATH` names it. On a Mac that can be the `.app` folder itself.

Traps that the script knows about: OrcaSlicer uses its defaults without a word when it can't read a preset, so the script compares walls and material in the result. Bambu Studio needs a fitting plate type for PETG. A user's own changed profile can be named with `--process` and `--filament`.

## Slicers that the script doesn't drive

- **Cura**: the build volume from *Settings, Printer, Manage printers*. The user slices the STL files and tells you time and grams.
- **Creality Print, AnycubicSlicer, ElegooSlicer, QIDIStudio, FlashPrint** and others are built on OrcaSlicer or Bambu Studio. `--app PATH --slicer orca` often works. If not, OrcaSlicer has a profile for most of these printers.
- **Resin printers** (Lychee, Chitubox): their beds are small and the resin is brittle and costly. Good for push pins and light bars, not for an enclosure. Say so.

## Connectors (MCP)

No slicer maker had an official connector when this was written (December 2026). These come from the community, so tell the user that before they install one, and have them read what it may do. **Search again** ("MCP server" with the slicer's or printer's name), because this changes fast.

| Connector | For |
|---|---|
| [mcp-3D-printer-server](https://github.com/DMontgomery40/mcp-3D-printer-server) | OctoPrint, Klipper (Moonraker), Duet, Repetier, Bambu Lab, PrusaLink, Creality Cloud: status, files, starting a print, simple slicing |
| [bambu-printer-mcp](https://github.com/DMontgomery40/bambu-printer-mcp) | Bambu Lab printers |
| [bambustudio-mcp](https://github.com/hunter-stradley/bambustudio-mcp) | Bambu Studio |

- The user installs a connector and enters its keys themselves. Don't ask for a printer's access code in the chat.
- **Never start a print without a clear yes for that very job**, with the bed empty and somebody near. Uploading a file is the furthest you go by yourself, and only if they asked for it.

## A printing service

Ask which one, or look for one in the region: search "3D printing service" with the country. Then:

- Take its **maximum part size**, minimum wall, tolerance and materials from its page for that process, and put the size into `project.json` as `printer`: `{"name": "Service, MJF PA12", "bed": [380, 284, 380], "nozzle": 0.4, "service": true}`.
- **FDM PETG or ASA** is the cheapest that is tight and stiff enough. **SLS or MJF nylon** is stronger and prints any shape, but a bare part is porous: seal it with varnish inside, and count that in the BoM. `SLIDE` becomes 0.3 mm. Resin is not for big parts.
- The price goes by volume, by the box around the part, or both. So thin walls with ribs, nested parts, and no solid blocks. Services charge for what infill would save at home.
- Get a real quote: most sites give one after an upload. **Uploading sends the user's model to that company**, so the user does it, or says yes to it first. Put the quote into the BoM as an offer, with shipping.
- Inserts: ask the user whether they own a soldering iron. If not, use screws straight into plastic, or nuts in pockets.
- Leave out `prints.json`, and `slicer.py`.

## Material

| | For the enclosure | Watch out |
|---|---|---|
| **PETG** | The default: tight, tough, up to 75 °C | Strings a little |
| **PLA** | The stiffest and easiest, and good for the sound | Goes soft at 55–60 °C: not for a car, a window or a sunny garden, and not for the parts that hold the board |
| **ASA, ABS** | Outdoors, warm places, up to 95 °C | Needs a closed printer. Warps and shrinks |
| **PC, nylon** | Not needed here | |
| **TPU** | Feet, gaskets | |
| **Carbon or metal filled** | **Never**: it shields the Bluetooth antenna | Glass-filled is fine |
| **Clear or white** | The light bar | |

Heavier is better for sound. Matte filament and textured plates hide layer lines.

## Settings

- **5 walls** (perimeters), 4 at the least: they carry the load and make it airtight. Then 15–25% infill, gyroid or cubic. More infill does little, more walls do a lot.
- 0.2 mm layers. 5 or more top and bottom layers.
- Hold the total against the reel: 1.1 kg means buying two. Say so, and try 4 walls with 15% infill before you price it.
- No supports: the examples are designed without. If one part needs them, better change the part.
- The seam at the back. A brim for tall narrow parts, and for ABS and ASA always.
- For tightness: 2–3% more flow, and hot rather than cold. Not faster than the printer's normal profile.
- Print a test piece first (see "Tolerances" in `enclosure.md`).

## Designing for the printer

- **Every part has to fit with 2 mm to spare** on each side, and without the bed's `exclude` corner. `check_parts.py` looks at that. A part that fits the height but takes 30 hours can better be two of 15: a failed print then costs half.
- **Lay parts so that they need no supports.** Overhangs of 45° or less from upright. Bridges up to about 40 mm. Round holes in walls up to 8 mm are fine, bigger ones become teardrops or get a flat roof.
- `lay` in `a.add()` turns the part as it goes onto the bed. The STL files are already turned: the user only has to put them on the plate.
- The visible face down on a textured plate looks best. A big flat front can also stand on its back.
- Walls in multiples of the line width: 2, 3 or 4 mm with a 0.4 mm nozzle.
- Threads, clips and thin pins across the layers break. Turn them, or make them parts of their own.
- With several colours or a clear part: one part, one colour. That works on every printer.
