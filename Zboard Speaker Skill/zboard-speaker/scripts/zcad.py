"""Enclosure parts for the Zboard_01, on top of build123d.

    from zcad import *

Speaker frame: millimetres, X right, Z up, the front faces -Y. Board frame: see references/board.md.
Every feature for the board is made in the board's frame. Move it with the same Location as the board:

    at = Pos(40, 95, 210) * Rot(0, 0, 180)      # the ports to the back, the parts up
    posts = board_posts(top=22)
    cap = cap + at * posts.add - at * posts.cut

    python zcad.py step board.step              # the board as simple solids
"""
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import caches                                           # before build123d
import numpy as np
import zmesh
from build123d import *
from build123d import Compound, Location, Part, Plane, Pos, Rot, Shape, Solid, Vector

ASSETS = Path(__file__).resolve().parent.parent / 'assets'
BOARD = json.load(open(ASSETS / 'board.json', encoding='utf-8'))
PCB = BOARD['pcb']['size'][2]
FAR = 400.

# Gap on each side between two parts, for a tuned FDM printer. Print a test piece before the big parts.
PRESS, SNUG, SLIDE, LOOSE = .05, .15, .25, .4
SQUEEZED = .6           # what is left of 1 mm foam tape under a driver's rim

# Millimetres. Holes for screws are ISO 273 medium. Heads: `head` is a pan or button head, `flat` a countersunk one.
# `insert` is the usual hole for a heat-set insert, `od` and `long` its size: they differ from shop to shop,
# so put the numbers of the insert that is really bought here before printing. `pilot` is for screws cut straight
# into plastic.
SCREWS = {
    'M2': dict(d=2., hole=2.4, head=4.0, head_h=1.6, flat=4.0, insert=3.2, od=3.6, long=3.0, pilot=1.7),
    'M2.5': dict(d=2.5, hole=2.9, head=5.0, head_h=2.0, flat=5.0, insert=3.8, od=4.2, long=4.0, pilot=2.1),
    'M3': dict(d=3., hole=3.4, head=5.7, head_h=2.4, flat=6.5, insert=4.0, od=4.6, long=5.7, pilot=2.5),
    'M4': dict(d=4., hole=4.5, head=7.6, head_h=3.1, flat=8.6, insert=5.6, od=6.3, long=8.1, pilot=3.4),
}
LENGTHS = (4, 5, 6, 8, 10, 12, 14, 16, 20, 25, 30, 35, 40)
STOCKED = {}            # the lengths that the shop has, by size, such as {'M3': [8, 16]}. Without it: the usual ones
TIP = 1.5               # under an insert, for the melted plastic and the screw's tip. SCREWS[size]['tip'] overrides it
# Cable glands: the hole, and the cable that they close on.
GLANDS = {'PG7': dict(hole=12.5, cable=(3, 6.5), nut=19), 'PG9': dict(hole=15.2, cable=(4, 8), nut=22)}


@dataclass
class Feature:
    """Something to add to a part, something to take out of it, and what gets fitted there."""
    add: Shape = None
    cut: Shape = None
    fit: list = field(default_factory=list)     # (name, solid) in the same frame

    def at(self, where):
        return Feature(where * self.add if self.add else None, where * self.cut if self.cut else None,
                       [(n, where * s) for n, s in self.fit])


def fuse(*shapes):
    shapes = [s for s in shapes if s is not None]
    return shapes[0].fuse(*shapes[1:]) if len(shapes) > 1 else shapes[0]


