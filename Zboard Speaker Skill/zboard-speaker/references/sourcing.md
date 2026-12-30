# Buying: prices and the BoM

Contents: [What counts](#what-counts) · [What a complete BoM has](#what-a-complete-bom-has) · [Searching](#searching) · [Reading a product page](#reading-a-product-page) · [bom.json](#bomjson) · [Pricing it](#pricing-it) · [What to tell the user](#what-to-tell-the-user)

## What counts

**The cheapest total to the user's door, from parts that are in stock today.** So shipping counts, a pack of 100 screws counts as a whole pack, and one shop that has eight things often beats eight shops that are each a little cheaper. `bom.py` works that out from the offers that you found. You find the offers, and never fill in a price from memory: a guessed price makes the whole total worthless.

Ask the user for the country, and the postcode or state only if shipping depends on it. Don't put the user's name, address or project into a search or a shop's form. Never order anything: the guide has the links.

## What a complete BoM has

Go through the parts in `cad/assembly.json` (`bom` on each part) and this list. The usual gaps are in the last two rows.

| Kind | |
|---|---|
| **Parts** | Zboard_01 (`have: true` if it's there already), drivers, passive radiators, USB-C PD charger or battery with BMS and its own charger, 3 A fuse and holder (battery), power switch, cable gland |
| **Hardware** | Heat-set inserts of each size, screws of each size and length, nuts, washers, feet, handle, panel connectors |
| **Consumables** | Filament or sheet material, foam tape for the seals, speaker wire, solder, polyester wadding, glue (super glue, wood glue, epoxy), sandpaper, paint or oil |
| **Tools** that somebody may not have | Soldering iron, tips for inserts, hex keys, small screwdriver, wire stripper, drill bits and hole saws in the sizes needed, clamps |

- Count from the model: `python -c "import json,collections; print(collections.Counter(p['bom'] for p in json.load(open('cad/assembly.json'))['parts'] if p['bom']))"`. A driver is several solids there, so count drivers by hand.
- Filament: the grams from `prints.json`, plus 10%. Sheets: from `cuts.json`.
- Wire: about 40 cm of twin wire for each driver, and the way through the box.
- 10–20% more screws and inserts than needed. They fall behind the bench.
- Ask which tools and consumables the user has, in one question, and mark those `have: true`. They stay in the guide, without a price.

## Searching

1. **One search for each part in the user's region**, in the region's language, with its units, and the word for "buy": `kaufen`, `acheter`, `खरीदें`, `buy`. `board.md` has search terms for what the board needs.
2. Look at **three offers or more** for everything that costs more than a meal: a builder's shop, a marketplace, a general shop. For screws two are enough.
3. **Then fill up.** When a shop is in the plan for one big thing, look there for the small ones. That's how shipping gets cheap.
4. Open each product page. A search result's price is old, or another variant's. **The page has to be live**: some agents search a saved copy of the web, Codex among them unless it is told otherwise (`agents.md`).
5. Prices from another country: add shipping, customs and import tax, and say so. Below a free limit there may be none, but look the limit up.

Shops worth a look, as a start and not a limit: they open and close, so search for what is best in the region today.

| Region | Drivers | Hardware, filament, electronics |
|---|---|---|
| USA, Canada | Parts Express, Madisound, Meniscus Audio, Solen (CA) | McMaster-Carr, Bolt Depot, Micro Center, DigiKey, Amazon |
| EU | SoundImports (NL), Lautsprechershop (DE), Toutlehautparleur (FR) | Reichelt, Conrad, 3DJake, Obi, Leroy Merlin, Amazon |
| UK | Falcon Acoustics, Blue Aran, Wilmslow Audio | CPC Farnell, Screwfix, Accu, Amazon |
| India | DIYAudioCart, The Audio Crafts, Audiofy (SB Acoustics) | Robu, ElectronicsComp, Industrybuying, Amazon |
| Australia, New Zealand | The Loudspeaker Kit, Wagner Online, NB Audio | Core Electronics, Altronics, Jaycar, Wiltronics, Bunnings |
| Everywhere | AliExpress, for hardware. Slow, and drivers there seldom have true data | |

**Many shops refuse automated readers** (403, 429), and some hide their stock or show every state at once ("In Stock Low Call Out of Stock"). Don't try to get around a refusal. Go to another shop, or give the user the link and ask what the page says. Don't write "in stock" because nothing says otherwise: that is what `open` is for, below. Around holidays, look for a note that the shop is closed.

## Reading a product page

- **Stock**: "in stock", "ships today", a number. "Available to order" and "backorder" aren't in stock.
- **The variant**: 4 or 8 Ω, M3 × 5.7 or M3 × 4 inserts, 1.75 or 2.85 mm filament, colour.
- **The pack**: per piece, per pair, per 100.
- **Tax**: consumer prices in the EU, the UK, India and Australia have it. In the USA and Canada it comes on top: put it in `tax_included: false` and say so.
- **Shipping** to the user's region, and from what sum it's free. If it only shows at the checkout, look for the shop's shipping page. If you can't find it, leave `shipping` out: the guide then says that it isn't known.

## bom.json

```json
{
  "region": {"country": "Germany", "currency": "EUR", "symbol": "€", "tax_included": true},
  "rates": {"USD": {"rate": 0.91, "source": "https://…", "checked": "2026-12-29"}},
  "shops": {
    "si": {"name": "SoundImports", "shipping": 6.95, "free_over": 150},
    "amz": {"name": "Amazon.de", "shipping": 0}
  },
  "lines": [
    {"id": "board", "name": "Zboard_01", "kind": "part", "need": 1, "unit": "pcs", "have": true},
    {"id": "nd91", "name": "Maker Model-4", "kind": "part", "spec": "3.5\" full-range, 4 Ω", "need": 2, "unit": "pcs",
     "offers": [
       {"shop": "si", "title": "Maker Model-4 3.5\" driver", "url": "https://…", "price": 31.9, "pack": 1, "in_stock": true, "checked": "2026-12-29"},
       {"shop": "amz", "url": "https://…", "price": 38, "currency": "EUR", "pack": 1, "in_stock": true, "checked": "2026-12-29"}
     ]},
    {"id": "filament", "name": "PETG, black", "kind": "consumable", "spec": "1.75 mm", "need": 1025, "unit": "g",
     "offers": [{"shop": "amz", "url": "https://…", "price": 17.9, "pack": 1000, "in_stock": true, "checked": "2026-12-29"}]}
  ]
}
```

| Field | |
|---|---|
| `region.symbol_after` | `true` where the sign follows the number |
| `rates` | For every other currency: what one unit is worth in the user's |
| `shops.*.shipping` | For one order. Leave it out if you couldn't find it. `free_over`: from what sum it's free |
| `lines.*.id` | The same as `bom` on the part in the model, and as the driver's `id` |
| `kind` | `part`, `hardware`, `consumable` or `tool` |
| `need`, `unit` | What goes into this speaker: pieces, g, m, ml |
| `spec` | One short line, for the guide |
| `offers.*.pack` | How many of `unit` one order of it has |
| `offers.*.price` | For one pack, a plain number |
| `in_stock` | `true` only if the page says so for this very item, `false` if it says no, `null` if you couldn't tell |
| `lines.*.open` | Only for a line without an offer that is surely in stock: why, in one sentence. The cheapest offer with `null` then counts, marked "ask if it's in stock" in the guide. Without any offer it stays out of the total and says so. **First look at two more shops** |
| `checked` | The date on which you read the page |

## Pricing it

```bash
python scripts/bom.py bom.json --out bom_priced.json
```

It tries every set of shops and takes the cheapest total with shipping. It refuses lines without an offer in stock, unknown currencies and missing links, and warns about prices older than a week. **It also holds the list against `cad/assembly.json`**: every `bom` of the model needs a line, with at least as many pieces, and the filament has to weigh as much as the prints. What the model doesn't have, such as the charger, solder and glue, only you can miss. Then look at the result with your own eyes:

- **One thing from a shop of its own, with 8 € of shipping?** Look for it in a shop that is in the plan already, add that offer, run it again.
- **Four kinds of screws, each in a pack of 25?** Put the lengths that the shop has into `project.json` as `"screws": {"M3": [8, 16]}`, and the model takes only those. Fewer kinds are cheaper and harder to mix up. Its inserts go into `"inserts"`: see `enclosure.md`.
- **Filament just over a reel?** 1.1 kg cost as much as 2. Four walls in place of five, 15% infill or a slightly smaller box can save a reel. Or say what the rest is good for.
- A line that costs more than you'd expect: is it the pack? Look for a smaller one.
- Anything that the user could have at home, or that a friend's drawer has: say so.

## What to tell the user

The total, what of it is shipping, how many shops, and what goes into the speaker as against what is left over in packs. The date of the prices, since they move. What you couldn't find in stock or couldn't check. And one idea to save more, if there is one: another driver, a sheet offcut, a charger that they have.
