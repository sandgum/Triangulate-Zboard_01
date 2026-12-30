"""A printed desk speaker around the Zboard_01. Copy it into the project as enclosure.py and change it to suit.

    python enclosure.py            # reads project.json and drivers.json, writes cad/

    front    a solid plate that carries the drivers, printed on its back
    body     one profile pulled along Y, so it prints on its rear wall without supports: the outer shell, the
             air chamber, the bay for the board on top of it, and the columns for the screws
    hatch    the bay's lid and rear wall in one, like a drawer. It carries the board, the push pins and the light
             bar, so that ports, buttons and lights line up. Printed on its top
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = json.load(open(HERE / 'project.json', encoding='utf-8'))
sys.path.insert(0, P['skill'] + '/scripts')
from zcad import *                                                          # noqa: E402

DRIVERS = {d['id']: d for d in json.load(open(HERE / 'drivers.json', encoding='utf-8'))['drivers']}
BOX = P['box']                                                              # what the acoustics ask for
driver = DRIVERS[P['driver']]
k = driver_dims(driver['dims'])
sides = (-1, 1) if P['mode'] == 'stereo' else (0,)
BED = P['printer']['bed'] if P.get('printer') else (1000, 1000, 1000)       # x, y, z
for size, bought in P.get('inserts', {}).items():                           # the inserts and the screws that the shop has
    SCREWS[size] |= bought
STOCKED.update(P.get('screws', {}))

# ---- Sizes. Change these first ----
WALL = P.get('wall', 4.)                # the perimeters make it airtight, so use at least four of them
FRONT = max(12., k['flange'] + SQUEEZED + insert_deep('M3') + 1.7)          # thick enough to hold the inserts, so its back is flat
TAPE = .8                               # 1.5 to 2 mm foam tape, squeezed
RADIUS = 22.
SKIN = 3.                               # the hatch
EDGE = 9.                               # from a driver's frame to the outside
BAY_W, LOW, ROOF = 72., 4., 22.         # the bay: its width, the space under the board, and from the board to the lid
CLEAR = .3                              # around the hatch
EAR, BEHIND = 4.7, CLEAR + 1.2          # its corners for the screws, and how much of the body stands behind its edge

frame = k['frame']
gap = P.get('gap', 8.) if len(sides) > 1 else 0
bw = BAY_W + 2 * WALL                   # the bay with its walls
W = P.get('width') or max(len(sides) * frame + (len(sides) - 1) * gap + 2 * EDGE, bw + 2 * RADIUS + 6)
bay_h = LOW + ROOF
H = P.get('height') or EDGE + frame + 3 + WALL + bay_h + SKIN
top = H - SKIN                          # the lid lies on the bay's walls, flush with the outside
shelf = top - bay_h                     # the bay's floor
middle = max(EDGE + frame / 2, min(H / 2, shelf - WALL - 3 - frame / 2))    # half way up, but under the bay
spots = [(s * (frame + gap) / 2, middle) for s in sides]                    # the drivers' centres, x and z
FACE = FRONT + TAPE                     # where the body starts
post, inset = 9., WALL + 3.3            # columns for the screws, merged with the walls
lift = max(0., RADIUS - inset) * .293    # how far a rounded corner pushes them inwards, to stay as close to the outside
corners = [(sx * (W / 2 - inset - lift), z) for sx in (-1, 1) for z in (inset + lift, H - inset - lift)]
between = Pos(0, inset) * Circle(post / 2 + 1)                              # one more below, if no driver is in its way
if all(between.distance_to(Pos(*s) * driver_outline(k, LOOSE)) > 0 for s in spots):
    corners.append((0, inset))
ears = [(sx * (bw / 2 + 1.5), shelf + bay_h / 2) for sx in (-1, 1)]         # the hatch's screws behind, the front's before


def flat(w, h, r, z0=0.):
    """A rounded rectangle in the front view, its foot at z0. All of them share their corners' centres."""
    return Pos(0, z0 + h / 2) * RectangleRounded(w, h, r)


def pulled(sketch, y0, y1):
    """A front view, pulled from y0 back to y1."""
    return Pos(0, y1, 0) * Rot(90, 0, 0) * extrude(sketch, y1 - y0)


