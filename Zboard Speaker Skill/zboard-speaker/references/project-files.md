# The project's files

Contents: [The folder](#the-folder) · [project.json](#projectjson) · [Written by the scripts](#written-by-the-scripts) · [assembly.json](#assemblyjson) · [words.json](#wordsjson) · [What depends on what](#what-depends-on-what)

One folder for one speaker. Every script takes its input from here and leaves its result here, so a later session can go on where this one stopped. All files are UTF-8 JSON, all lengths millimetres unless it says otherwise.

## The folder

```
kestrel/
  project.json        you write it: what the user wants
  drivers.json        you write it: drivers.md
  bom.json            you write it: sourcing.md
  enclosure.py        you write it, from an example: enclosure.md
  shortlist.html .md .json    shortlist.py
  acoustics.json      acoustics.py design … --out
  cad/                enclosure.py: assembly.json, assembly.glb, print/*.stl, step/*.step
      checks.json     check_parts.py
      prints.json     slicer.py slice
      cuts.json, cut/*.dxf      cut.py
  renders/dark, light/        render.py: step-01.png …, hero.png, board.png, part-*.png
  bom_priced.json     bom.py
  firmware/           firmware.py new, and your changes. Only with custom firmware
      tests/cjson/    firmware.py new: a library for `check`, so that it works without the internet
  firmware.json, kestrel-2026.1229.1.bin    firmware.py build
  words.json          you write it, if the guide isn't in English
  guide-dark.pdf, guide-light.pdf    make_pdf.py
  .zboard/            the tools, if `setup.py --into .zboard/python` put them here (agents.md). Not for the user
```

## project.json

```json
{
  "name": "Kestrel",
  "skill": "/path/to/zboard-speaker",
  "mode": "stereo",
  "power": "usb",
  "region": "Germany",
  "driver": "nd91",
  "box": {"kind": "ported", "net": 4.0, "fb": 71, "port_d": 34, "port_length": 10.5},
  "printer": {"name": "Bambu Lab P1S 0.4 nozzle", "bed": [256, 256, 256], "nozzle": 0.4},
  "material": "petg",
  "colors": {"body": "#26282C", "front": "#3A3D43"},
  "summary": "A small stereo speaker for a desk. It plays from Bluetooth, USB-C or a cable, and runs on a USB-C charger."
}
```

| Field | Values | Used by |
|---|---|---|
| `name` | The speaker's name, up to about 14 letters. Ask the user, or suggest one | all |
| `skill` | The absolute path of this skill's folder, so that `enclosure.py` finds `zcad` | enclosure.py |
| `mode` | `stereo`, `mono`, or `twoway` (A is the woofer, B the tweeter) | all |
| `power` | `usb` or `battery` | model, guide |
| `region` | The country, as the user would write it | guide |
| `driver`, `tweeter`, `radiator` | Ids from `drivers.json` | model, guide |
| `box` | `kind`: `sealed`, `ported`, `passive`. `net`: litres in **one** chamber. `fb`: Hz. `port_d`: mm, inside. `port_length`: **cm** | model, checks |
| `printer` | From `slicer.py printer`. `bed` is width, depth, height. Leave it out for sheet material | model, checks |
| `material` | `pla`, `petg`, `asa`, … | model |
| `sheet` | `material`, `thickness`, and for the bay `plate`, `plate_material` | model, cut.py |
| `colors` | `body`, `front`: as the user's filament or paint | model |
| `width`, `height`, `gap`, `wall`, `port_at`, `ports` | Override the example's own sizes. `ports` is a list of what the wall opens for: `["J2", "J6", "J1"]` | the examples, checks |
| `inserts`, `screws` | What the shop has: `{"M3": {"insert": 4.0, "od": 4.2, "long": 4, "tip": 3}}` and `{"M3": [8, 16]}`. See `enclosure.md` | the printed example |
| `head`, `board_fix` | `"phillips"` if the screws aren't hex, and `"self"` for a board without inserts | the printed example |
| `tape`, `filling` | The bought tape's thickness in mm, such as 3, and what lines the walls, such as `"speaker felt"`. For the steps' words | the printed example |
| `summary` | One or two sentences for the overview: what it is and for whom | guide |
| `tagline`, `maker` | A line on the cover without a driver, and the author in the PDF's data. Only if the user gives one | guide |
| `weight_kg` | If you worked it out | guide |
| `print_notes`, `sound_notes` | Lists of sentences that replace the guide's own | guide |
| `hero` | `{"view": [-32, 14], "zoom": 0.92}`: how the cover sees it. These are the defaults | render.py |
| `firmware` | `[{"name": …, "where": …, "what": …}]`: features that you added, for the guide | firmware.py |
| `paper` | `A4` (the default) or `Letter` | guide |
| `font` | A TTF or OTF for scripts that Oxanium lacks, such as Hindi or Japanese | guide |
| `app_link` | Where to get Z_UI, if not from GitHub | guide |

No personal data belongs in here: no address, no email. The folder may be shared.

## Written by the scripts

| File | By | Holds |
|---|---|---|
| `acoustics.json` | `acoustics.py design` | `box`, `f3`, `f10`, `loudest_db`, `watts`, `limited_by`, `settings` for the official firmware, `custom` with `guard` for your own, `curves`, `notes` |
| `cad/assembly.json` | `enclosure.py` | Parts, steps, the board's place, the air: see below |
| `cad/checks.json` | `check_parts.py` | `ok`, `problems`, `skipped` (what it had no data for), `notes`, `parts`, `air_litres`, `tuning_hz`, `leak` |
| `cad/prints.json` | `slicer.py` | Printer, settings, seconds and grams of each part, `total`, and `test` for the test piece |
| `cad/print/Test_piece.stl` | `enclosure.py` | Every fit in one small print, to try before the big parts |
| `cad/cuts.json` | `cut.py` | `kerf`, `sheets` with `panels`, their outlines and holes |
| `bom_priced.json` | `bom.py` | Each line with its shop, cost and link, `shops` with shipping, `goods`, `shipping`, `total`, `used`, `checked` |
| `firmware.json` | `firmware.py build` | `version`, `file`, `size`, `sha256`, `based_on`, `checked`, `made_for` (the values of `acoustics.json` in it), `changes` |

Don't write these by hand. If a number is wrong, its source is.

**All of them carry `model`, the checksum of `cad/assembly.glb` that they were made from**, and so does every picture. `make_pdf.py` compares it with the model as it is now, and lists what is from an older one.

## assembly.json

```json
{
  "name": "Kestrel", "units": "mm", "size": [212, 178.7, 138], "air_litres": 4.04, "port_length_cm": 10.5,
  "inside": [0, 95, 40], "seal": ["Body", "Front", "Foam tape", "Cable gland"],
  "openings": [{"name": "port", "at": [0, 176, 31], "d": 48, "axis": "y"}],
  "board": {"name": "Zboard_01", "matrix": [[…]], "power": "usb", "output": "stereo"},
  "parts": [{"name": "Body", "what": "printed", "file": "print/Body.stl", "size": [212, 138, 178.7], "group": "Body", "bom": null, …}],
  "steps": [{"title": "Press in the inserts", "text": "…", "add": ["Inserts, front"], "only": ["Body"], "view": [-32, 26], …}]
}
```

`inside`, `seal`, `openings`, `air_litres`, `size` and `port_length_cm` come from `a.extra` in `enclosure.py`. `inside` is any point in the chamber's air. `openings` are the holes that are meant to be there, closed by the check while it looks for leaks: a port, or the cable's way through the gland. With two chambers, `inside` is a list of two points. `a.extra['buttons']` is only for a design whose SW3 and SW4 are pressed by something that the check can't follow, such as levers cut into the lid: say there how, and the check leaves it to you.

## words.json

The guide's fixed words are English. For another language:

```bash
python scripts/make_pdf.py . --theme dark --list-words words.json
```

writes every text that this guide uses, each with itself as its value. Translate the values, keep what is in `{braces}`, and run `make_pdf.py` again. The words of the steps come from `enclosure.py`, so write those in the user's language from the start. Names in Z_UI stay English, as in the app: *Mono 2-way*, *Choose a file…*, *Speaker A level*.

## What depends on what

After a change, run `make_pdf.py` and follow its list. Or go by this table:

| You changed | Run again |
|---|---|
| The driver or the box | `acoustics.py design`, then everything below |
| `enclosure.py`, colours, sizes | `enclosure.py`, `check_parts.py`, `acoustics.py design` with the air as built, `slicer.py slice` or `cut.py`, `bom.py`, `render.py` |
| A step's words or view | `enclosure.py`, `render.py --only step-07`, `make_pdf.py` |
| Prices | `bom.py`, `make_pdf.py` |
| The acoustics or the firmware | `firmware.py build`, `make_pdf.py` |
| Texts in `project.json` | `make_pdf.py` |
