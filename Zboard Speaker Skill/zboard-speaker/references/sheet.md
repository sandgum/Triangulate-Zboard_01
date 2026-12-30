# Enclosures from wood and other sheet material

Contents: [Ask first](#ask-first) · [Which material](#which-material) · [Finding a sheet](#finding-a-sheet) · [How it gets cut](#how-it-gets-cut) · [Joints](#joints) · [Details that matter](#details-that-matter) · [cut.py](#cutpy) · [Finish](#finish)

For users without a 3D printer or a service. The example is `assets/examples/sheet.py`: seven panels with straight cuts, glued.

## Ask first

> What sheet material do you have, and how thick is it? If you haven't bought any, I'll look for the best one for the money near you. And what can you cut with: a saw, a router, a laser cutter, or should the shop cut it?

Measure, don't trust the label: "18 mm" plywood is often 17.5. A caliper on the real sheet goes into `project.json` as `sheet.thickness`, and all panels follow.

## Which material

| | Sound | Work | Best thickness for 2–8 litres |
|---|---|---|---|
| **MDF** | Very good: heavy and dead | Cuts clean, takes paint. The dust is bad for lungs: mask and vacuum. Swells in water | 12 mm |
| **Birch plywood** | Good: stiff and light | Beautiful edges, holds screws. Costs 2–4 × MDF | 12 mm, 9 mm with braces |
| **Poplar or pine plywood** | Fair | Cheap and light. Voids inside can leak | 12–15 mm |
| **Chipboard, melamine-faced** | Good, heavy | Often lies about as old furniture. Edges need tape | 16 mm |
| **Solid wood** | Good, if stiff | Moves with the seasons: glue only along the grain, no wide panels across it | 12–18 mm |
| **HDF, hardboard** | Too thin alone | For the bay's back plate | 3 mm |
| **Acrylic** | Rings a little | Needs a laser or a fine saw. Shows everything. Drill slowly, or it cracks | 5–8 mm with braces |
| **HDPE boards** | Dead, but soft | Can't be glued: screws only | 10 mm |
| **Metal** | Rings, and blocks Bluetooth | Not for the board's bay | |

Check a panel with `acoustics.py panel A B T mdf`: 350 Hz or more. Thinner sheets work with a brace across the middle, two layers glued together also do.

**Cost-effective and sound**: 12 mm MDF nearly everywhere, and birch plywood if the wood is to be seen. Offcuts are the best deal of all: DIY stores sell them for next to nothing, and a small speaker needs 0.3 m².

## Finding a sheet

1. Run the model once with 12 mm and `cut.py` with a usual sheet (2440 × 1220, 1200 × 600 or 600 × 300 mm) to see how much is needed.
2. Search in the region's language: "12 mm MDF sheet cut to size", "MDF Platte 12 mm Zuschnitt", "contreplaqué bouleau 12 mm découpe".
3. Compare the price of **what has to be bought** and not the price per square metre: a small cut piece is often cheaper than a quarter sheet. Shipping for boards is dear, so look for a shop nearby: DIY stores cut for free or for little.
4. Shops that cut to size deliver the panels ready to glue. Give them `cuts.json`'s list of rectangles, and drill the round holes at home.
5. Prices go into `bom.json` like everything else, with `kind: consumable` and the area in m², or a sheet as one piece.

## How it gets cut

| | What it means for the design | `--kerf` |
|---|---|---|
| **The shop's saw** | Rectangles only, ±1 mm. Order the pieces in pairs of equal length so that errors cancel | 4 |
| **Table or track saw** | Rectangles, ±0.5 mm. Mitres are possible | 3 |
| **Jigsaw, hand saw** | ±1–2 mm. Plan to sand or trim the edges after gluing | 2 |
| **Router with a circle jig** | Clean driver openings and recesses for flush rims | 6 |
| **Hole saws and a drill** | Driver openings in standard sizes: check that there is one for the cutout | – |
| **Laser cutter** (own, makerspace, service) | Any outline from the DXF. Usually up to 6–10 mm. Not PVC, and not every MDF | 0.2 |
| **CNC router** | Any outline and depth. Inside corners get the bit's radius | the bit |

Ask what is there before you design a round opening of 93.4 mm.

## Joints

- **Butt joint with glue and clamps** is all that a small box needs. Wood glue is stronger than MDF itself. Clamps or strong tape for an hour, a day before it plays.
- A bead of glue along every inside seam makes it airtight.
- Screws only help while the glue dries: drill 2.5 mm pilots for 4 mm screws, or MDF splits. Not closer than 30 mm to a corner.
- Dowels or biscuits line panels up. Mitres look best and are the hardest.
- **Leave one panel to be screwed on** with foam tape, or make the driver's opening the way in. Everything else can be glued.
- For screws that come out again: threaded inserts for wood (M4), or T-nuts behind the panel. Wood screws in MDF hold three or four times.

## Details that matter

- **The front**: a driver whose rim lies on the wood (`flush=False`) needs no router. With 12 mm and more, chamfer the back of the opening by 45° so that the driver can breathe.
- **The board's bay** is on top or behind, closed off from the air. Its back plate is thin (3 mm), so that the plugs reach their ports, with the openings from `port_openings()`.
- **Buttons**: a 5 mm dowel for each of SW3 and SW4, in 5.5 mm holes. **Lights**: 3 mm clear rod, or a thin window.
- **The port**: a cardboard or PVC tube of the right inner diameter, glued into its hole. PVC pipe is cheap, comes in fixed sizes, and `--port-d` has to be the real inner one.
- **Wires**: through a PG7 gland, or a hole filled with glue.
- Wood blocks Bluetooth hardly at all. Foil-faced or metallic laminates do.

## cut.py

```bash
python scripts/cut.py cad/assembly.json --sheet 1200 600 --kerf 3
```

It packs the panels onto sheets and writes `cad/cuts.json`, which the guide draws with sizes and hole positions, and a DXF for each sheet with the layers CUT, DRILL and TEXT. `--grain` keeps every panel in the direction of the grain. Panels of another thickness, like the bay's plate, get a sheet of their own.

For a shop that only wants rectangles, the list in the guide is enough. For a laser, check that 1 unit is 1 mm after opening the file.

## Finish

Round the edges with 120 then 180 grit. **MDF** drinks paint: seal its edges with thinned wood glue or sanding sealer, then prime, sand, paint twice. **Plywood**: hard wax oil, two thin coats. Paint before the drivers go in, and keep paint off the faces that seal. All of it belongs in the BoM as consumables, if the user wants it.