def block(x0, y0, z0, x1, y1, z1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def rod(x, y, z0, z1, d, d1=None):
    """An upright cylinder, or a cone that ends at `d1`."""
    h = z1 - z0
    return Pos(x, y, (z0 + z1) / 2) * (Cylinder(d / 2, h) if d1 in (None, d) else Cone(d / 2, d1 / 2, h))


def slab(w, d, h, r, z=0):
    """A rounded rectangle standing on z, centred on x and y."""
    r = min(r, w / 2 - .01, d / 2 - .01)
    return Pos(0, 0, z) * extrude(RectangleRounded(w, d, r) if r > .05 else Rectangle(w, d), h)


def capsule(w, h, y0, y1, x=0, z=0):
    """A slot with round ends through a wall that faces y."""
    r = min(w, h) / 2 - .01
    return Pos(x, y1, z) * Rot(90, 0, 0) * extrude(RectangleRounded(w, h, r), y1 - y0)


def litres(shape):
    return shape.volume / 1e6


def solve(f, want, lo, hi, steps=24):
    """The x between lo and hi where a rising f(x) reaches `want`."""
    if not f(lo) <= want <= f(hi):
        raise ValueError(f'{want:.3g} is out of reach: {f(lo):.3g} at {lo:g}, {f(hi):.3g} at {hi:g}')
    for _ in range(steps):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < want else (lo, mid)
        if hi - lo < .02:
            break
    return (lo + hi) / 2


# ---- The board -------------------------------------------------------------------------------------------------

def board_solid():
    """The Zboard_01 as simple solids, for fits and clearances."""
    w, d, t = BOARD['pcb']['size']
    pcb = Pos(w / 2, d / 2, 0) * slab(w, d, t, BOARD['pcb']['corner_radius'])
    n = BOARD['pcb']['notch']
    pcb -= block(n['x'][0], -1, -1, n['x'][1], n['depth'], t + 1)
    for h in BOARD['holes']:
        pcb -= rod(h['x'], h['y'], -1, t + 1, h['d'])
    pcb.label = 'PCB'
    out = [pcb]
    for ref, p in BOARD['parts'].items():
        x0, y0, _, x1, y1, z1 = p['box']
        body = block(x0, y0, t, x1, y1, z1)
        if ref == 'J1':
            body = block(x0, 0, t, x1, y1, z1) + Pos(18.6, -1.15, 4.1) * Rot(90, 0, 0) * Cylinder(3, 2.3)
        if ref in ('SW2', 'SW3', 'SW4'):
            b = BOARD['buttons'][ref]
            body = block(b['x'] - 3, b['y'] - 3, t, b['x'] + 3, b['y'] + 3, 5) + rod(b['x'], b['y'], 5, b['top_z'], b['cap_d'])
        body.label = ref
        out.append(body)
    for ref, (x0, y0, x1, y1) in BOARD['leads'].items():
        pins = block(x0, y0, -BOARD['leads_below'], x1, y1, 0)
        pins.label = ref + ' leads'
        out.append(pins)
    whole = Compound(children=out)
    whole.label = 'Zboard_01'
    return whole


def board_keepouts(names=('antenna', 'J3_wires', 'J8_wires', 'D8_tab')):
    """Space that has to stay empty around the board. For J3 and J8 it is where the wires bend."""
    return {n: block(*BOARD['keepouts'][n]['box']) for n in names}


def screw(size, length, head='pan'):
    """A screw that points down from z = 0, its head above. Countersunk ones have the head below."""
    s = SCREWS[size]
    if head == 'flat':
        k = (s['flat'] - s['d']) / 2
        return rod(0, 0, -length, -k, s['d']) + rod(0, 0, -k, 0, s['d'], s['flat'])
    top = rod(0, 0, 0, s['head_h'], s['head'])
    return rod(0, 0, -length, 0, s['d']) + top - Pos(0, 0, s['head_h']) * Cylinder(s['d'] * .5, s['head_h'])


def screw_hole(size, length, head='pan', sink=0):
    """What to cut for that screw. `sink` puts a pan head that deep into the surface."""
    s = SCREWS[size]
    hole = rod(0, 0, -length, .01, s['hole'])
    if head == 'flat':
        k = (s['flat'] - s['hole']) / 2 + .1
        return hole + rod(0, 0, -k, .01, s['hole'], s['flat'] + .2)
    return hole + rod(0, 0, -sink, .01, s['head'] + .6) if sink else hole


def insert(size):
    """A heat-set insert, its open end at z = 0 and the rest below."""
    s = SCREWS[size]
    return rod(0, 0, -s['long'], 0, s['od'] - .1) - rod(0, 0, -s['long'] - 1, 1, s['d'])


def insert_deep(size):
    """How deep the hole for an insert is: as deep as a screw may reach."""
    return SCREWS[size]['long'] + SCREWS[size].get('tip', TIP)


def insert_hole(size):
    """The hole for it, with a small lead-in."""
    s = SCREWS[size]
    return rod(0, 0, -insert_deep(size), .01, s['insert']) + rod(0, 0, -.6, .01, s['insert'], s['insert'] + 1)


def screw_length(size, through, deep):
    """The longest screw to be had that goes through `through` mm and stays inside a hole `deep` mm deep."""
    have = STOCKED.get(size, LENGTHS)
    fits = [x for x in have if through + SCREWS[size]['d'] <= x <= through + deep - .3]
    if not fits:
        raise ValueError(f"No {size} screw of {', '.join(f'{x:g}' for x in have)} mm goes through {through:.1f} mm into a hole of {deep:.1f} mm. "
                         f"It takes {through + SCREWS[size]['d']:.1f} to {through + deep - .3:.1f} mm: get that length, or make the hole deeper")
    return max(fits)


def sunk_screw(size, thick, deep, sinks=(4, 3.4, 2.8, 5, 6, 7)):
    """How deep to sink the head into a plate `thick` mm thick, and which screw then fits a hole `deep` mm deep behind it."""
    for sink in sinks:
        try:
            return sink, screw_length(size, thick - sink, deep)
        except ValueError as e:
            why = e
    raise why


def screw_id(name):
    """'M3 × 8 screw' as an id for the BoM: 'screw-m3x8'."""
    return 'screw-' + name.split(' screw')[0].replace(' ', '').replace('×', 'x').lower()


def board_posts(top=None, floor=None, size='M2.5', fix='insert'):
    """Two posts for the board's two holes: up from `floor` to its underside, or down from `top` to its upper side.

    Hanging from above keeps the ports, the buttons and the lights in one printed part, which lines them up.
    fix: 'insert', 'self' for a screw straight into the plastic, or 'through'.
    """
    s = SCREWS[size]
    need = insert_deep(size) if fix == 'insert' else 8
    add, cut, fit = [], [], []
    for h in BOARD['holes']:
        if top is not None:
            # Slim at the board, because small parts sit 3.3 mm from the hole's centre.
            post = rod(h['x'], h['y'], PCB, 3.0, 6.0) + rod(h['x'], h['y'], 3.0, 4.2, 6.0, 7.8) + rod(h['x'], h['y'], 4.2, top, 7.8)
            way = Pos(h['x'], h['y'], PCB) * Rot(180, 0, 0)
            head = Pos(h['x'], h['y'], 0) * Rot(180, 0, 0)
        else:
            post = rod(h['x'], h['y'], floor, floor + 1.5, 10.6, 7.6) + rod(h['x'], h['y'], floor, 0, 7.6)
            way, head = Pos(h['x'], h['y'], 0), Pos(h['x'], h['y'], PCB)
        add.append(post)
        # The post is only 6 mm thick at its tip, so the insert starts where it is wider.
        down = 1.6 if top is not None and fix == 'insert' else 0
        length = screw_length(size, PCB, need + down)
        if fix == 'insert':
            hole = insert_hole(size)
            cut.append(way * (Pos(0, 0, -down) * hole + rod(0, 0, -down - .1, .01, s['hole'])))
            fit.append((f'{size} insert', way * Pos(0, 0, -down) * insert(size)))
        else:
            cut.append(way * rod(0, 0, -need, .01, s['pilot'] if fix == 'self' else s['hole']))
        fit.append((f'{size} × {length} screw', head * screw(size, length)))
    return Feature(fuse(*add), fuse(*cut), fit)


def board_rests(top=None, floor=None):
    """Holds the board's far edge, which has no screws: a rib from above, or two rests from below with a stop."""
    y0, y1 = BOARD['rest_y']
    if top is not None:
        x = BOARD['rests'][0]['x']
        # 0.2 mm above the board. It sits between the ESP32 module and the battery terminals.
        return Feature(block(x - .8, y0 + .6, PCB + .2, x + .8, y1, top) + block(x - .8, y1 - .01, PCB + .2, x + .8, y1 + 6, top))
    a = block(24.4, y0, floor, 27.2, y1 + 2.4, 0) + block(24.4, y1 + SLIDE, floor, 27.2, y1 + 2.4, PCB + 1.4)
    b = block(57, y0, floor, 63, y1 + 2.4, 0) + block(57, y1 + SLIDE, floor, 63, y1 + 2.4, PCB)
    return Feature(a + b)


def port_openings(refs, inner=-.4, outer=-3.4):
    """Openings in the wall in front of the ports. `inner` and `outer` are the wall's faces, in the board's y.

    Cables have to reach into the board's edge, so the plug's body goes through the wall. J1's nose sits in it.
    """
    cuts = []
    for ref in refs:
        p = BOARD['ports'][ref]
        w, h = p['plug_body']
        if ref == 'J1':
            cuts.append(Pos(p['x'], (inner + outer) / 2, p['z']) * Rot(90, 0, 0) * Cylinder(p['nose_d'] / 2 + .4, inner - outer + 1))
            if outer < p['face_y']:
                cuts.append(Pos(p['x'], (outer + p['face_y']) / 2 - .5, p['z']) * Rot(90, 0, 0) * Cylinder(w / 2, p['face_y'] - outer + 1))
        else:
            cuts.append(capsule(w + .4, h, outer - 1, inner + 1, p['x'], p['z']))
            # The opening's outer edge is broken, so that a plug finds its way in.
            wide = Pos(p['x'], outer + .8, p['z']) * Rot(90, 0, 0)
            cuts.append(wide * loft([Pos(0, 0, 0) * RectangleRounded(w + .4, h, h / 2 - .01), Pos(0, 0, .81) * RectangleRounded(w + 1.4, h + 1, h / 2 + .49)]))
    return Feature(cut=fuse(*cuts))


def plungers(roof, skin, refs=('SW3', 'SW4'), proud=1.):
    """Push pins from the panel above down to the board's buttons, in sleeves that hang from it.

    `roof` is the panel's inner face, `skin` its thickness. The pins go in from inside. Their collars keep them there.
    """
    add, cut, fit = [], [], []
    for ref in refs:
        b = BOARD['buttons'][ref]
        x, y, tip = b['x'], b['y'], b['top_z'] + .15
        collar = tip + 1.6
        sleeve = collar + .5
        if roof - sleeve > 1:
            add.append(rod(x, y, sleeve, roof, 8.4))
        cut.append(rod(x, y, sleeve - 1 if roof - sleeve > 1 else roof - 1, roof + skin + 1, 5 + 2 * SLIDE))
        end = roof + skin + proud
        pin = rod(x, y, tip, collar, 7.2) + rod(x, y, collar - .01, end, 5)
        pin = fillet(pin.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[-1], min(.8, max(.2, proud * .8)))
        fit.append((f'{ref} plunger', pin))
    return Feature(fuse(*add) if add else None, fuse(*cut), fit)


def light_bar(roof, skin):
    """A clear bar over the four LEDs, with a finger for each so that their colours stay apart. Glue it in."""
    xs, y = BOARD['leds']['x'], BOARD['leds']['y']
    x0, x1, z0, z1 = xs[0] - 1.9, xs[-1] + 1.9, BOARD['leds']['top_z'] + .6, roof + skin
    bar = block(x0, y - 1.2, z0, x1, y + 1.2, z1) + block(x0 - 1, y - 1.2, roof - 1.2, x1 + 1, y + 1.2, roof)
    for a, b in zip(xs, xs[1:]):
        bar -= block((a + b) / 2 - .5, y - 2, z0 - 1, (a + b) / 2 + .5, y + 2, roof - 1.6)
    hole = block(x0 - SNUG, y - 1.2 - SNUG, roof - .01, x1 + SNUG, y + 1.2 + SNUG, z1 + 1)
    return Feature(cut=hole, fit=[('LED light bar', bar)])


def vent_slots(w, h, y0, y1, x=0, z=0, slot=2., gap=2.6):
    """Upright slots through a wall that faces y, centred on x and z."""
    n = int((w + gap) // (slot + gap))
    first = x - (n - 1) * (slot + gap) / 2
    return Feature(cut=fuse(*[capsule(slot, h, y0, y1, first + i * (slot + gap), z) for i in range(n)]))


def gland_hole(kind='PG7', depth=20):
    """A cable gland closes airtight around a cable, so it takes the speaker wires out of the box."""
    return Feature(cut=Cylinder(GLANDS[kind]['hole'] / 2, depth))


def gland(kind='PG7', wall=4):
    """That gland, through a wall whose outer face is at z = 0. The nut is on the far side."""
    g = GLANDS[kind]
    r = g['nut'] / 2
    body = extrude(RegularPolygon(r, 6), 5) + rod(0, 0, 5, 12, g['nut'] * .8, g['nut'] * .55) + rod(0, 0, -wall - 7, 0, g['hole'] - .3)
    nut = Pos(0, 0, -wall - 5) * extrude(RegularPolygon(r, 6), 5)
    return body + nut - rod(0, 0, -wall - 8, 13, g['cable'][1] - 1)


# ---- Drivers, ports and joints ---------------------------------------------------------------------------------

def driver_solids(dims):
    """A driver from its drawing, facing -Y, its flange's back at y = 0 and its gasket behind that. Returns (name, solid,
    colour, metal).

    dims: frame, cutout, basket, depth, flange (thickness), magnet_d, magnet_h, screw_circle, screws, screw_d, and
    square: true with its diagonal, or ears: the size across them. Missing ones get a usual value.
    """
    k = driver_dims(dims)
    r, c, f, d = k['frame'] / 2, k['basket'] / 2, k['flange'], k['depth']
    cone_r = c - .16 * c
    turn = Rot(90, 0, 0)                        # the axis becomes -Y, so local z points out of the front
    rim = extrude(driver_outline(k), f)
    m, mh = k['magnet_d'] / 2, k['magnet_h']
    basket = rim + Pos(0, 0, -(d - mh) * .55) * Cone(c * .78, c, (d - mh) * .55, align=(Align.CENTER, Align.CENTER, Align.MIN))
    basket += Pos(0, 0, -(d - mh)) * Cylinder(min(c * .78, m * .9), (d - mh) * .46, align=(Align.CENTER, Align.CENTER, Align.MIN))
    basket -= Pos(0, 0, -(d - mh) * .5) * Cone(c * .7, c - .8, (d - mh) * .5 + .01, align=(Align.CENTER, Align.CENTER, Align.MIN))
    basket -= Cylinder(c - .8, f + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
    for i in range(k['screws']):
        a = math.radians(360 / k['screws'] * (i + .5))
        basket -= rod(k['screw_circle'] / 2 * math.cos(a), k['screw_circle'] / 2 * math.sin(a), -1, f + 1, k['screw_d'])
    magnet = Pos(0, 0, -d) * Cylinder(m, mh, align=(Align.CENTER, Align.CENTER, Align.MIN))
    roll = (c - .8 - cone_r) / 2
    surround = Pos(0, 0, f * .5) * Torus(cone_r + roll, roll) & block(-r, -r, f * .5 - .6, r, r, f + 20)
    deep = min(.42 * cone_r, (d - mh) * .45)
    with BuildPart() as made:
        with BuildSketch(Plane.XZ):
            with BuildLine():
                Polyline((.34 * cone_r, f * .5 - deep), (cone_r, f * .5), (cone_r, f * .5 - 1), (.34 * cone_r, f * .5 - deep - 1), close=True)
            make_face()
        revolve(axis=Axis.Z)
    cap_r = .36 * cone_r
    ball = cap_r * 1.25
    cap = Pos(0, 0, f * .5 - deep - math.sqrt(ball * ball - cap_r * cap_r)) * Sphere(ball) & block(-r, -r, f * .5 - deep - .8, r, r, f + 20)
    seat = Pos(0, 0, -SQUEEZED) * extrude(driver_outline(k), SQUEEZED) - Cylinder(k['cutout'] / 2 + .5, 99)
    for i in range(k['screws']):
        a = math.radians(360 / k['screws'] * (i + .5))
        seat -= rod(k['screw_circle'] / 2 * math.cos(a), k['screw_circle'] / 2 * math.sin(a), -9, 9, k['screw_d'])
    return [(n, turn * s, col, met) for n, s, col, met in (
        ('frame', basket, '#24262A', .3), ('magnet', magnet, '#8D9196', .85), ('surround', surround, '#141517', 0),
        ('cone', made.part, '#2C2E33', .0), ('cap', cap, '#3A3D43', .1), ('gasket', seat, '#5A5D63', 0))]


def driver_dims(dims):
    k = dict(dims)
    k.setdefault('cutout', k['basket'] + 1 if k.get('basket') else k['frame'] * .86)
    k.setdefault('basket', k['cutout'] - 1.4)
    if k['basket'] > k['cutout']:
        raise ValueError(f"The basket is {k['basket']:g} mm wide and doesn't go through a cutout of {k['cutout']:g} mm")
    k.setdefault('flange', 3)
    k.setdefault('magnet_d', k['cutout'] * .6)
    k.setdefault('magnet_h', min(16, k['depth'] * .32))
    k.setdefault('screws', 4)
    k.setdefault('screw_circle', k['frame'] * (1.15 if k.get('square') else .93))
    k.setdefault('screw_d', 3.8)
    k.setdefault('square', False)
    side, root = k['frame'], math.sqrt(2)
    k.setdefault('corner', (side * root - k['diagonal']) / (2 * root - 2) if k.get('diagonal') else .11 * side)
    return k


def driver_outline(dims, grow=0.):
    """The edge of a driver's frame, seen from the front and `grow` mm bigger all round. Its screws sit at 45 degrees."""
    k = driver_dims(dims)
    r = k['frame'] / 2 + grow
    if k['square']:
        return RectangleRounded(2 * r, 2 * r, min(k['corner'] + grow, r - .01))
    edge = Circle(r)
    if k.get('ears'):                                      # round, with an ear for each screw and straight lines to it
        c, e = k['screw_circle'] / 2, (k['ears'] - k['screw_circle']) / 2 + grow
        lean = math.acos(min(1, (r - e) / c))
        for i in range(k['screws']):
            a = math.radians(360 / k['screws'] * (i + .5))
            x, y = c * math.cos(a), c * math.sin(a)
            on = [(math.cos(a + s * lean), math.sin(a + s * lean)) for s in (-1, 1)]
            edge += Pos(x, y) * Circle(e)
            edge += Polygon((0, 0), (r * on[0][0], r * on[0][1]), (x + e * on[0][0], y + e * on[0][1]),
                            (x + e * on[1][0], y + e * on[1][1]), (r * on[1][0], r * on[1][1]), align=None)
    return edge


def driver_seat(dims, flush=True):
    """The y of the driver itself in that front: its rim is flush with the outside, or lies on it."""
    return driver_dims(dims)['flange'] if flush else -SQUEEZED


def driver_mount(dims, wall, size='M3', fix='insert', flush=True):
    """Opening, recess, screw holes and bosses for a driver in a front that spans y = 0 (outside) to y = wall.

    Put the driver itself at y = driver_seat(dims, flush).
    """
    k = driver_dims(dims)
    s = SCREWS[size]
    sink = k['flange'] + SQUEEZED if flush else 0
    into = Rot(-90, 0, 0)                                  # local z points into the box
    cut = into * Cylinder(k['cutout'] / 2 + .5, 80)
    if sink:
        cut += into * Pos(0, 0, -1) * extrude(driver_outline(k, LOOSE), sink + 1)
    deep = {'insert': insert_deep(size), 'self': 10, 'through': wall}[fix]
    add, holes, fit = [], [], []
    length = screw_length(size, k['flange'] + SQUEEZED, deep)
    for i in range(k['screws']):
        a = math.radians(360 / k['screws'] * (i + .5))
        x, z = k['screw_circle'] / 2 * math.cos(a), k['screw_circle'] / 2 * math.sin(a)
        place = Pos(x, sink, z) * Rot(90, 0, 0)            # its z points out of the front
        if fix == 'insert':
            holes.append(place * insert_hole(size))
            fit.append((f'{size} insert', place * insert(size)))
        else:
            holes.append(place * rod(0, 0, -deep, .01, s['pilot'] if fix == 'self' else s['hole']))
        if sink + deep + 1.2 > wall:                       # a boss behind the front, closed so that no air gets through
            add.append(Pos(x, 0, z) * Rot(-90, 0, 0) * rod(0, 0, wall - .01, sink + deep + 1.6, max(s['od'] + 4, 8.5)))
        fit.append((f'{size} × {length} screw', Pos(x, sink - k['flange'] - SQUEEZED, z) * Rot(90, 0, 0) * screw(size, length)))
    back = into * Cylinder(k['cutout'] / 2 + .5, 200)
    return Feature(fuse(*add) - back if add else None, fuse(cut, *holes), fit)


def tube_port(d, length, wall, flare=6., skin=2.4, outside='cone'):
    """A round port from y = 0 (the outside of its wall) into the box, `length` from end to end.

    Both ends are flared, against noise. `outside` is 'cone' for an opening that prints on the bed, or 'round'.
    Give the acoustics `length` and `d`.
    """
    r = d / 2
    flare = min(flare, length / 2 - 1)
    with BuildPart() as made:
        with BuildSketch(Plane.XZ):
            with BuildLine():
                a = Line((0, 0), (r + flare, 0))
                b = Line(a @ 1, (r, flare)) if outside == 'cone' else RadiusArc(a @ 1, (r, flare), flare)
                c = Line(b @ 1, (r, length - flare))
                e = RadiusArc(c @ 1, (r + flare, length), flare)
                Polyline(e @ 1, (0, length), (0, 0))
            make_face()
        revolve(axis=Axis.Z)
    turn = Rot(-90, 0, 0)
    bore = made.part
    # The inner flare is carried by a cone at 45 degrees, so that it prints without supports.
    tube = rod(0, 0, .01, length, d + 2 * skin) + rod(0, 0, length - flare - skin, length, d + 2 * skin, d + 2 * (flare + skin))
    return Feature(turn * (tube - bore), turn * bore)


def tongue_joint(section, depth=5., share=.4, gap=SLIDE):
    """A tongue and its groove along the walls of a part that is cut in two, for prints bigger than the bed.

    `section` is the face where the walls were cut, for example `part.intersect(Plane.XY.offset(80))`.
    Add the tongue to one half and cut the groove from the other. Glue closes it airtight.
    """
    faces = section.faces() if hasattr(section, 'faces') else [section]
    t, g = [], []
    for f in faces:
        ring = f.outer_wire()
        inner = f.inner_wires()
        if not inner:
            raise ValueError('The cut has to go through a closed ring of walls')
        wall = min(ring.distance_to(w) for w in inner)
        edge = wall * (1 - share) / 2
        thin = Face(ring.offset_2d(-edge), [inner[0].offset_2d(edge)])
        wide = Face(ring.offset_2d(-edge + gap), [inner[0].offset_2d(edge - gap)])
        up = f.normal_at()
        t.append(Solid.extrude(thin, up * depth))
        g.append(Solid.extrude(wide, up * (depth + .4)))
    return Feature(fuse(*t), fuse(*g))


def moved(where, x, y, z):
    """A point of the board's frame, seen from the speaker's."""
    return (where * Pos(x, y, z)).position


def terminal(where, pole):
    """The screw of one of the green terminals, 'A+' to 'B-', as a list. For the labels that say where a wire goes."""
    port = BOARD['ports']['J3']
    x = next(p['x'] for p in port['poles'] if p['net'] == pole)
    return list(moved(where, x, port['face_y'] - 4.6, 15.6))


def switch_step(where, power='usb', output='stereo'):
    """The step that sets SW1 and SW5, seen from the board's ports: `asm.step(**switch_step(at, 'usb', 'stereo'))`.
    Both are out of reach once the board is in, and SW5 beats the app when it's moved.
    """
    source = ('right', 'USB') if power == 'usb' else ('left', 'Battery')
    layout = ('right', 'Stereo') if output == 'stereo' else ('left', 'Mono')
    if source[0] == layout[0]:
        text = f'Turn the board so that its ports face you. Push both small switches to the {source[0]}, to {source[1]} and {layout[1]}.'
    else:
        text = (f'Turn the board so that its ports face you. Push the switch that is closer to you to the {source[0]}, to {source[1]}, '
                f'and the other one to the {layout[0]}, to {layout[1]}.')
    d = moved(where, 0, -1, 0) - moved(where, 0, 0, 0)
    turn = math.degrees(math.atan2(d.X, -d.Y))
    name = BOARD['name']
    return dict(title='Set the two switches', text=text, only=[name], view=(turn - 14, 50), focus=[f'{name}/SW1', f'{name}/SW5'], zoom=.3,
                callouts=[dict(part=f'{name}/SW1 lever', label=source[1], detail='SW1', strong=True),
                          dict(part=f'{name}/SW5 lever', label=layout[1], detail='SW5', strong=True)])


def cable(points, d=2.2, bend=16.):
    """A round wire along these points, for the pictures. It cuts the corners softly and never swings outside of them."""
    pts, edges = [Vector(p) for p in points], []
    here = pts[0]
    for a, corner, b in zip(pts, pts[1:], pts[2:]):
        cut = min(bend, .48 * (corner - a).length, .48 * (b - corner).length)
        into, out = corner + (a - corner).normalized() * cut, corner + (b - corner).normalized() * cut
        edges += [Line(here, into), Bezier(into, corner, out)]
        here = out
    path = Wire(edges + [Line(here, pts[-1])])
    return sweep(Plane(origin=path @ 0, z_dir=path % 0) * Circle(d / 2), path)


def foot(x, y, z=0, d=12, h=3):
    """A rubber foot stuck under z."""
    return rod(x, y, z - h, z, d * .85, d)


def outline(panel, t):
    """What to cut from the sheet: the panel's edge, its round holes and any other openings, as seen at half its thickness."""
    face = section(panel, plane_z=t / 2)
    holes, shapes = [], []
    for w in face.inner_wires():
        edges = w.edges()
        if len(edges) == 1 and edges[0].geom_type == GeomType.CIRCLE:
            c = edges[0].arc_center
            holes.append(dict(x=round(c.X, 2), y=round(c.Y, 2), d=round(2 * edges[0].radius, 2)))
        else:
            shapes.append(trace(w))
    # Recesses, like pilot holes, that don't go all the way through.
    top = section(panel, plane_z=t - .05)
    for w in top.inner_wires():
        e = w.edges()[0]
        if len(w.edges()) == 1 and e.geom_type == GeomType.CIRCLE:
            c, d = e.arc_center, round(2 * e.radius, 2)
            if not any(abs(h['x'] - c.X) < .05 and abs(h['y'] - c.Y) < .05 for h in holes):
                holes.append(dict(x=round(c.X, 2), y=round(c.Y, 2), d=d, blind=True))
    return dict(outline=trace(face.outer_wire()), holes=holes, openings=shapes, thickness=round(t, 2))


def section(shape, plane_z):
    cut = shape.intersect(Pos(0, 0, plane_z) * Face.make_rect(4000, 4000))
    faces = [f for s in (cut if isinstance(cut, (list, tuple)) else [cut]) for f in s.faces()]
    return max(faces, key=lambda f: f.area)


def trace(wire):
    """A wire as points: corners for straight edges, a point every few degrees for the rest."""
    out = []
    for e in wire.order_edges():
        n = 1 if e.geom_type == GeomType.LINE else 12
        for i in range(n):
            p = e @ (i / n)
            out.append([round(p.X, 2), round(p.Y, 2)])
    return out


# ---- The assembly ----------------------------------------------------------------------------------------------

class Assembly:
    """Collects the parts and the building steps, and writes everything that the other scripts read."""

    def __init__(self, name, folder):
        self.name, self.folder, self.parts, self.steps, self.extra = name, Path(folder), [], [], {}

    def add(self, name, shape, what='bought', color='#8C9096', metal=0., rough=.55, alpha=1., lay=None, bom=None, label=None,
            material=None, count=1, group=None, self_tapping=False):
        """what: 'printed', 'sheet' or 'bought'. `lay` turns a printed part so that it lies on the bed. Names are unique."""
        if any(p['name'] == name for p in self.parts):
            raise ValueError(f'There are two parts called {name}')
        self.parts.append(dict(name=name, shape=shape, what=what, color=color, metal=metal, rough=rough, alpha=alpha, lay=lay,
                               bom=bom, label=label or name, material=material, count=count, group=group or name,
                               self_tapping=self_tapping))
        return shape

    def add_feature(self, prefix, feature, colors=None, **kw):
        """Adds what a feature gets fitted with. Screws and inserts take their usual colours."""
        names = []
        for i, (n, s) in enumerate(feature.fit):
            look = dict(color='#C9A24B', metal=.9, rough=.35) if 'insert' in n else dict(color='#1B1C1E', metal=.6, rough=.4) \
                if 'screw' in n else (colors or {}).get(n, {})
            names.append(f'{prefix} {n} {i + 1}')
            self.add(names[-1], s, group=f'{prefix} {n}', label=n, bom=n, **{**look, **kw})
        return names

    def add_driver(self, name, at, dims, **kw):
        for n, s, col, met in driver_solids(dims):
            self.add(f'{name} {n}', at * s, color=col, metal=met, rough=.5, group=name, label=name, **kw)

    def board(self, at, power='usb', output='stereo', name='Zboard_01'):
        """The real board, its two slide switches set to power 'usb' or 'battery' and output 'stereo' or 'mono'."""
        self.extra['board'] = dict(name=name, matrix=[list(r) for r in matrix(at)], power=power, output=output)

    def step(self, title, text, add=(), only=(), hide=(), clear=(), away=None, arrow=None, view=(-35, 25), pose=(0, 0, 0),
             focus=(), zoom=1., callouts=(), tools=()):
        """One picture in the guide. Parts are named by name or by group.

        add: what comes in at this step. It shows bright, `away` from its place: one (x, y, z) in mm, or a dict
        of them by name. arrow: the names that get an arrow to their place, by default all that move. For a group that
        moves as one, name its biggest part. only: show nothing but these, for work on a part of its own. hide and clear: leave out, or draw
        see-through. view: the camera's turn and height in degrees, (0, 0) looks at the front, (180, 0) at the back.
        pose: turns the parts first, (180, 0, 0) lays them on their top. focus: what fills the picture. callouts: dicts
        with `part` or `point`, `label`, and maybe `detail` and `strong`. tools: what to have at hand.
        """
        known = {p['name'] for p in self.parts} | {p['group'] for p in self.parts} | {self.extra.get('board', {}).get('name')}
        named = [*add, *only, *hide, *clear, *focus, *(arrow or ()), *(away if isinstance(away, dict) else ()), *(c['part'] for c in callouts if 'part' in c)]
        lost = [n for n in named if n not in known and n.split('/')[0] not in known]
        if lost:
            raise ValueError(f'Step "{title}" names parts that do not exist: {lost}')
        self.steps.append(dict(title=title, text=text, add=list(add), only=list(only), hide=list(hide), clear=list(clear),
                               away=away or {}, arrow=arrow, view=list(view), pose=list(pose), focus=list(focus), zoom=zoom,
                               callouts=list(callouts), tools=list(tools)))

    def around(self, *names, by=5.):
        """A block around some parts, to cut a test piece with."""
        boxes = [p['shape'].bounding_box() for p in self.parts if p['name'] in names or p['group'] in names]
        if not boxes:
            raise ValueError(f'There are no parts called {names}')
        low = [min(getattr(b.min, c) for b in boxes) - by for c in 'XYZ']
        high = [max(getattr(b.max, c) for b in boxes) + by for c in 'XYZ']
        return block(*low, *high)

    def test_piece(self, *cuts, gap=5., tolerance=.04):
        """print/Test_piece.stl: every fit of the big parts in a small print, to try before them.

        `cuts` are (part, block) pairs, or a part's name for the whole of it. Each piece lies on the bed as its part will.
        """
        lying, x = [], 0.
        for c in cuts:
            name, box = (c, None) if isinstance(c, str) else c
            p = next(p for p in self.parts if p['name'] == name)
            piece = (p['lay'] or Location()) * (p['shape'] & box if box else p['shape'])
            b = piece.bounding_box()
            lying.append(Pos(x - b.min.X, -b.min.Y, -b.min.Z) * piece)
            x += b.size.X + gap
        self.extra['test_piece'] = 'print/Test_piece.stl'
        (self.folder / 'print').mkdir(parents=True, exist_ok=True)
        export_stl(Compound(children=lying), str(self.folder / self.extra['test_piece']), tolerance, .15)

    def save(self, tolerance=.08, angle=.25):
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / 'print').mkdir(exist_ok=True)
        (self.folder / 'step').mkdir(exist_ok=True)
        meshes, rows = [], []
        for p in self.parts:
            v, f = p['shape'].tessellate(tolerance, angle)
            v = np.array([tuple(x) for x in v], float)
            m = zmesh.Mesh(p['name'], v, np.array(f, int), zmesh.srgb(p['color']), p['metal'], p['rough'], p['alpha'])
            meshes.append(m)
            row = {k: x for k, x in p.items() if k not in ('shape', 'lay')}
            row['box'] = np.round(m.box, 3).tolist()
            row['volume_cm3'] = round(p['shape'].volume / 1e3, 3)
            if p['what'] in ('printed', 'sheet'):
                file = p['name'].replace(' ', '_').replace('/', '-')
                flat = (p['lay'] or Location()) * p['shape']
                low = flat.bounding_box().min
                flat = Pos(-low.X, -low.Y, -low.Z) * flat
                export_step(flat, str(self.folder / 'step' / f'{file}.step'))
                export_stl(flat, str(self.folder / 'print' / f'{file}.stl'), tolerance / 2, angle / 2)
                size = flat.bounding_box().size
                row |= {'file': f'print/{file}.stl', 'step': f'step/{file}.step', 'size': [round(x, 2) for x in (size.X, size.Y, size.Z)]}
                if p['what'] == 'sheet':
                    row |= outline(flat, size.Z)
            rows.append(row)
        if 'board' in self.extra:
            m = np.array(self.extra['board']['matrix'])
            levers = []
            for ref, right in (('SW1', self.extra['board']['power'] == 'usb'), ('SW5', self.extra['board']['output'] == 'stereo')):
                to = BOARD['switches'][ref]['lever']
                v, f = (Pos(to['right' if right else 'left'], to['y'], to['z']) * Box(1.43, 2, .82)).tessellate(.1)
                levers.append(zmesh.Mesh(ref + ' lever', np.array([tuple(x) for x in v], float), np.array(f, int), zmesh.srgb('#F2EDE0'), 0, .5, 1.))
            for b in zmesh.load_glb(ASSETS / 'zboard_01.glb') + levers:
                b = b.moved(m)
                b.name = f"{self.extra['board']['name']}/{b.name}"
                meshes.append(b)
        zmesh.save_glb(meshes, self.folder / 'assembly.glb')
        out = dict(name=self.name, units='mm', parts=rows, steps=self.steps, **self.extra)
        json.dump(out, open(self.folder / 'assembly.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
        return out


def matrix(where):
    """A build123d Location as 4 x 4."""
    t = where.wrapped.Transformation()
    return np.array([[t.Value(r, c) for c in range(1, 5)] for r in range(1, 4)] + [[0, 0, 0, 1]])


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'step':
        export_step(board_solid(), sys.argv[2])
        print('wrote', sys.argv[2])
    else:
        sys.exit(__doc__)
