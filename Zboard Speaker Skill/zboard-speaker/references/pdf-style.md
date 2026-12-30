# The build guide's look: Z_UI on paper

The guide has to look as if Z_UI had printed it. `scripts/style.py` holds the design language and `scripts/make_pdf.py` the
pages, so a normal project needs no design work: fill in the JSON files, render, run it, look at every page.
`assets/pdf-style-guide.pdf` shows everything below, in dark and light. Read on when you add a page or change one.

- [The idea](#the-idea)
- [Colour](#colour)
- [Type](#type)
- [Shape and space](#shape-and-space)
- [Components](#components)
- [Pictures](#pictures)
- [Pages](#pages)
- [Words](#words)
- [Running it, and checking](#running-it-and-checking)

## The idea

Z_UI is an iPod for a speaker: one glass card with a display on it, over one click wheel. Black and white, so that the only
colour is in pictures. The guide takes that over: the cover is the Now Playing card with the speaker as its album art and the
wheel under it, every page is one card (two for building steps), and the view bar at the foot leads to the sections.

Dark is for screens, light for paper: print the light one, or a printer drowns the page in ink. Both come out of the same code.

## Colour

From the app's `Theme.swift`, as dark / light. `Page` has them as attributes (`z.ink`), and every drawing call takes their names.

| Token | Dark | Light | For |
|---|---|---|---|
| `background` | 000000 | FFFFFF | Behind everything; the shade under the cover's title; halos of marks |
| `page` | 050304 | FBFAFB | The page; text on ink |
| `shell` | 0B0A0B | F4F3F4 | Cards, panels, plain labels |
| `wheel` | 131113 | E9E7E9 | The wheel's body |
| `rim` | E0DCE0 | 2E2B2E | The wheel's bezel |
| `ink` | F5F3F5 | 0F0D0F | Text, the chosen row, marks |
| `muted` | AAA5AA | 5C575D | Kickers, second lines, trailing facts |
| `secondary` | 969198 | 6A656C | Quieter text |
| `dim` | 8C878E | 7A757C | Axis numbers, the wheel's labels |
| `ring` | 777777 | 8C8C8C | The lettering on the wheel |
| `tick_idle`, `tick_active` | 858187, EEEEEE | 8E8A90, 161416 | Ticks off and on |

Surfaces inside a card are ink made thin, not greys of their own: 5% under curves, 7% chips, 10% round buttons, 13% edges of
chips and cards, 35% edges of labels. No accent colour, no red for warnings, no green for good: words and order say that.

## Type

Two fonts, both under the SIL Open Font License and in `assets/fonts` as their makers publish them. The weights are made when
the guide is drawn, because the licence reserves Orbitron's name for the unmodified file.

- **Orbitron**: titles, large figures, row titles, lettering. It is hard to read when small or long.
- **Oxanium**: every sentence, and everything small that matters.

| What | Font and size in app points | Call |
|---|---|---|
| Kicker | Orbitron 8.6, capitals, tracked .8, muted | `z.kicker` |
| Cover title / step title / list title | Orbitron 25 / 21 / 17, strong | `z.title` |
| Figure and its unit | Orbitron 22, Oxanium 15 at 75% | `z.figure` |
| Row title, second line, trailing | Orbitron 12, Oxanium 12.1 muted | `z.row` |
| Step text | Oxanium 18, lines 1.3 apart | `z.lines` |
| Other text | Oxanium 14.5 to 18.5 | `z.lines` |
| Label, its detail | Oxanium 18 strong, 15.5 | `z.label` |
| Smallest | Oxanium 12.1 (axis numbers 10.5) | `z.small` |

Medium on dark, SemiBold on light, one step more for strong: dark type on a light page looks thinner than it is. On paper the
app is drawn at `SCALE` .8, so 12.1 becomes 9.7 pt. Going smaller makes a shopping list hard to read, so shorten the words.

Letters: both fonts lack Ω, ₹, → and ↗, which `style.py` draws in the font's stroke. For Japanese, Hindi, Cyrillic, Arabic and
so on, put the path of a TrueType font that has them (Noto Sans, for example) into project.json as `font`. `make_pdf.py` lists
the letters that nothing had. Right-to-left and joined scripts need shaping that ReportLab doesn't do: write those guides in
Markdown or HTML, or ask whether English is fine.

## Shape and space

**Every radius is concentric.** A shape inside another has the outer radius less the distance between them. The chain starts
with a row: 50 tall, so its round ends have radius 25; the card is 16 around it, so its corner is 41; a glass panel 11 inside
the card's edge has 30; a picture tile 16 inside has 25. Work out new ones the same way, and never pick a radius by eye.

Corners are iOS's continuous ones (`z.fill`, `z.outline`, `z.card` and `z.image` all draw them), not circles.

| Distance | App points, or pt on paper |
|---|---|
| Page margin, gap between cards | 22 pt, 9 pt |
| Card's edge to its rows (`INSET`) | 16 |
| Row's end to its text (`TEXT_INSET`) | 18, so text starts 34 from the card's edge |
| Between rows (`ROW_GAP`) | 2 |
| Step panel to the card's edge, and its padding | 11, 15 |

## Components

`z = Page(path, theme, paper)`; y runs down from the top, as in the app. Sizes are app points times `z.k`.

| Component | Call | Rule |
|---|---|---|
| Card | `z.card(x, y, w, h, r, picture)` | One a page, two for steps. Never a card inside a card, but for picture tiles |
| Kicker and status | `z.kicker`, `z.small(..., align=1, track=.8)` | The card's first line: what it is on the left, one fact on the right |
| Section | `z.section(x, y, w, text)` | A kicker with a hairline after it |
| Row | `z.row(x, y, w, title, trailing, detail=...)` | No lines between rows. `chosen=True` once on a page: the total |
| Chip | `z.chip(x, y, '7 ×', 'M3 × 16')` | Parts that a step uses |
| Round button | `z.round_button(x, y, '3')` | Step numbers; solid for panel letters |
| Ticks | `z.ticks(x, y, w, lit, first=...)` | A share or a range. On the cover: 20 Hz to 20 kHz, lit where the speaker plays |
| Marks | `z.hoop`, `z.leader`, `z.label`, `z.arrow` | On pictures only |
| View bar | `z.tabs(names, i, y, x, w)` | Every page's foot. Links to the bookmarks `tab-0`, `tab-1`... |
| Wheel | `z.wheel_at(x, y, d, volume, word)` | The cover only |

## Pictures

- **Always from the model.** `scripts/render.py` draws them from the project's own 3D files. No stock pictures, no generated
  ones: a picture that shows a screw where there is none costs somebody a part.
- **New is bright, old is faded.** What comes in at a step keeps its colours, the rest fades towards the page.
- **It fills its card**, clipped by the card's corners, on a backdrop that is the card itself, slightly lighter behind the part.
  The words lie on a glass panel over its foot.
- **Turn the camera to where the hands are**, and go close for small things (`focus` and `zoom` in the step). A close-up runs to
  the card's edges by itself.
- **Few labels**: name what the words can't point at. A small part gets an outline, a big one a dot. The strong label (ink) is
  for the answer itself, like which way a switch goes. `make_pdf.py` places them clear of the parts and of each other.
- Give at most four callouts to a step. If more are needed, it is two steps.

## Pages

1. **Cover**: speaker, name, drivers, size, range, wheel.
2. **Overview**: what it is in a sentence or two, the figures, how loud and how low, what limits it.
3. **Buy**: rows by kind with the shop, the pack and the price, each a link; then each shop with its shipping, and the total.
4. **Print**, with the slicer's own times and grams, or **Cut**, with the sheets laid out and every hole's place.
5. **Build**: two steps a page. The last half page is the check before power.
6. **Sound**: first start, the equaliser and the levels worked out for this speaker.
7. **Update**: installing the custom firmware through Z_UI.
8. **If something isn't right**.

For a page of your own (a battery pack's wiring, a stand), import `Guide` from `make_pdf.py` and add a method that starts with
`y = self.sheet(title, status)`. Keep to the components above.

## Words

Like the app's: short, plain, sentence case, no exclamation marks. Say what to do, then why if it isn't obvious ("Slide them
now. They are out of reach once the lid is closed."). Two sentences a step, three at most; a step that needs more is two steps.
Numbers with their unit, × for sizes, − for minus.

Another language: `make_pdf.py PROJECT --list-words words.json` writes down every fixed text. Translate the values, keep what is
in {braces}, and save it as `PROJECT/words.json`. Z_UI's own words (Choose a file…, Mode, Speaker A level) stay in English,
because the app is.

## Running it, and checking

```bash
python scripts/render.py cad/assembly.json --out renders          # both themes; add --draft while you're still changing things
python scripts/make_pdf.py . --theme both                         # guide-dark.pdf and guide-light.pdf
```

Then look at the pages before the user does. Turn them into pictures (`pypdfium2` is installed with the rest) and check each:

- Can you tell from every step's picture alone what to do? Turn the camera or go closer if not.
- Does a label cover the part that is being fitted, or point at the wrong one of two?
- Is any text cut with "…"? Shorten it at its source.
- Do the counts in the chips match the shopping list?
- Does the light one print well: dark parts on a light page, nothing white on white?