def air_profile():
    air = flat(W - 2 * WALL, H - 2 * WALL, RADIUS - WALL, WALL)
    air -= Pos(0, (shelf - WALL + H) / 2) * Rectangle(bw + 2 * BEHIND, H - shelf + WALL)
    for x, z in corners:
        air -= Pos(x, z) * Circle(post / 2)
    for x, z in ears:
        air -= Pos(x, z) * Circle(EAR + BEHIND)
    return air


port_x, port_z = P.get('port_at', (0, WALL + BOX.get('port_d', 0) / 2 + 10))


def port(depth):
    if BOX['kind'] != 'ported':
        return None
    length = min(BOX['port_length'] * 10, depth - FACE - .6 * BOX['port_d'])
    return tube_port(BOX['port_d'], length, WALL).at(Pos(port_x, depth, port_z) * Rot(0, 0, 180))     # its outside is the back


def chamber(depth):
    """The air itself: the chamber, less what stands in it."""
    room = pulled(air_profile(), FACE, depth - WALL)
    for x, z in spots:
        room += Pos(x, FACE / 2, z) * Rot(90, 0, 0) * Cylinder(k['cutout'] / 2, FACE + .1)
        for _, s, _, _ in driver_solids(k):
            room -= Pos(x, driver_seat(k), z) * s
    p = port(depth)
    return room - p.add - p.cut if p else room


# The board and its wires need 95 mm behind the front. More depth comes from the litres that were asked for.
least = FACE + max(95 + SKIN, k['depth'] + 25)
most = FACE + BED[2] - 2                 # the body stands on its rear wall
if max(W, H) + 4 > max(BED[:2]) or min(W, H) + 4 > min(BED[:2]):
    sys.exit(f'The front is {W:.0f} x {H:.0f} mm, too big for a bed of {BED[0]:.0f} x {BED[1]:.0f}. Take smaller drivers or one in place of two, or split the '
             'parts with tongue_joint().')
if litres(chamber(most)) < BOX['net']:
    sys.exit(f"{BOX['net']:.2f} litres need a deeper body than this printer can print. The most that fits is {litres(chamber(most)):.2f}. "
             'Give project.json a bigger width or height, ask for less air, or split the body.')
DEPTH = least if litres(chamber(least)) >= BOX['net'] else solve(lambda d: litres(chamber(d)), BOX['net'], least, most)
DEPTH = round(DEPTH * 2) / 2

# ---- Body ----
body = pulled(flat(W, H, RADIUS), FACE, DEPTH) - pulled(air_profile(), FACE - 1, DEPTH - WALL)
body -= block(-BAY_W / 2, FACE - 1, shelf, BAY_W / 2, DEPTH + 1, top + 1)                       # the bay
body -= block(-bw / 2 - CLEAR, FACE - 1, top, bw / 2 + CLEAR, DEPTH + 1, H + 1)                 # room for the lid
back = Pos(0, (shelf - WALL / 2 + H) / 2) * Rectangle(bw, H - shelf + WALL / 2)                 # and for its rear wall
wide = Pos(0, (shelf - WALL / 2 + H) / 2) * Rectangle(bw + 2 * CLEAR, H - shelf + WALL / 2 + 2 * CLEAR)
for x, z in ears:
    back, wide = back + Pos(x, z) * Circle(EAR), wide + Pos(x, z) * Circle(EAR + CLEAR)
body -= pulled(wide, DEPTH - SKIN, DEPTH + 1)
vent = port(DEPTH)
if vent:
    body = body + vent.add - vent.cut
to_front = [Pos(x, FACE, z) * Rot(90, 0, 0) for x, z in corners + ears]     # their z comes out of the body's face
to_back = [Pos(x, DEPTH - SKIN, z) * Rot(-90, 0, 0) for x, z in ears]
for way in to_front + to_back:
    body -= way * insert_hole('M3')
gland_at = Pos(-22, FACE + 14, shelf)                                       # by the board's speaker terminals, away from the antenna
body -= gland_at * gland_hole('PG7', 3 * WALL).cut

