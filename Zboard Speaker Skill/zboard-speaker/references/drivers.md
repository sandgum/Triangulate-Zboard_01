# Choosing drivers

Contents: [What suits the board](#what-suits-the-board) · [Finding candidates](#finding-candidates) · [The data](#the-data) · [drivers.json](#driversjson) · [The shortlist](#the-shortlist) · [Letting the user pick](#letting-the-user-pick) · [After the choice](#after-the-choice)

The driver decides more about the sound than everything else together, and usually costs the most. So look widely, work every candidate out in its best box, and let the user choose from a few that are really different.

## What suits the board

| | Look for | Why |
|---|---|---|
| Impedance | **4–8 Ω nominal** on each output. 4 or 6 Ω is best | 4 Ω gives twice the power of 8 Ω from the same 15 V. Under 4 Ω the amplifier can shut itself off |
| Power | 15–40 W continuous | The board gives 12–23 W a speaker. More is only headroom |
| Sensitivity | 84 dB or more at 2.83 V | 3 dB more is as good as twice the amplifier |
| Xmax | 3 mm or more, one way | It's what makes bass in a small box |
| Fs and Qts | Fs under 100 Hz for 3 inches, under 70 Hz for 4. Qts 0.3–0.6 | Above that it won't go low in any small box |
| Data | Fs, Qts, Vas, Sd, Re and Xmax from the maker | **Without these there is nothing to calculate. Don't shortlist it**, however cheap |

Which kind:

- **One full-range driver of 2.5–4 inches a side**: stereo, no crossover, the least to go wrong. The default for a first speaker.
- **A woofer and a tweeter, mono**: clearer and louder, 24 dB an octave crossover in the board. For one good box, or a pair of them on two boards.
- **Two full-range drivers and a passive radiator**: the shape of most portable speakers. The deepest bass for its size.
- **Two drivers on one output**: 8 Ω ones in parallel. More area, the same voltage.

Leave out: car speakers without data, "Hi-Fi 3 inch 15 W" sets that name neither maker nor model, 2 Ω drivers, drivers for closed headphones or phones, and subwoofers of 6 inches and up, which want more litres and watts than the board has.

## Finding candidates

Search in this order, and stop once there are eight or so with full data:

1. **Shops of the user's country that sell to builders.** Search "full range driver 4 ohm" with the country's words, and "speaker driver Thiele Small" with its name. Marketplaces last: their data is often invented.
2. **Makers whose sheets can be trusted for this**: Dayton Audio, Tang Band, Peerless by Tymphany, SB Acoustics, Visaton, Monacor, FaitalPRO, Wavecor, HiVi, Mark Audio, Scan-Speak, Seas, Tectonic, Fountek. Search the maker's name with the size, then see who sells it in the region.
3. **Known bargains**: search "best budget full range driver" with the size and the year, and look at what builders really used, on forums and in reviews. Then check price and stock yourself.
4. **Salvage**: drivers from a good broken speaker cost nothing. Only with a measured impedance and a guess of the rest, so say that the bass is then a guess too.

**A budget is for the whole speaker.** Aim for drivers that take about a third of it, all of them together with shipping. In a real shopping list for a printed stereo speaker they took 37%, the charger 16%, screws, inserts and gland 16%, and filament, tape, felt and wire 31%. What the user has at home leaves more for the drivers.

Cheap first: compare per working speaker, so the price of all drivers with shipping and customs. A driver at half the price is often as good in a small box, because the box and 15 V are the limit and not the driver. When two are close, take the one that is in stock in the user's country.

Read the product page itself before anything goes on the list: price, stock, impedance (many drivers come in 4 and 8 Ω under one name), and whether it's sold singly or in pairs. `sourcing.md` has the rules for prices.

## The data

Take it from **the maker's datasheet**, and keep its link. Shops copy it wrongly. `acoustics.py check` compares the numbers with each other and finds most mistakes.

**Look at the drawing with your own eyes.** Its numbers are often not in the PDF's text, so turn the page into an image: `pypdfium2.PdfDocument("sheet.pdf")[0].render(scale=2).to_pil().save("sheet.png")`. It settles the frame's shape, the screws, the depth, and above all the cutout: **the opening has to be 1 mm wider than the basket**, the widest thing behind the rim. A shop's "cutout" can be smaller than that, and then the driver doesn't go in.

| Trap | What to do |
|---|---|
| Xmax "peak to peak" | Halve it |
| Vas in cubic feet or m³, Sd in m² or in² | `vas` in litres (1 ft³ = 28.3 l), `sd` in cm² (1 in² = 6.45 cm²) |
| Sensitivity at 1 W | `"sens_at": "1W"`. For 4 Ω that is 3 dB less than at 2.83 V |
| Le at 10 kHz | Fine. It only matters for the treble |
| "Max power 60 W" | `pe` is the continuous or RMS or nominal one |
| Two versions, 4 and 8 Ω | Take the right column |
| Something is missing | Vas, Qts and Mms follow from others: `vas` from `sd` and `cms`, `qts` from `qms` and `qes`. The script fills those in |
| Cutout and depth swapped, or a cutout smaller than the basket | The drawing decides |
| Nothing on the depth or the cutout | Look for the drawing, a second shop, or a CAD file. No cutout, no enclosure |
| The site refuses to load for you | Don't try to get around that. Take the maker's sheet, a shop's copy of it, or ask the user to open the link |

## drivers.json

`{"drivers": [ … ]}`, one object for each. Tweeters and passive radiators go into the same list.

```json
{
  "id": "nd91", "name": "Maker Model-4", "role": "full", "kind": "3.5-inch full-range",
  "fs": 75, "qms": 4.3, "qes": 0.6, "qts": 0.53, "vas": 1.9, "sd": 32.2, "re": 3.5, "le": 0.25,
  "z": 4, "pe": 30, "xmax": 4.6, "sens": 84.5, "f_high": 18000,
  "dims": {"frame": 93, "basket": 79, "cutout": 80, "depth": 48, "flange": 3.5, "magnet_d": 44, "magnet_h": 14,
           "screw_circle": 87.5, "screws": 4, "screw_d": 3.8},
  "source": "https://maker.example/datasheet.pdf",
  "price": {"amount": 2150, "currency": "INR", "symbol": "₹", "shop": "Shop", "url": "https://…", "in_stock": true, "checked": "2026-12-29"},
  "pros": ["Deepest bass here for its size"], "cons": ["Needs a port of 10 cm"],
  "pick": "My pick: the most bass for the money in a box this small"
}
```

| Field | Unit | |
|---|---|---|
| `id`, `name` | | A short id, and the name as the maker writes it |
| `role` | | `full`, `woofer`, `tweeter` or `passive` |
| `kind` | | What the user reads: "3-inch full-range, neodymium" |
| `fs`, `qts`, `qms`, `qes` | Hz, – | |
| `vas`, `sd` | litres, cm² | |
| `re`, `z`, `le` | Ω, Ω nominal, mH | |
| `pe`, `xmax` | W continuous, mm one way | |
| `mms`, `cms`, `bl` | g, mm/N, Tm | Optional. More to check against |
| `sens`, `sens_at` | dB | `2.83V` (the default) or `1W` |
| `f_high` | Hz | Where the maker's curve ends, for the picture |
| `low_limit` | Hz | Tweeters: the lowest crossover that the maker allows |
| `dims` | mm | `frame`, `basket` and `cutout` are diameters. `depth` is from the flange's back to the end of the magnet. `flange` is the metal's thickness. `screw_circle` goes through the holes' centres. The frame's shape: round without more, `"square": true` with its `diagonal` over the rounded corners, or `ears`: the size across them, for a round frame with an ear at each screw |
| `count`, `series` | | More than one of them on an output |
| `tweeter`, `radiator` | id | A woofer's partner on the list |
| `source` | | The datasheet's link |

A passive radiator needs `fs`, `mms`, `sd`, `xmax` and `dims`, and `count` if there are two. For a tweeter `fs`, `z`, `re`, `sens`, `pe`, `low_limit` and `dims` are enough.

## The shortlist

Three or four, never more than five, and **different from each other** in something that the user can judge: the cheapest that still works, the one with the most bass, the smallest, the best sound. Two that differ by 2 Hz are one.

```bash
python scripts/acoustics.py check drivers.json
python scripts/acoustics.py compare drivers.json --litres 5 --supply usb15 --channels 2        # everything, to choose from
python scripts/shortlist.py drivers.json --only a b c --litres 5 --supply usb15 --channels 2 --out shortlist
```

`--litres` is what the user's size can really hold, and `--longest` the longest port that fits behind the magnets, in cm. With 6 litres in a box that takes 4, the wrong driver wins.

`shortlist.html` puts them side by side in Z_UI's look: drawings at one scale, bass, loudness, the box they need, the price for all of them, what speaks for and against, and one chart. The loudness is what each one plays with its safe speaker levels, so a driver with 2 mm of travel shows its limits. `shortlist.md` is the same as a table, and `shortlist.json` has a `preview` text for each.

Write `pros` and `cons` for this user, in plain words with the reason: "Deep enough that kick drums have weight", "8 Ω: about 3 dB quieter on this board". At least one honest con each. Leave out the numbers that the card calculates, such as the deepest bass: they are wrong as soon as you try another box. `pick` goes on one, with why.

## Letting the user pick

**The user picks the driver, not you**, because it sets the size, the sound and most of the price. In this order:

1. Show the page where the user can see it: in a widget, an artifact or a browser pane, or as a link for their own browser. In a Claude widget, its *Pick* buttons write the answer into the message box, for the user to send. Anywhere else they copy it, for the user to paste into the chat. If no page can be shown, the table from `shortlist.md` goes into the chat.
2. Then ask with your question tool if you have one: one option for each driver, your pick first and marked as recommended, the price in its description, and `preview` from `shortlist.json` where an option can have one. Without the tool, number them in the chat.
3. Say in one or two sentences what you would take and why.

If the user likes none of them, ask what is missing (cheaper, smaller, deeper, louder) and search again with that.

## After the choice

- Put its id into `project.json` as `driver`, and `tweeter` or `radiator` beside it.
- Look at price and stock again when the BoM is priced. If it has sold out by then, go back to the user with the next one. Don't swap it silently.
- Tell the user not to print or cut the front before the driver is in their hands, and to measure its frame and cutout with a caliper: that is a few minutes against a wasted day.
