# The enclosure in CAD

Contents: [Start from an example](#start-from-an-example) · [Frames](#frames) · [Room for the board](#room-for-the-board) · [Mounting the board](#mounting-the-board) · [Mounting drivers](#mounting-drivers) · [A knob in the wall](#a-knob-in-the-wall) · [Joining printed parts](#joining-printed-parts) · [Tolerances](#tolerances) · [Airtight](#airtight) · [Splitting for a small bed](#splitting-for-a-small-bed) · [Steps for the guide](#steps-for-the-guide) · [Checks](#checks) · [When something goes wrong](#when-something-goes-wrong)

The model is a Python script, `enclosure.py`, on [build123d](https://pypi.org/project/build123d/) and `scripts/zcad.py`. One script gives everything: STL and STEP files, the coloured model, the steps of the assembly guide and the wiring. Change a number, run it again, and all of it follows.

## Start from an example

Copy the closer one into the project as `enclosure.py`, and change it. Both build, check and render as they are.

| File | What it is |
|---|---|
| `assets/examples/printed.py` | 3D printed: a front plate, a body that prints upright without supports, and a hatch that carries the board. Mono or stereo, sealed or ported, USB or battery |
| `assets/examples/sheet.py` | MDF, plywood or wood with straight cuts only: seven panels, glued, with the board on a shelf |

They are starting points, not the answer. If the user wants a tube, a wedge, a passive radiator, a two-way front or a handle, model that. What has to survive is what makes them work: the board out of the air chamber, one sealed way for the wires, `Assembly` with real parts in it, and `a.extra` with the air's data.

Ask yourself before you start: how does each part get in, with a hand and a screwdriver? Which part comes last? Can the board be taken out again without breaking glue?

## Frames

- **Speaker**: millimetres, X to the right as you look at the front, Z up, the front faces −Y. The front's outside is y = 0, and depth grows with y.
- **Board**: its own frame, from `board.md`: X along the edge with the ports, Y into the board, Z up from the underside. Its ports face −Y.
- Place it with one `Location`, and use the same one for every feature around it: `at * board_posts(...)`, `at * port_openings(...)`. Then ports, buttons and lights can't drift apart.
- Ports to the back, parts up: `Pos(x, DEPTH - SKIN - .4, z) * Rot(0, 0, 180)`. Standing on its ports, parts to the front: `Rot(90, 0, 0)`. Hanging from its ports, parts to the back: `Rot(-90, 0, 0)`. Check with `render.py … --only board`.

## Room for the board

`board.md` has every dimension. What an enclosure needs in short:

| | |
|---|---|
| Around the board | 0.5 mm to the walls, and 95 mm of depth from the front wall to the rear face for the board, its speaker wires and their bend |
| Above it | 22 mm from the board's upper side to the lid (D8's tab is 20.4 mm tall) |
| Below it | 4 mm: leads stick out 2–3 mm |
| Ports in the wall | `port_openings(['J2', 'J6', 'J1'])`. **J2** (USB-C power) always, unless it runs on a battery. J6 is USB for sound and flashing, J1 the line-in |
| **SW3 and SW4** | Reachable from outside in every design: holding both is how the board agrees to a firmware update, and they are the volume keys. `plungers()` makes push pins |
| LEDs | `light_bar()`, in clear or white plastic |
| Antenna | 15 mm without metal around it. No magnet, no foil, no metal panel. The ESP32's end points outwards, to a plastic or wooden wall |
| Heat | Slots over the amplifier, as in the printed example, and openings low down too. The bay may be open to the outside, the air chamber may not |

**Never put the board into the air chamber.** The pressure pushes air out through its ports, and it hisses.

## Mounting the board

Two M2.5 holes near the ports, and nothing at the far end. So: two posts and a rest.

- `board_posts(top=ROOF)` hangs the board from the lid. Its ports, buttons and lights are then in one printed part and line up. `board_posts(floor=-LOW)` stands it on a floor.
- `board_rests(...)`, with the same `top` or `floor`, holds the far edge.
- `fix='insert'` for heat-set inserts, `'self'` for screws straight into plastic, `'through'` for a screw and nut.
- Metal screws of 5 mm head or less. A washer would touch parts.
- SW1 and SW5 are inside. `switch_step()` makes the guide's step that sets them before the board goes in.

## Mounting drivers

`driver_mount(dims, wall)` cuts the opening, a recess for a flush rim, and the screw holes with inserts, and adds bosses where the front is too thin. `flush=False` lays the rim on the outside, for wood without a router. `driver_solids(dims)` is the driver itself.

- It knows round frames, square ones with rounded corners (`square`, `diagonal`) and round ones with ears (`ears`), and makes the recess to fit.
- `dims` comes from the datasheet's drawing (`drivers.md`). **The cutout and the screw circle have to be the maker's numbers**, not guesses. If a sheet doesn't give the depth or the magnet, ask the user to measure once the driver is there, and leave 10 mm.
- 1–2 mm of soft foam tape under the rim makes it airtight. The helper counts it as squeezed to 0.6 mm.
- Leave 25 mm or more behind the magnet.
- A front thicker than the driver's flange plus 10 mm needs a wider opening at the back, or it strangles the driver's rear openings: chamfer the inside edge by 45°.
- Pick screws with `screw_length(size, through, deep)`. It only gives lengths that shops have.

## A knob in the wall

For a volume knob (its code is in `firmware.md`), a button or a jack of the user's own.

- It goes through a wall of the **board's bay**, not of the air chamber: a shaft isn't airtight.
- The usual part is an encoder of EC11 size with a push button and a 20 mm shaft. From the drawing of the [Bourns PEC11R](https://www.bourns.com/docs/Product-Datasheets/PEC11R.pdf): bushing M7 × 0.75 and 7 mm long, so a 7.3 mm hole; washer 12 mm wide and 0.5 mm thick; nut 10 mm wide and 2 mm high. That leaves **4 mm of wall at most**. With the 15 mm shaft the bushing has 5 mm, and the wall 2 mm.
- Behind the wall it takes 12.5 × 13.4 mm, 6.5 mm deep, and 4 mm more for the pins and wires. A pocket of 12.9 × 13.8 mm from inside thins the wall and stops the body from turning with the knob.
- The shaft is 6 mm wide, 4.5 mm at its flat. A printed knob gets 0.1 mm of play, and a hollow foot that clears the nut.
- Ready-made modules with a little circuit board differ from shop to shop. Measure the one that is there.
- Encoder, nut, knob and its five wires (`cable()`) go into `a.add()` like all other parts, or they are missing from the shopping list and the steps. A plug on J5 lets the part with the knob come off.

## Joining printed parts

| Joint | Use it for | Rules |
|---|---|---|
| **Heat-set insert and machine screw** | Everything that may be opened again | `insert_hole('M3')`. 1.6 mm of plastic around it at least, better 2. 1.5 mm deeper than the insert. At right angles to a face that a soldering iron can reach |
| **Screw straight into plastic** | Low load, opened twice in its life | `pilot` in `SCREWS`, 8 mm deep or more, `self_tapping=True` on the part |
| **Screw and nut** | Where both sides are in reach | A pocket for the nut: 5.7 mm across for M3 with 0.2 mm of play |
| **Tongue and groove, glued** | A part that was cut to fit the bed | `tongue_joint()` |
| **Hook and screw** | A lid: a tongue slips under one edge, screws hold the other | As the hatch in the printed example |
| **Glue alone** | Feet, light bars, acrylic | Clean and roughen first. Super glue for PLA, PETG and ABS, epoxy where it has to be airtight |

- Space the screws of a sealed front 60–90 mm apart, with one near every corner. Foam tape needs even pressure.
- Load screws across the layers, not along them. A boss that stands upright on the bed breaks at a layer line: tie it to a wall with ribs, or merge it into the wall as the example does.
- **Inserts and screws differ from shop to shop**, so the model takes what the shop really has. Put it into `project.json` once the BoM has offers, and run the model again: `"inserts": {"M3": {"insert": 4.0, "od": 4.2, "long": 4, "tip": 3}}` (the hole, the outer diameter, the length, and the depth of free hole under it) and `"screws": {"M3": [8, 16], "M2.5": [6]}` (the lengths in stock). A deeper `tip` lets one length serve in more places. `"head": "phillips"` changes the tools in the guide, and `"board_fix": "self"` puts the board's two screws straight into the plastic, without M2.5 inserts. Usual holes: M2 3.2 mm, M2.5 3.7, M3 4.0, M4 5.3–5.6, with walls of 0.75–1.25 mm at the least ([Accu's chart](https://accu.co.uk/p/488-threaded-insert-hole-size-charts-for-3d-printing-pla-petg-resin), [Qidi's guide](https://qidi3d.com/blogs/guides/heat-set-inserts-3d-prints)).
- For sheet material, see `sheet.md`.

## Tolerances

`zcad.py` has them as constants, per side, for a tuned FDM printer with a 0.4 mm nozzle:

| Name | mm | For |
|---|---|---|
| `PRESS` | 0.05 | Stays in by itself |
| `SNUG` | 0.15 | Pushed in by hand, glued |
| `SLIDE` | 0.25 | Pins, tongues, lids |
| `LOOSE` | 0.4 | A driver's rim, anything over 80 mm long |

- Holes come out 0.1–0.3 mm too small. The screw holes in `SCREWS` allow for it.
- The first layers spread. Chamfer edges on the bed by 0.4 mm where two parts have to meet.
- ABS and ASA shrink by about 0.6%, over 200 mm that is more than a millimetre. Let the slicer correct it, or allow for it.
- For another nozzle or a resin or powder printer, change the constants. Powder (SLS, MJF): 0.3 for `SLIDE`. Resin: 0.15.
- **Have the user print the test piece first.** It costs an hour, and a wrong front costs a day. `a.test_piece(...)` cuts it out of the real parts: a corner with an insert, the pins' sleeves with the pins, a corner of a driver's opening. `a.around('Insert, front 1', by=6)` gives the block to cut with. Every new kind of joint belongs in it.

## Airtight

A leak hisses, and takes the bass away from a sealed box and the tuning from a ported one.

- Everything that belongs to the chamber goes into `a.extra['seal']`. `check_parts.py` fills the model with air and says if it gets out. It can't see gaps under about 2 mm, so those are up to the design.
- **Walls**: 4–5 perimeters make a print airtight. Infill doesn't. Holes for inserts and screws must end inside the wall.
- **Wires**: one PG7 gland from the chamber into the board's bay, or two holes filled with hot glue. Not a slot.
- **Joints**: foam tape on a flat face, closed all around, and pressed by screws. Butt the ends of the tape, don't overlap them.
- Offer a coat of varnish or thin wood glue inside for a big sealed box.
- `cable()` draws wires that stay inside the corners you give. `check_parts.py` reports one that goes through a wall.
- To test: push the cone in gently and let go. In a sealed box it comes back slowly. The guide says so.

## Splitting for a small bed

`check_parts.py` says when a part doesn't fit the user's bed. In this order:

1. Turn it. A long part fits the diagonal.
2. Make the speaker smaller, or its depth bigger, if the user agrees. Fewer joints sound better.
3. Cut it with `tongue_joint(section, depth, share)`: the section is the ring where the walls are cut. Add the tongue to one half, cut the groove from the other, and glue with epoxy. Walls have to be 4 mm or more there.

```python
low, high = body & block(-300, 0, 0, 300, 300, 80), body & block(-300, 0, 80, 300, 300, 300)
joint = tongue_joint(section(body, 80))
low, high = low + joint.add, high - joint.cut
```

Don't cut through a driver's opening, a port or a boss. A cut that is meant to be seen, with a small chamfer on both sides, looks better than one that is hidden badly.

## Steps for the guide

`a.step()` describes one picture and its words. The examples have fourteen, in the order that works. What makes a good one:

- **One action a step**, two at most. Somebody has the speaker in one hand and the page in the other.
- `add` says what comes in. `away` is how far it floats before it goes in, and gives the arrow its direction: the way that the hand moves.
- `only` shows a part by itself on the bench. `hide` takes away what's in front.
- `view=(turn, height)` in degrees: (0, 0) looks at the front, (180, 0) at the back. `pose=(180, 0, 0)` lays it on its top.
- `callouts` for the things that one has to find or tell apart: screw sizes, + and −, which switch goes where.
- `tools` with the size. The words: short, in the order of doing, with the reason where a mistake is easy.
- **Order**: inserts, switches, board, gland, tape and filling, drivers and wires, front, terminals, lid, feet, power. Set the switches before the board is out of reach. Connect + to + in the same way on both sides, or the bass cancels.
- In a two-way speaker, A is the woofer and B the tweeter. SW5 on *Mono* keeps the tweeter silent until two-way is on, so its switch step has to come before the first power-on. `acoustics.md` says why.

Name parts so that a person knows them ("Left driver", not "body_3"), and group small ones: "Screws, front". `bom` ties a part to the line in `bom.json`, and the pictures' numbers come from that.

## Checks

```bash
python enclosure.py
python scripts/check_parts.py cad/assembly.json     # closed, one piece, fits the bed, nothing overlaps, ports and buttons free, airtight, litres, tuning
python scripts/render.py cad/assembly.json --out renders --only hero step-05 --draft     # look at it
```

`check_parts.py` finds what can be calculated. Then **look at the pictures**: the hero shot from the front and the back, the board in its bay, and each step. Is it something that the user would put on their desk? Show it to them before you go on to prices and pages of instructions. A new shape costs minutes now, and a day later.

It writes `checks.json`, which the guide needs. If it reports a problem, fix the model and not the check. **`NOT CHECKED` means that it had no data**, such as a model without the board: give it the data, or look at that part yourself. Only `all good` stands for everything.

## When something goes wrong

| It says | Do this |
|---|---|
| A fillet or chamfer fails | Do it last, on fewer edges, or with a smaller radius. Or build the round shape into the sketch, as `flat()` in the example does |
| `has a way out, or a wall under a millimetre` | It names the place and the part. Make the wall thicker there, or close the gap |
| `a post … stands free` | A tall thin column wobbles under the nozzle and comes out as strings. Let it run into a wall, or join it with a rib |
| `can't be pressed from outside` | SW3 or SW4 has something over it. `plungers()` makes pins, or leave a hole of 5 mm above each button |
| `no step says when it goes in` | A bought part that the guide never mentions. Put it into the `add` of a step |
| `share N mm3` | Two parts are in the same place. Where that is wanted, put them in one group |
| `separate pieces` | A boss or rib doesn't touch the wall. Let it go in by 0.5 mm |
| `surface is not closed` | Two solids touch along an edge only. Overlap them by 0.01 mm |
| It got very slow | Cut with one fused tool instead of fifty single ones: `part - fuse(*holes)` |
| `is out of reach` from `solve()` | The litres don't fit in that width and height. Make it wider, or ask the acoustics for less |
| The air comes out far off | `inside` in `a.extra` has to be a point in the chamber's air, not in a wall or a driver |