# ---- Front ----
front = pulled(flat(W, H, RADIUS), 0, FRONT)
front = chamfer(front.faces().sort_by(Axis.Y)[0].outer_wire().edges(), 1.6)
mounts = [driver_mount(k, FRONT).at(Pos(x, 0, z)) for x, z in spots]
for m in mounts:
    front = (front + m.add if m.add else front) - m.cut
SINK, front_screw = sunk_screw('M3', FACE, insert_deep('M3'))               # how deep the heads sit, and the length
for x, z in corners + ears:
    front -= Pos(x, 0, z) * Rot(90, 0, 0) * screw_hole('M3', FRONT + 1, sink=SINK)

# ---- Hatch, made around the board ----
at = Pos(BOARD['pcb']['size'][0] / 2, DEPTH - SKIN - .4, shelf + LOW) * Rot(0, 0, 180)
lid = block(-bw / 2, FRONT + CLEAR, top, bw / 2, DEPTH, H)
hatch = lid + pulled(back - Pos(0, H) * Rectangle(400, .01), DEPTH - SKIN, DEPTH)
hook = (BAY_W / 2 - 6, FRONT - 3.5, top - 3)                                # a tongue that slips behind the front
hatch += block(-hook[0], hook[1], hook[2], hook[0], FACE + 9, top + .01)
front -= block(-hook[0] - CLEAR, hook[1] - CLEAR, hook[2] - CLEAR, hook[0] + CLEAR, FRONT + 1, top + CLEAR)
posts, rib = board_posts(top=ROOF, fix=P.get('board_fix', 'insert')), board_rests(top=ROOF)     # 'self': screws straight into the plastic
pins, light = plungers(ROOF, SKIN), light_bar(ROOF, SKIN)
ports = port_openings(P.get('ports', ['J2', 'J6', 'J1']), inner=-.4, outer=-.4 - SKIN)
hatch = hatch + at * posts.add + at * rib.add + at * pins.add
for f in (posts, pins, light, ports):
    hatch -= at * f.cut
ticks = [at * Pos(6.7 + 4 * i, 37, ROOF - 1) * extrude(SlotOverall(12, 2, rotation=90), SKIN + 2) for i in range(14)]
hatch -= fuse(*ticks)                                                       # warm air rises out over the amplifier
for way in to_back:
    hatch -= way * Pos(0, 0, SKIN) * screw_hole('M3', SKIN + 1)

# ---- Everything together ----
a = Assembly(P['name'], HERE / 'cad')
look = P.get('colors', {})
main, accent = look.get('body', '#26282C'), look.get('front', '#3A3D43')
mat = P.get('material', 'petg')
stand = Rot(-90, 0, 0)                                                      # rear side down
a.add('Body', body, 'printed', main, rough=.7, lay=stand, material=mat)
a.add('Front', front, 'printed', accent, rough=.7, lay=stand, material=mat)
a.add('Hatch', hatch, 'printed', main, rough=.7, lay=Rot(180, 0, 0), material=mat)
for (n, s), ref in zip(pins.fit, ('SW3', 'SW4')):
    a.add({'SW3': 'Volume up pin', 'SW4': 'Volume down pin'}[ref], at * s, 'printed', '#C9CBCF', material=mat, group='Push pins')
a.add('Light bar', at * light.fit[0][1], 'printed', '#F4F6F8', alpha=.75, rough=.3, lay=Rot(90, 0, 0), material=mat + ', clear')
a.board(at, 'battery' if P.get('power') == 'battery' else 'usb', 'stereo' if P['mode'] == 'stereo' else 'mono')
BRASS, BLACK = dict(color='#C9A24B', metal=.9, rough=.35), dict(color='#1B1C1E', metal=.6, rough=.4)
for i, way in enumerate(to_front):
    a.add(f'Insert, front {i + 1}', way * insert('M3'), group='Inserts, front', label='M3 insert', bom='insert-m3', **BRASS)
    x, z = (corners + ears)[i]
    a.add(f'Screw, front {i + 1}', Pos(x, SINK, z) * Rot(90, 0, 0) * screw('M3', front_screw), group='Screws, front',
          label=f'M3 × {front_screw}', bom=f'screw-m3x{front_screw}', **BLACK)
