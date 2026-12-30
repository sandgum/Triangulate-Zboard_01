"""A speaker from sheet material around the Zboard_01: MDF, plywood or solid wood, with straight cuts only.

    python enclosure.py            # reads project.json and drivers.json, writes cad/
    python cut.py cad/assembly.json --sheet 1200 600

    The bottom and the shelf run between the two sides, the back between those four. All of it is glued. The front covers
    the whole face. The board sits on the shelf, in a bay behind a thin plate with the openings for its ports. The lid is
    only screwed on. Two pieces of dowel reach the board's buttons, and four of clear rod carry its lights.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = json.load(open(HERE / 'project.json', encoding='utf-8'))
sys.path.insert(0, P['skill'] + '/scripts')
from zcad import *                                                          # noqa: E402

DRIVERS = {d['id']: d for d in json.load(open(HERE / 'drivers.json', encoding='utf-8'))['drivers']}
BOX = P['box']
driver = DRIVERS[P['driver']]
k = driver_dims(driver['dims'])
sides = (-1, 1) if P['mode'] == 'stereo' else (0,)

# ---- Sizes. Change these first ----
T = P['sheet']['thickness']
PLATE = P['sheet'].get('plate', 3.)     # the bay's back: 3 mm plywood, HDF or acrylic
EDGE = 14.                              # from a driver's frame to the outside
LOW, ROOF = 6., 23.                     # under the board, and from the board to the lid: D8 is 20.4 tall
frame = k['frame'] * (1.02 if k['square'] else 1)
gap = P.get('gap', 12.) if len(sides) > 1 else 0
W = P.get('width') or round(max(len(sides) * frame + (len(sides) - 1) * gap + 2 * EDGE, 66 + 2 * T + 16))
bay = LOW + ROOF
H = P.get('height') or round(max(EDGE + frame + 4 + T + bay + T, 2 * T + frame + bay + T))
inner = W - 2 * T
shelf = H - T - bay                     # the shelf's upper face
spots = [(s * (frame + gap) / 2, (shelf - T) / 2 + (2 if shelf - T > frame + 2 * EDGE else 0)) for s in sides]
BACK = min(T, P['sheet'].get('back', T))
port_x, port_z = P.get('port_at', (0, T + BOX.get('port_d', 0) / 2 + 14))
PIPE = P.get('port_wall', 2.5)          # the tube's own wall


def chamber(depth):
    """The air: the inside of the box, less what stands in it."""
    room = block(-inner / 2, T, T, inner / 2, depth - BACK, shelf - T)
    for x, z in spots:
        room += Pos(x, T / 2, z) * Rot(90, 0, 0) * Cylinder(k['cutout'] / 2, T + .1)
        for _, s, _, _ in driver_solids(k):
            room -= Pos(x, driver_seat(k, flush=False), z) * s
    if BOX['kind'] == 'ported':
        room -= Pos(port_x, depth - BOX['port_length'] * 5, port_z) * Rot(90, 0, 0) * Cylinder(BOX['port_d'] / 2 + PIPE, BOX['port_length'] * 10)
    return room


least = T + max(95 + PLATE, k['depth'] + 25 + BACK, BOX.get('port_length', 0) * 10 + .6 * BOX.get('port_d', 0))
DEPTH = least if litres(chamber(least)) >= BOX['net'] else solve(lambda d: litres(chamber(d)), BOX['net'], least, 700)
DEPTH = float(round(DEPTH))

# ---- Panels ----
left = block(-W / 2, T, 0, -W / 2 + T, DEPTH, H - T)
right = block(W / 2 - T, T, 0, W / 2, DEPTH, H - T)
bottom = block(-inner / 2, T, 0, inner / 2, DEPTH, T)
shelf_panel = block(-inner / 2, T, shelf - T, inner / 2, DEPTH, shelf)
back = block(-inner / 2, DEPTH - BACK, T, inner / 2, DEPTH, shelf - T)
front = block(-W / 2, 0, 0, W / 2, T, H)
lid = block(-W / 2, T, H - T, W / 2, DEPTH, H)
plate = block(-inner / 2, DEPTH - PLATE, shelf, inner / 2, DEPTH, H - T)

WOOD = dict(d=3.5, head=7., pilot=2.2)  # a usual countersunk wood screw
drive = min(30, max(16, T + 13)) // 1   # how long the ones through a panel are


def wood_screw(length, d=WOOD['d'], head=WOOD['head']):
    """Points down from z = 0, its head flush."""
    k_ = (head - d) / 2
    return rod(0, 0, -length, -length + 4, .6, d) + rod(0, 0, -length + 4, -k_, d) + rod(0, 0, -k_, 0, d, head)


mounts = []
for x, z in spots:                      # the drivers lie on the front, so no router is needed
    front -= Pos(x, 0, z) * Rot(-90, 0, 0) * Cylinder(k['cutout'] / 2 + .5, 3 * T)
    for i in range(k['screws']):
        a_ = math.radians(360 / k['screws'] * (i + .5))
        at_ = Pos(x + k['screw_circle'] / 2 * math.cos(a_), 0, z + k['screw_circle'] / 2 * math.sin(a_)) * Rot(90, 0, 0)
        front -= at_ * rod(0, 0, -min(12, T - 2), .01, 2.2)
        mounts.append((x, at_))
if BOX['kind'] == 'ported':
    back -= Pos(port_x, DEPTH - BACK / 2, port_z) * Rot(90, 0, 0) * Cylinder(BOX['port_d'] / 2 + PIPE + .2, 3 * BACK)

at = Pos(BOARD['pcb']['size'][0] / 2, DEPTH - PLATE - .4, shelf + LOW) * Rot(0, 0, 180)
plate -= at * port_openings(P.get('ports', ['J2', 'J6', 'J1']), inner=-.4, outer=-.4 - PLATE).cut
gx, gy = -22., T + 16
shelf_panel -= Pos(gx, gy, shelf) * Cylinder(GLANDS['PG7']['hole'] / 2, 3 * T)
posts = [moved(at, h['x'], h['y'], 0) for h in BOARD['holes']]
for p in posts:
    shelf_panel -= Pos(p.X, p.Y, shelf) * rod(0, 0, -8, .01, 1.8)
buttons = {r: moved(at, BOARD['buttons'][r]['x'], BOARD['buttons'][r]['y'], 0) for r in ('SW3', 'SW4')}
lights = [moved(at, x, BOARD['leds']['y'], 0) for x in BOARD['leds']['x']]
for p in buttons.values():
    lid -= Pos(p.X, p.Y, H) * Cylinder(2.7, 3 * T)
for p in lights:
    lid -= Pos(p.X, p.Y, H) * Cylinder(1.55, 3 * T)
for i in range(7):                      # warm air rises out over the amplifier
    for j in range(3):
        p = moved(at, 12 + 7 * i, 30 + 7 * j, 0)
        lid -= Pos(p.X, p.Y, H) * Cylinder(2, 3 * T)
lid_screws = [Pos(sx * (W / 2 - T / 2), y, H) for sx in (-1, 1) for y in (T + 18, DEPTH - 18)]
for s in lid_screws:
    lid -= s * (rod(0, 0, -T - 1, .01, 3.8) + rod(0, 0, -2.2, .01, 3.8, 8))

# ---- Everything together ----
a = Assembly(P['name'], HERE / 'cad')
mat = P['sheet']['material']
wood = P.get('colors', {}).get('body', '#D3B384' if 'mdf' not in mat.lower() else '#B08B5E')
flat_side, flat_front, flat_level = Rot(0, 90, 0), Rot(-90, 0, 0), Rot(0, 0, 0)
for n, s, lay in (('Left side', left, flat_side), ('Right side', right, flat_side), ('Bottom', bottom, flat_level), ('Shelf', shelf_panel, flat_level),
                  ('Back', back, Rot(90, 0, 0)), ('Front', front, Rot(-90, 0, 0)), ('Lid', lid, flat_level)):
    a.add(n, s, 'sheet', P.get('colors', {}).get('front', wood) if n == 'Front' else wood, rough=.75, lay=lay, material=mat)
a.add('Port plate', plate, 'sheet', P.get('colors', {}).get('plate', '#2B2D31'), rough=.6, lay=Rot(90, 0, 0), material=P['sheet'].get('plate_material', 'thin sheet'))
a.board(at, 'battery' if P.get('power') == 'battery' else 'usb', 'stereo' if P['mode'] == 'stereo' else 'mono')
STEEL = dict(color='#A9ABAE', metal=.9, rough=.35)
names = [{-1: 'Left driver', 1: 'Right driver', 0: 'Driver'}[s] for s in sides]
for n, (x, z) in zip(names, spots):
    a.add_driver(n, Pos(x, driver_seat(k, flush=False), z), k, bom=driver['id'])
for i, (x, way) in enumerate(mounts):
    n = names[[s[0] for s in spots].index(x)]
    a.add(f'Driver screw {i + 1}', way * Pos(0, 0, k['flange'] + SQUEEZED) * wood_screw(16), group='Screws, drivers', label='Wood screw 3.5 × 16', bom='screw-wood-3.5x16',
          self_tapping=True, **STEEL)
if BOX['kind'] == 'ported':
    tube = Cylinder(BOX['port_d'] / 2 + PIPE, BOX['port_length'] * 10) - Cylinder(BOX['port_d'] / 2, BOX['port_length'] * 10 + 1)
    a.add('Port tube', Pos(port_x, DEPTH - BOX['port_length'] * 5, port_z) * Rot(90, 0, 0) * tube, color='#4A4D52', rough=.5, bom='port-tube')
a.add('Cable gland', Pos(gx, gy, shelf) * gland('PG7', T), color='#1B1C1E', rough=.5, bom='gland-pg7')
rests = [moved(at, x, 60.4, 0) for x in (25.8, 60)]                         # two more are glued under the far edge
for i, p in enumerate(posts + rests):
    a.add(f'Spacer {i + 1}', Pos(p.X, p.Y, shelf) * (rod(0, 0, 0, LOW, 6.6) - rod(0, 0, -1, LOW + 1, 3.2)), color='#E8E8EA', rough=.6, group='Spacers',
          label='6 mm spacer', bom='spacer-6')
for i, p in enumerate(posts):
    a.add(f'Board screw {i + 1}', Pos(p.X, p.Y, shelf + LOW + PCB + 1.3) * wood_screw(16, 2.5, 5), group='Screws, board', label='Wood screw 2.5 × 16',
          bom='screw-wood-2.5x16', self_tapping=True, **STEEL)
for i, (r, p) in enumerate(buttons.items()):
    tip = BOARD['buttons'][r]['top_z'] + .15 + shelf + LOW
    a.add({'SW3': 'Volume up pin', 'SW4': 'Volume down pin'}[r], Pos(p.X, p.Y, 0) * (rod(0, 0, tip, H + 1.5, 5) + rod(0, 0, tip + 1.2, tip + 2.8, 7.6)), color='#E2C79A',
          rough=.7, group='Push pins', label='5 mm dowel with a ring', bom='dowel-5')
for i, p in enumerate(lights):
    a.add(f'Light {i + 1}', Pos(p.X, p.Y, 0) * rod(0, 0, shelf + LOW + BOARD['leds']['top_z'] + 1, H, 3), color='#F4F6F8', alpha=.7, rough=.3, group='Lights',
          label='3 mm clear rod', bom='rod-3')
for i, s in enumerate(lid_screws):
    a.add(f'Lid screw {i + 1}', s * wood_screw(drive), group='Screws, lid', label=f'Wood screw 3.5 × {drive:.0f}', bom=f'screw-wood-3.5x{drive:.0f}', self_tapping=True, **STEEL)
for i, (x, y) in enumerate(((-1, 0), (1, 0), (-1, 1), (1, 1))):
    a.add(f'Foot {i + 1}', foot(x * (W / 2 - 16), 18 if not y else DEPTH - 16), color='#141517', rough=.9, group='Feet', label='Foot', bom='feet')

poles = {p['net']: p['x'] for p in BOARD['ports']['J3']['poles']}
for i, (x, z) in enumerate(spots):
    letter = 'AB'[i]
    for sign, color, dx in (('+', '#C0392B', 1.3), ('-', '#1B1C1E', -1.3)):
        end = moved(at, poles[letter + sign], BOARD['ports']['J3']['face_y'] + .5, 6)
        tab = Vector(x + (10 if sign == '+' else -10), k['depth'] * .62, z + k['cutout'] * .36)
        low = Vector(gx + dx, gy + (1.4 if i else -1.4), shelf - T - 9)
        a.add(f'Wire {letter}{sign} to the gland', cable([tab, Vector((tab.X + low.X) / 2, k['depth'] + 14, shelf - T - 24), low]), color=color, rough=.6,
              group=f'Wires {letter}', label='Speaker wire', bom='speaker-wire')
        a.add(f'Wire {letter}{sign} to the board', cable([low, Vector(low.X, low.Y, shelf + 14), Vector(end.X, end.Y - 11, end.Z + 4), end]), color=color,
              rough=.6, group='Wires, bay', label='Speaker wire', bom='speaker-wire')

a.extra |= dict(air_litres=round(litres(chamber(DEPTH)), 3), size=[W, DEPTH, H], inside=[0., DEPTH - BACK - 8, shelf - T - 8],
                seal=['Left side', 'Right side', 'Bottom', 'Shelf', 'Back', 'Front', 'Cable gland', 'Port tube'],
                openings=[dict(name='cable', at=[gx, gy, shelf + 4], d=GLANDS['PG7']['cable'][1] + 1, axis='z')])
if BOX['kind'] == 'ported':
    a.extra['openings'].append(dict(name='port', at=[port_x, DEPTH - 2, port_z], d=BOX['port_d'] + 2, axis='y'))

# ---- The guide's steps ----
box, top_side = ['Left side', 'Right side', 'Bottom', 'Shelf', 'Back'], ['Lid', 'Push pins', 'Lights', 'Screws, lid']
a.step('Glue the box', 'Glue the bottom, the shelf and the back between the sides. Clamp it square: both diagonals have to be the same length.', add=box,
       away={'Left side': (-45, 0, 0), 'Right side': (45, 0, 0), 'Back': (0, 60, 0)}, view=(-34, 26), tools=['Wood glue', '4 clamps'],
       callouts=[dict(part='Shelf', label='Shelf'), dict(part='Bottom', label='Bottom'), dict(part='Back', label='Back')])
a.step('Seal the inside', 'Run a line of glue along every inside corner and let it dry. Air that leaks costs bass and whistles.', only=box, view=(-24, 14),
       tools=['Wood glue'])
if BOX['kind'] == 'ported':
    a.step('Glue in the port', 'Push the tube in from behind until it is flush with the back. Glue it all the way around.', add=['Port tube'], away=(0, 90, 0),
           view=(150, 18), tools=['Construction adhesive'], callouts=[dict(part='Port tube', label='Port tube', detail=f"{BOX['port_length'] * 10:.0f} mm long")])
a.step('Fit the gland and the plate', 'Screw the gland into the shelf. Glue the thin plate between the sides, flush with the back.', add=['Cable gland', 'Port plate'],
       away={'Cable gland': (0, 0, 40), 'Port plate': (0, 40, 0)}, view=(152, 34), tools=['Spanner, 19 mm', 'Wood glue'],
       callouts=[dict(part='Cable gland', label='PG7 gland'), dict(part='Port plate', label='Port plate')])
a.step('Glue on the front', 'Line it up with the sides and the bottom, and clamp it until it is dry. Then sand, and paint or oil the box.', add=['Front'], away=(0, -60, 0),
       view=(-34, 22), tools=['Wood glue', '4 clamps', 'Sandpaper, 120 and 240'])
a.step(**switch_step(at, 'battery' if P.get('power') == 'battery' else 'usb', 'stereo' if P['mode'] == 'stereo' else 'mono'))
a.step('Mount the board', 'Glue two spacers under its far edge. The other two go under its holes. Two small screws hold the board, its ports in the openings.',
       add=['Spacers', 'Zboard_01', 'Screws, board'], hide=['Front'], away={'Spacers': (0, 0, 26), 'Zboard_01': (0, 0, 60), 'Screws, board': (0, 0, 92)},
       arrow=['Screws, board'], view=(-24, 34), focus=['Zboard_01', 'Screws, board', 'Port plate'], tools=['Small screwdriver', 'Super glue'],
       callouts=[dict(part='Screws, board', label='2 × wood screw')])
a.step('Connect the drivers' if len(sides) > 1 else 'Connect the driver', 'Solder a red wire to + and a black one to −, about 40 cm long, and mark which side they are. Lead them up through the gland.',
       add=[*names, *[f'Wires {"AB"[i]}' for i in range(len(sides))]], away={n: (0, -70, 0) for n in names}, clear=['Front'], view=(-38, 20),
       tools=['Soldering iron at 350 °C'], callouts=[dict(part=names[0], label=names[0])])
a.step('Screw in the drivers' if len(sides) > 1 else 'Screw in the driver', 'Put 1 mm foam tape under the rim and loosely fill the box with polyester wadding. Then tighten the screws crosswise.',
       add=['Screws, drivers'], away=(0, -34, 0), view=(-26, 20), tools=['Screwdriver'], callouts=[dict(part='Driver screw 1', label=f'{len(mounts)} × wood screw')])
a.step('Connect the board', 'Pull the wires tight, tighten the gland, and screw them into the green terminals. Tug on each one.', add=['Wires, bay'], focus=['Zboard_01/J3'], zoom=.36,
       hide=['Front'], view=(-24, 48), tools=['Screwdriver, 3 mm flat', 'Wire stripper'],
       callouts=[dict(point=terminal(at, c + s), label=c + s.replace('-', '−'), detail=names[i].split()[0] if len(sides) > 1 and s == '+' else None)
                 for i, c in enumerate('AB'[:len(sides)]) for s in '+-'])
a.step('Close the lid', 'Put the pins and the clear rods into their holes, lower the lid, and screw it on.', add=top_side,
       away={'Lid': (0, 0, 60), 'Push pins': (0, 0, 60), 'Lights': (0, 0, 60), 'Screws, lid': (0, 0, 92)}, arrow=['Screws, lid'], view=(206, 34),
       tools=['Screwdriver'], callouts=[dict(part='Push pins', label='Volume pins'), dict(part='Lid screw 4', label='4 × wood screw')])
a.step('Stick on the feet', 'Then plug it in: the lights come on, and it plays a chime.', add=['Feet'], away=(0, 0, -24), view=(-32, -24), callouts=[dict(part='Foot 1', label='4 feet')])

if __name__ == '__main__':
    out = a.save()
    print(f"{W:.0f} x {DEPTH:.0f} x {H:.0f} mm, {out['air_litres']:.2f} litres of air, {len(a.steps)} steps")