hatch_screw = screw_length('M3', SKIN, insert_deep('M3'))
for i, way in enumerate(to_back):
    a.add(f'Insert, hatch {i + 1}', way * insert('M3'), group='Inserts, back', label='M3 insert', bom='insert-m3', **BRASS)
    a.add(f'Screw, hatch {i + 1}', way * Pos(0, 0, SKIN) * screw('M3', hatch_screw), group='Screws, back',
          label=f'M3 × {hatch_screw}', bom=f'screw-m3x{hatch_screw}', **BLACK)
for i, (n, s) in enumerate(posts.fit):
    brass = 'insert' in n
    a.add(f"{n}, board {i * len(BOARD['holes']) // len(posts.fit) + 1}", at * s, group='Inserts, board' if brass else 'Screws, board', label=n,
          bom='insert-m2.5' if brass else screw_id(n), self_tapping=P.get('board_fix') == 'self', **(BRASS if brass else BLACK))
for i, (x, z) in enumerate(spots):
    name = {-1: 'Left driver', 1: 'Right driver', 0: 'Driver'}[sides[i]]
    a.add_driver(name, Pos(x, driver_seat(k), z), k, bom=driver['id'])
    for j, (n, s) in enumerate(mounts[i].fit):
        brass = 'insert' in n
        a.add(f'{n} {i + 1}.{j // 2 + 1}', s, group='Inserts, drivers' if brass else f'Screws, {name.lower()}', label=n,
               bom='insert-m3' if brass else screw_id(n), **(BRASS if brass else BLACK))
a.add('Cable gland', gland_at * gland('PG7', WALL), color='#1B1C1E', rough=.5, bom='gland-pg7')
tape = pulled(flat(W - 1, H - 1, RADIUS - .5, .5) - air_profile() - Pos(0, (shelf + H) / 2) * Rectangle(BAY_W, H - shelf + .1)
              - Pos(0, (top + H) / 2 + .5) * Rectangle(bw + 1, H - top + 1), FRONT, FACE)
for x, z in corners + ears:
    tape -= Pos(x, FACE, z) * Rot(90, 0, 0) * Cylinder(2.6, 10)
a.add('Foam tape', tape, color='#5A5D63', rough=1., bom='foam-tape')
for i, (x, y) in enumerate(((-1, 0), (1, 0), (-1, 1), (1, 1))):
    a.add(f'Foot {i + 1}', foot(x * (W / 2 - RADIUS - 8), FACE + 10 if not y else DEPTH - 14), color='#141517', rough=.9, group='Feet', label='Foot', bom='feet')

# The wires: from each driver through the gland to the board's terminals. A is left or the only one, B is right.
poles = {p['net']: p['x'] for p in BOARD['ports']['J3']['poles']}
gx, gy = gland_at.position.X, gland_at.position.Y
for i, (x, z) in enumerate(spots):
    letter = 'AB'[i]
    for sign, color, dx in (('+', '#C0392B', 1.3), ('-', '#1B1C1E', -1.3)):
        end = moved(at, poles[letter + sign], BOARD['ports']['J3']['face_y'] + .5, 6)
        tab = Vector(x + (10 if sign == '+' else -10), k['depth'] * .62, z + k['cutout'] * .36)
        low = Vector(gx + dx, gy + (1.4 if i else -1.4), shelf - WALL - 9)
        a.add(f'Wire {letter}{sign} to the gland', cable([tab, Vector((tab.X + low.X) / 2, k['depth'] + 16, shelf - 30), low]), color=color,
              rough=.6, group=f'Wires {letter}', label='Speaker wire', bom='speaker-wire')
        a.add(f'Wire {letter}{sign} to the board', cable([low, Vector(low.X, low.Y, shelf + 14), Vector(end.X, end.Y - 11, end.Z + 4), end]),
              color=color, rough=.6, group='Wires, bay', label='Speaker wire', bom='speaker-wire')

room = chamber(DEPTH)
a.extra |= dict(air_litres=round(litres(room), 3), size=[round(x, 1) for x in (W, DEPTH, H)],
                inside=[0., (FACE + DEPTH) / 2, shelf - WALL - 6], seal=['Body', 'Front', 'Foam tape', 'Cable gland'],
                openings=[dict(name='cable', at=[gx, gy, shelf + 4], d=GLANDS['PG7']['cable'][1] + 1, axis='z')])
if vent:                                # what the port does depends on what fitted
    a.extra['port_length_cm'] = round(min(BOX['port_length'] * 10, DEPTH - FACE - .6 * BOX['port_d']) / 10, 2)
    a.extra['openings'].append(dict(name='port', at=[port_x, DEPTH - 2, port_z], d=BOX['port_d'] + 14, axis='y'))

# ---- The guide's steps ----
def driver_for(size):
    """The tool for the screws that were bought: hex, or "head": "phillips" in project.json."""
    return {'phillips': {'M2.5': 'Screwdriver, PH1', 'M3': 'Screwdriver, PH1'}}.get(P.get('head'), {'M2.5': 'Hex key, 1.5 mm', 'M3': 'Hex key, 2 mm'})[size]


drivers = [{-1: 'Left driver', 1: 'Right driver', 0: 'Driver'}[s] for s in sides]
driver_screws = [f'Screws, {n.lower()}' for n in drivers]
small = ['Inserts, board'] if any('insert' in n for n, _ in posts.fit) else []
top_side = ['Hatch', 'Push pins', 'Light bar', *small, 'Screws, board', 'Zboard_01']
under = dict(view=(-28, 38), pose=(180, 0, 0))                              # the hatch on its top, seen from its underside
a.step('Press in the inserts', 'Set each insert on its hole and push it in slowly with a hot iron until it is flush. Let it cool before you go on.',
       add=['Inserts, front', 'Inserts, back'], only=['Body'], view=(-32, 26), tools=['Soldering iron at about 220 °C'],
       away={'Inserts, front': (0, -26, 0), 'Inserts, back': (0, 26, 0)},
       callouts=[dict(part='Insert, front 1', label=f'{len(to_front)} in front'), dict(part='Insert, hatch 2', label='2 at the back')])
a.step('Inserts for the drivers', 'The same on the front, inside the round recesses.', add=['Inserts, drivers'], only=['Front'],
       view=(-24, 22), away=(0, -24, 0), tools=['Soldering iron at about 220 °C'],
       callouts=[dict(part='M3 insert 1.1', label=f"{k['screws'] * len(sides)} × M3 insert")])
if small:
    a.step('Inserts for the board', 'Lay the hatch on its top. Press the two small inserts into the posts.', add=small, only=['Hatch'],
           away=(0, 0, -14), tools=['Soldering iron at about 220 °C'], callouts=[dict(part='M2.5 insert, board 1', label='2 × M2.5 insert')], **under)
a.step('Buttons and lights', 'Drop the two pins into their sleeves. Press the clear bar into its slot, and fix it with two small drops of glue.',
       add=['Push pins', 'Light bar'], only=['Hatch', *small], away={'Push pins': (0, 0, -22), 'Light bar': (0, 0, -44)}, tools=['Super glue'],
       focus=['Push pins', 'Light bar'], zoom=.46,
       callouts=[dict(part='Push pins', label='Push pins'), dict(part='Light bar', label='Light bar', detail='Clear')], **under)
a.step(**switch_step(at, 'battery' if P.get('power') == 'battery' else 'usb', 'stereo' if P['mode'] == 'stereo' else 'mono'))
a.step('Mount the board', 'Lay the board on its posts, its ports in the openings, and put in the two screws. Both pins should still click.',
       add=['Zboard_01', 'Screws, board'], only=['Hatch', 'Push pins', 'Light bar', *small], tools=[driver_for('M2.5')],
       away={'Zboard_01': (0, 0, -30), 'Screws, board': (0, 0, -52)}, callouts=[dict(part='Screws, board', label=f"2 × {posts.fit[1][0].replace(' screw', '')}")],
       **under)
a.step('Fit the cable gland', 'Put it through the floor of the bay and tighten the nut from inside the box. It keeps the box airtight around the wires.',
       add=['Cable gland'], only=['Body', 'Inserts, front', 'Inserts, back'], away=(0, 0, 38), view=(-40, 42), tools=['Spanner, 19 mm'],
       callouts=[dict(part='Cable gland', label='PG7 gland')])
a.step('Seal the front edge', 'Stick foam tape all the way around the edge and the bay, with no gaps, and trim what sticks out. Then '
       f"line the walls inside with {P.get('filling', 'polyester wadding')}.",
       add=['Foam tape'], only=['Body', 'Inserts, front', 'Inserts, back', 'Cable gland'], away=(0, -30, 0), arrow=[], view=(-34, 22),
       callouts=[dict(part='Foam tape', label='Foam tape', detail=f"{P.get('tape', 1.5):g} mm, soft")])
a.step('Connect the drivers' if len(sides) > 1 else 'Connect the driver',
       'Put foam tape under the rim, with no gap. Solder a red wire to + and a black one to −, about 40 cm long, and mark which side they are.',
       add=drivers + [f'Wires {"AB"[i]}' for i in range(len(sides))], hide=['Body', *top_side, 'Screws, back', 'Inserts, back'],
       only=['Front', 'Inserts, drivers'], away={n: (0, -45, 0) for n in drivers}, arrow=drivers, view=(148, 24), tools=['Soldering iron at 350 °C'],
       callouts=[dict(part=drivers[-1], label=drivers[-1])])
a.step('Screw in the drivers' if len(sides) > 1 else 'Screw in the driver', 'Tighten them a little at a time, crosswise, until the rim sits flat.',
       add=driver_screws, only=['Front', 'Inserts, drivers', *drivers], away=(0, -34, 0), view=(-26, 20), tools=[driver_for('M3')],
       callouts=[dict(part=driver_screws[0], label=f"{k['screws'] * len(sides)} × {mounts[0].fit[1][0].replace(' screw', '')}")])
a.step('Close the front', 'Feed the wires up through the gland and close it around them. Press the front onto the tape and put in all the screws.',
       add=['Front', 'Inserts, drivers', *drivers, *driver_screws, 'Screws, front'], hide=[*top_side, 'Screws, back'],
       away={**{n: (0, -48, 0) for n in ['Front', 'Inserts, drivers', *drivers, *driver_screws]}, 'Screws, front': (0, -84, 0)},
       arrow=['Screws, front'], view=(-36, 24), tools=[driver_for('M3')], callouts=[dict(part='Screw, front 1', label=f'{len(to_front)} × M3 × {front_screw}')])
a.step('Connect the board', 'Pull the wires tight, tighten the gland, and screw them into the green terminals. Tug on each one.',
       add=['Wires, bay'], hide=['Hatch', 'Push pins', 'Light bar', *small, 'Screws, board', 'Screws, back'], focus=['Zboard_01/J3'], zoom=.36,
       view=(-24, 48), tools=['Screwdriver, 3 mm flat', 'Wire stripper'],
       callouts=[dict(point=terminal(at, c + s), label=c + s.replace('-', '−'), detail=drivers[i].split()[0] if len(sides) > 1 and s == '+' else None)
                 for i, c in enumerate('AB'[:len(sides)]) for s in '+-'])
a.step('Close the hatch', 'Slip its front edge under the front, lower it, and put in the two screws from behind.',
       add=[*top_side, 'Screws, back'], away={**{n: (0, 6, 46) for n in top_side}, 'Screws, back': (0, 34, 0)}, arrow=['Hatch', 'Screws, back'],
       view=(214, 30), tools=[driver_for('M3')], callouts=[dict(part='Screws, back', label=f'2 × M3 × {hatch_screw}')])
a.step('Stick on the feet', 'Clean the bottom first. Then plug it in: the lights come on, and it plays a chime.', add=['Feet'], away=(0, 0, -24),
       view=(-32, -24), callouts=[dict(part='Foot 1', label='4 feet')])

if __name__ == '__main__':
    a.test_piece(('Body', a.around('Insert, front 1', by=6)), ('Front', a.around('M3 insert 1.1', by=13)),
                 ('Hatch', a.around('Push pins', 'Light bar', by=4)), 'Volume up pin', 'Volume down pin', 'Light bar')
    out = a.save()
    print(f"{W:.0f} x {DEPTH:.0f} x {H:.0f} mm, {out['air_litres']:.2f} litres of air, {len(a.steps)} steps")
