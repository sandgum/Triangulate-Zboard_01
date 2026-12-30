"""Speaker box maths for a driver on the Zboard_01: response, excursion, port air speed, loudness, panels.

    python acoustics.py check drivers.json                      # are the drivers' numbers consistent?
    python acoustics.py compare drivers.json --litres 5         # every driver in its best boxes
    python acoustics.py design drivers.json ID --litres 5 --box ported --out acoustics.json
    python acoustics.py design drivers.json ID --net 4.62 --fb 66 --port-d 35 --out acoustics.json   # as built
    python acoustics.py panel 220 140 4 petg                    # a wall's resonance, in millimetres
    python acoustics.py room 180 120 95                         # standing waves inside, in millimetres

Lumped Thiele-Small model of every driver in its share of the air, into half space at 1 m, with the same bass on
both sides of a stereo speaker. It holds up to a few hundred hertz. Above that the driver's own response takes over, which
only its maker or a microphone can tell.
"""
import argparse
import json
import math
import sys
from dataclasses import dataclass, field, asdict

import numpy as np

RHO, C = 1.204, 343.2                   # air at 20 C
F = np.geomspace(20, 1000, 241)
FULL_SCALE = 29.5                       # volts, peak: TAS5825M at 0 dB analog gain, which the firmware keeps
SUPPLIES = {                            # rail volts, the board's own current limit
    'usb15': (15.0, 2.10), 'usb20': (20.0, 2.55), '3s': (11.1, 1.30), '4s': (14.8, 1.30), '5s': (18.0, 1.30)}
AMP_EFFICIENCY = .88
ONE_WATT = 10 * math.log10(RHO * C / (2 * math.pi) / 4e-10)     # dB at 1 m from 1 W of sound, into half space
PORT_SPEED = 17.                        # m/s, peak. About Mach .05: above it a port starts to chuff
SMALLEST_STEP = 2                       # the EQ's steps, in dB
SPARE = 1.1                             # x Xmax. A little over it still sounds clean, and makers' figures vary by more
EQ_HZ = (60, 250, 1000, 4000, 12000)


@dataclass
class Driver:
    id: str
    name: str
    fs: float                           # Hz
    qts: float
    vas: float                          # litres
    sd: float                           # cm2
    re: float                           # ohms
    z: float                            # ohms, nominal
    pe: float                           # watts, continuous
    xmax: float                         # mm, one way
    qms: float = 0
    qes: float = 0
    le: float = 0                       # mH
    mms: float = 0                      # g
    cms: float = 0                      # mm/N
    bl: float = 0                       # Tm
    sens: float = 0                     # dB
    sens_at: str = '2.83V'              # or '1W'
    role: str = 'full'                  # full, woofer, tweeter
    low_limit: float = 0                # Hz, the lowest crossover that a tweeter's maker allows
    dims: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    @classmethod
    def read(cls, d):
        d = {k: v for k, v in d.items() if v is not None}
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d and k != 'raw'}
        qms, qes, qts = (float(known.get(k, 0)) for k in ('qms', 'qes', 'qts'))
        if not qts and qms and qes:
            qts = qms * qes / (qms + qes)
        if not qes and qts:
            qms = qms or 5.             # a usual value, and it hardly matters
            qes = qts * qms / (qms - qts)
        if not qms and qes and qts:
            qms = qts * qes / (qes - qts) if qes > qts else 5.
        known |= {'qms': qms, 'qes': qes, 'qts': qts}
        if not known.get('re') and known.get('z'):
            known['re'] = .85 * known['z']
        sd = known.get('sd', 0) * 1e-4
        if not known.get('vas') and sd and known.get('cms'):
            known['vas'] = known['cms'] * 1e-3 * RHO * C * C * sd * sd * 1e3
        missing = [k for k in ('fs', 'qts', 'vas', 'sd', 're', 'z', 'pe', 'xmax') if not known.get(k)]
        if missing and known.get('role') != 'tweeter':
            raise ValueError(f"{known.get('id', '?')}: missing {', '.join(missing)}. Look for the maker's datasheet.")
        for k in ('fs', 'qts', 'vas', 'sd', 're', 'z', 'pe', 'xmax'):
            known.setdefault(k, 0)
        known.setdefault('name', known.get('id', 'driver'))
        known.setdefault('id', known['name'])
        return cls(raw=d, **known)

    # Everything in SI, worked out from the small-signal parameters, so that it agrees with itself.
    @property
    def si(self):
        sd, w = self.sd * 1e-4, 2 * math.pi * self.fs
        cms = self.vas * 1e-3 / (RHO * C * C * sd * sd)
        mms = 1 / (w * w * cms)
        return dict(sd=sd, cms=cms, mms=mms, rms=w * mms / self.qms, bl=math.sqrt(w * mms * self.re / self.qes),
                    re=self.re, le=self.le * 1e-3)

    @property
    def efficiency_db(self):
        """dB at 1 m for 2.83 V, from the parameters."""
        eta = 4 * math.pi ** 2 / C ** 3 * self.fs ** 3 * self.vas * 1e-3 / self.qes
        return ONE_WATT + 10 * math.log10(eta) + 10 * math.log10(8 / self.re)


@dataclass
class Box:
    kind: str                           # sealed, ported, passive
    net: float                          # litres of air, for all drivers that share it
    fb: float = 0                       # Hz, the tuning of a port or passive radiator
    port_area: float = 0                # cm2, all ports together
    port_length: float = 0              # cm
    radiator: dict = field(default_factory=dict)   # fs, mms, sd, xmax, and count
    ql: float = 0                       # losses: 7 for a ported box, 10 for a sealed one


@dataclass
class Team:
    """How many drivers play the bass, how they are wired, and who shares the air."""
    count: int = 1                      # drivers on one of the amplifier's outputs
    series: int = 1                     # of those, how many in a row
    channels: int = 1                   # outputs that play bass: 2 for stereo, since records have their bass on both sides
    chambers: int = 1                   # separate volumes of air. In one chamber, every driver gets only its share

    @property
    def all(self):
        return self.count * self.channels

    @property
    def mates(self):
        return self.all / self.chambers


def simulate(d, box, volts=2.83, f=F, team=Team(), coil=True):
    """One driver of the team in its chamber. `volts` RMS is what one output gives, across `series` drivers."""
    s, w = d.si, 2j * math.pi * np.asarray(f, float)
    series = team.series
    vb = box.net * 1e-3 / team.mates
    cab = vb / (RHO * C * C)
    wb = 2 * math.pi * (box.fb or d.fs * math.sqrt(1 + d.vas * team.mates / box.net))
    leak = (box.ql or (10 if box.kind == 'sealed' else 7)) / (wb * cab)
    inside = w * cab + 1 / leak
    vent = np.zeros_like(w)
    if box.kind == 'ported':
        mass = 1 / (wb * wb * cab)
        vent = 1 / (w * mass + wb * mass / 60)
    elif box.kind == 'passive':
        r = box.radiator
        n, sp = r.get('count', 1) / team.mates, r['sd'] * 1e-4
        cp = 1 / ((2 * math.pi * r['fs']) ** 2 * r['mms'] * 1e-3)
        stiff = 1 / cp + RHO * C * C * sp * sp * n / vb
        mp = stiff / wb ** 2            # the moving mass that gives this tuning
        vent = n * sp * sp / (w * mp + wb * mp / 10 + 1 / (w * cp))
    ze = s['re'] + (w * s['le'] if coil else 0)
    zm = w * s['mms'] + s['rms'] + 1 / (w * s['cms']) + s['sd'] ** 2 / (inside + vent)
    u = s['bl'] * (volts / series) / ze / (zm + s['bl'] ** 2 / ze)
    pressure = -u * s['sd'] / (inside + vent)
    out = -pressure * w * cab * team.all    # what the fronts, the ports and the leaks send out together
    p = RHO * np.abs(w * out) / (2 * math.pi)
    motional = s['bl'] ** 2 / zm
    result = dict(f=np.asarray(f, float), spl=20 * np.log10(np.maximum(p, 1e-12) / 20e-6),
                  x=np.abs(u / w) * math.sqrt(2) * 1e3, z=np.abs(ze + motional) * series / (team.count / series))
    flow = np.abs(pressure * vent) * team.mates
    if box.kind == 'ported' and box.port_area:
        result['air'] = flow * math.sqrt(2) / (box.port_area * 1e-4)
    if box.kind == 'passive':
        result['xp'] = flow * math.sqrt(2) / (np.abs(w) * box.radiator['sd'] * 1e-4 * box.radiator.get('count', 1)) * 1e3
    if len(w) > 2:
        result['delay'] = -np.gradient(np.unwrap(np.angle(w * out)), 2 * math.pi * np.asarray(f, float)) * 1e3
    return result


def shape(d, box, team=Team()):
    """The response's own numbers, without the voice coil's inductance: F3, F10 and the highest hump."""
    r = simulate(d, box, team=team, coil=False)
    level = d.efficiency_db + 20 * math.log10(team.all) - 20 * math.log10(team.series)
    h = r['spl'] - level

    def crossing(db):
        under = np.nonzero(h < db)[0]
        if not len(under):
            return float(F[0])
        i = under[-1]                   # the last frequency from above that is still too quiet
        if i + 1 >= len(F):
            return float('nan')
        t = (db - h[i]) / (h[i + 1] - h[i])
        return float(F[i] * (F[i + 1] / F[i]) ** t)
    return dict(f3=crossing(-3), f6=crossing(-6), f10=crossing(-10), hump=float(h.max()), level=level, delay=float(r['delay'].max()))


def port_length(area, fb, net, flanged=2):
    """Centimetres of port for a tuning. `area` cm2, `net` litres, `flanged` how many of its ends lie in a wall."""
    r = math.sqrt(area / math.pi) * 1e-2
    ends = r * (.85 * flanged + .613 * (2 - flanged))
    return (C * C * area * 1e-4 / (4 * math.pi ** 2 * fb * fb * net * 1e-3) - ends) * 100


def port_tuning(area, length, net, flanged=2):
    r = math.sqrt(area / math.pi) * 1e-2
    ends = r * (.85 * flanged + .613 * (2 - flanged))
    return C / (2 * math.pi) * math.sqrt(area * 1e-4 / ((length * 1e-2 + ends) * net * 1e-3))


def radiator_mass(radiator, fb, net, count=1):
    """Grams that a passive radiator's cone needs in all for a tuning, and grams to add to each."""
    sp = radiator['sd'] * 1e-4
    stiff = (2 * math.pi * radiator['fs']) ** 2 * radiator['mms'] * 1e-3
    stiff += RHO * C * C * sp * sp * radiator.get('count', 1) / (net * 1e-3)
    need = stiff / (2 * math.pi * fb) ** 2 * 1e3
    return need, need - radiator['mms']


def limits(d, supply='usb15', team=Team(), rail=None, amps=None):
    """The most volts, peak, that the amplifier may give this load, and what sets it."""
    v, a = SUPPLIES[supply]
    v, a = rail or v, amps or a
    load = d.z * team.series / (team.count / team.series)
    clip = .945 * v * load / (load + .2)          # .2 ohm of transistors and coils. Fits the datasheet's figures
    per_channel = v * a * AMP_EFFICIENCY / team.channels
    return {'load': load, 'supply': clip, 'current': math.sqrt(2 * load * per_channel),
            'power': math.sqrt(2 * d.pe * team.count * load)}


def loudness(d, box, cap, team=Team()):
    """The loudest it can play at each frequency, and why not louder."""
    r = simulate(d, box, 1 / math.sqrt(2), team=team)    # one volt, peak
    flat = min(cap['supply'], cap['current'], cap['power'])
    ways = {min(('supply', 'current', 'power'), key=cap.get): np.full(len(F), flat), 'excursion': d.xmax / r['x']}
    if 'air' in r:
        ways['port'] = PORT_SPEED / r['air']
    if 'xp' in r and box.radiator.get('xmax'):
        ways['radiator'] = box.radiator['xmax'] / r['xp']
    stack = np.array(list(ways.values()))
    volts = stack.min(0)
    names = np.array(list(ways))[stack.argmin(0)]
    return volts, names, r['spl'] + 20 * np.log10(volts)


def sealed(d, litres, team=Team(), qtc=.707):
    """The chamber for this Qtc, or the biggest allowed. `litres` are for all chambers together."""
    x = (qtc / d.qts) ** 2 - 1
    ideal = d.vas / x * team.mates if x > 0 else float('inf')
    net = min(ideal, litres / team.chambers)
    q = d.qts * math.sqrt(1 + d.vas * team.mates / net)
    return Box('sealed', net), dict(qtc=q, ideal=ideal)


def vented(d, litres, kind='ported', radiator=None, team=Team(), hump=1.):
    """Tries every volume and tuning. A box twice as big has to go at least 8% lower to be worth it."""
    best, most = None, litres / team.chambers
    for net in np.geomspace(min(most, max(.12 * d.vas * team.mates, .04 * most)), most, 26):
        for fb in np.geomspace(.55, 1.9, 44) * d.fs:
            box = Box(kind, net, fb, radiator=radiator or {})
            if kind == 'passive' and radiator_mass(radiator, fb, net)[1] < 0:
                continue                # weight can be added to a cone, not taken off
            s = shape(d, box, team)
            if not s['hump'] <= hump or math.isnan(s['f3']):
                continue
            cost = s['f3'] * net ** .12
            if best is None or cost < best[0]:
                best = cost, box, s
    if best is None and hump < 4:
        return vented(d, litres, kind, radiator, team, hump + 1)
    return best[1] if best else None


def size_port(d, box, cap, team=Team(), longest=None):
    """The smallest port that stays under PORT_SPEED at full level, if its length still fits."""
    longest = longest or 1.1 * (box.net * 1e3) ** (1 / 3)      # cm: about the box's own length
    volts = min(cap['supply'], cap['current'], cap['power']) / math.sqrt(2)
    r = simulate(d, Box('ported', box.net, box.fb, 1.), volts, team=team)
    seen = r['f'] > .85 * box.fb                               # music has little below that
    # Excursion limits the level first, so the port only has to take what the cone can give.
    allowed = np.minimum(1, d.xmax / r['x'])
    want = float((r['air'] * allowed)[seen].max() / PORT_SPEED)
    area = want
    while area > 1 and port_length(area, box.fb, box.net) > longest:
        area *= .97
    return area, port_length(area, box.fb, box.net), want


def peak_filter(f, hz, db, q=1., rate=48000):
    """One band of the board's EQ, in dB, as main/dsp.c computes it."""
    x = np.tan(math.pi * np.asarray(f) / rate) / math.tan(math.pi * hz / rate)
    a = 10 ** (db / 40)
    flat = (1 - x * x) ** 2
    return 10 * np.log10((flat + (a * x / q) ** 2) / (flat + (x / (a * q)) ** 2))


def low_cut(f, hz, rate=48000):
    """The custom firmware's low-cut, as a factor: a fourth-order Butterworth high-pass."""
    r = np.tan(math.pi * np.asarray(f) / rate) / math.tan(math.pi * hz / rate)
    return np.sqrt(r ** 8 / (1 + r ** 8))


def bass_guard(d, box, f3, team=Team()):
    """The custom firmware's bass protection: the lowest low-cut, in Hz, that keeps the cone within Xmax however deep the
    music goes, for full output (29.5 V peak) and every 3 dB under it. 0 where the cone needs none. Then the most volts,
    peak, that are safe behind the highest one."""
    f = np.geomspace(10, 200, 200)
    r = simulate(d, box, FULL_SCALE / math.sqrt(2), f=f, team=team)
    x = r['x'] / d.xmax
    if 'xp' in r and box.radiator.get('xmax'):
        x = np.maximum(x, r['xp'] / box.radiator['xmax'])
    highest = max(20, int(.85 * box.fb if box.kind != 'sealed' else .8 * f3))   # any higher and it is the bass itself that goes
    table = []
    for step in range(11):
        now = x * 10 ** (-3 * step / 20)
        table.append(0 if now.max() <= SPARE else
                     next((hz for hz in range(20, highest) if (now * low_cut(f, hz)).max() <= SPARE), highest))
    while table and not table[-1]:
        table.pop()
    return table, f, x * low_cut(f, highest)


def eq_curve(f, eq):
    """The board's five bands together, in dB."""
    return sum(peak_filter(f, hz, db) for hz, db in zip(EQ_HZ, eq))


def baffle_step(f, width_mm, depth_db=3.):
    """What the bass loses once its waves are longer than the front is wide. 6 dB in free air, about 3 dB in a room."""
    x = np.asarray(f) * width_mm / 115000.
    low = 10 ** (-depth_db / 20)
    return 20 * np.log10(np.sqrt((low * low + x * x) / (1 + x * x)))


def suggest_eq(r, level, width_mm, room=3.):
    """The two lowest bands, in the EQ's own steps, for the flattest bass without asking for much more of it."""
    seen = (F > 45) & (F < 500)
    y = r['spl'] + baffle_step(F, width_mm, room) - level
    best = None
    for a in range(-6, 7, SMALLEST_STEP):
        for b in range(-6, 7, SMALLEST_STEP):
            h = y + peak_filter(F, 60, a) + peak_filter(F, 250, b)
            e = (h - np.median(h[seen & (F > 200)]))[seen]
            cost = float(np.mean(np.where(e > 0, 1.5 * e, e) ** 2)) + .06 * (a * a + b * b)
            if best is None or cost < best[0]:
                best = cost, a, b
    return [best[1], best[2], 0, 0, 0]


def driver_level(volts):
    """The speaker level in Z_UI at which 100% volume gives this many volts, peak."""
    return max(-30, min(0, math.floor(20 * math.log10(volts / FULL_SCALE))))


def check(d):
    """What does not add up in a driver's data."""
    notes, raw, s = [], d.raw, d.si if d.fs and d.vas and d.sd else None

    def off(what, given, worked, share):
        if given and worked and abs(given / worked - 1) > share:
            notes.append(f'{what}: the sheet says {given:.3g}, the other numbers give {worked:.3g}')
    if raw.get('qms') and raw.get('qes'):
        off('Qts', raw.get('qts'), raw['qms'] * raw['qes'] / (raw['qms'] + raw['qes']), .06)
    if s:
        off('Mms (g)', raw.get('mms'), s['mms'] * 1e3, .15)
        off('Cms (mm/N)', raw.get('cms'), s['cms'] * 1e3, .15)
        off('BL (Tm)', raw.get('bl'), s['bl'], .12)
        if raw.get('sens'):
            worked = d.efficiency_db - (0 if d.sens_at == '2.83V' else 10 * math.log10(8 / d.re))
            if abs(raw['sens'] - worked) > 2.5:
                notes.append(f"Sensitivity: the sheet says {raw['sens']:.1f} dB, the parameters give {worked:.1f} dB. Trust the parameters")
        if d.role != 'tweeter' and not .15 < d.qts < 1.6:
            notes.append(f'Qts {d.qts:.2f} is unusual')
        if d.xmax > 15 or d.xmax < .3:
            notes.append(f'Xmax {d.xmax} mm is unusual. Some sheets give it from end to end: halve that')
    if d.z and d.z < 4:
        notes.append(f'{d.z:g} ohm is too low for one output of the Zboard. Two in series, or another driver')
    m = d.dims
    if m.get('frame') and m.get('cutout') and not .7 < m['cutout'] / m['frame'] < .99:
        notes.append(f"A cutout of {m['cutout']:g} mm doesn't suit a frame of {m['frame']:g} mm" + (
            '. Depth and cutout look swapped' if .7 < m.get('depth', 0) / m['frame'] < .99 else '. Look at the maker\'s drawing'))
    if m.get('basket') and m.get('cutout') and m['cutout'] < m['basket'] + .5:
        notes.append(f"The basket is {m['basket']:g} mm wide and won't go through a cutout of {m['cutout']:g} mm. Take {m['basket'] + 1:g} mm")
    if m.get('screw_circle') and m.get('cutout') and m['screw_circle'] <= m['cutout'] + 3:
        notes.append(f"Screws on a circle of {m['screw_circle']:g} mm would fall into the cutout of {m['cutout']:g} mm")
    if m.get('screw_circle') and m.get('frame') and m['screw_circle'] >= m['frame'] and not (m.get('square') or m.get('ears')):
        notes.append(f"The screws lie outside a round frame of {m['frame']:g} mm. It is square (\"square\": true) or has ears (\"ears\": the size across them)")
    for k in ('re', 'le', 'xmax', 'pe', 'qms', 'qes'):
        if not raw.get(k) and d.role != 'tweeter':
            notes.append(f'No {k} in the data')
    if not raw.get('source'):
        notes.append("No link to the datasheet")
    return notes


# Young's modulus in GPa, density in g/cm3. Printed plastics are for solid walls, across the layers' plane.
MATERIALS = {'pla': (3.0, 1.24), 'petg': (2.0, 1.27), 'asa': (2.0, 1.07), 'abs': (2.0, 1.04), 'pc': (2.2, 1.2), 'mdf': (3.5, .75),
             'plywood': (8.0, .68), 'chipboard': (2.5, .65), 'pine': (9.0, .5), 'hardwood': (11., .7), 'acrylic': (3.2, 1.19),
             'hdpe': (.9, .95), 'pvc foam': (.9, .55)}


def panel(a, b, t, material, skin=0, infill=.2):
    """Lowest resonance of a wall held firmly at its edges, Hz. `skin` mm of solid on each side of an infill core."""
    e, rho = MATERIALS[material]
    a, b, h = min(a, b) * 1e-3, max(a, b) * 1e-3, t * 1e-3
    core = max(0, h - 2 * skin * 1e-3) if skin else 0
    stiff = e * 1e9 * (h ** 3 - core ** 3 * (1 - infill ** 2)) / 12 / (1 - .35 ** 2)
    mass = rho * 1e3 * (h - core * (1 - infill))
    k = 22.37 * math.sqrt(1 + .605 * (a / b) ** 2 + (a / b) ** 4)
    return k / (2 * math.pi * a * a) * math.sqrt(stiff / mass)


def standing(w, h, l):
    """First standing wave along each inside dimension, mm, and whether two of them pile up."""
    waves = {n: C / (2 * x * 1e-3) for n, x in (('width', w), ('height', h), ('depth', l))}
    sides = sorted((w, h, l))
    clash = [f'{x:g} and {y:g} mm' for i, x in enumerate(sides) for y in sides[i + 1:]
             if min(abs(y / x - round(y / x)), abs(y / x - 1)) < .06]
    return waves, clash


def crossover(woofer, tweeter, spacing_mm=None):
    """Hz for the board's Linkwitz-Riley filter: where the tweeter is safe and the woofer isn't beaming yet."""
    low = max(1000, tweeter.low_limit or 0, 2 * tweeter.fs)
    radius = math.sqrt(woofer.sd / math.pi) * 1e-2
    high = min(8000, 2 * C / (2 * math.pi * radius))           # ka = 2
    if spacing_mm:
        high = min(high, C / (spacing_mm * 1e-3))
    pick = low if low >= high else min(high, max(low, math.sqrt(low * high)))
    return dict(low=low, high=high, pick=int(round(pick / 100) * 100), fits=low <= high)


def design(d, box, supply, team=Team(), width=120, rail=None, amps=None, tweeter=None, spacing=None):
    cap = limits(d, supply, team, rail, amps)
    notes = []
    if cap['load'] < 4:
        notes.append(f"The load is {cap['load']:g} ohm. The amplifier needs 4 ohm or more")
    s = shape(d, box, team)
    r = simulate(d, box, team=team)
    volts, why, most = loudness(d, box, cap, team)
    flat = min(cap['supply'], cap['current'], cap['power'])
    seen = F >= max(30, .8 * s['f3'])
    held = F[seen & (volts < flat * .99)]
    full = simulate(d, box, flat / math.sqrt(2), team=team)
    worst = float((full['x'] / d.xmax)[seen].max())
    # The level at which music at 100% volume is safe. A boost in the EQ comes on top of a speaker's level: the board only
    # stops at the amplifier's full output. Bass alone may still go over Xmax, so it takes the excursion into account
    # from the lowest note that music usually has, and splits the difference.
    eq = suggest_eq(r, s['level'], width)
    lift = 10 ** (eq_curve(F, eq) / 20)
    top = min(cap['current'], cap['power'], cap['supply'] / max(1, float(lift.max())))
    careful = min(top, float((volts / lift)[F >= max(40, s['f3'])].min()))
    level = driver_level(math.sqrt(careful * top) if worst > 1 else top)

    def heard(level):
        """100% volume with this speaker level: with everything playing, and then at each frequency, as far as the driver can."""
        whole = FULL_SCALE * 10 ** (level / 20)
        return s['level'] + 20 * math.log10(min(flat, whole) / math.sqrt(2) / 2.83), most + 20 * np.log10(np.minimum(volts, whole * lift) / volts)

    loudest, at_each = heard(level)
    if box.kind == 'sealed':
        q = d.qts * math.sqrt(1 + d.vas * team.mates / box.net)
        if q > 1.1:
            notes.append(f'Qtc {q:.2f}: boomy. A bigger box or a driver with a lower Qts sounds tighter')
    else:
        under = simulate(d, box, flat / math.sqrt(2), f=np.array([.6 * box.fb]), team=team)['x'][0] / d.xmax
        if under > 1.5:
            notes.append(f'Below the tuning the cone is on its own: {under:.1f} x Xmax at {.6 * box.fb:.0f} Hz at full level. '
                         "The custom firmware's bass protection stops that")
    result = dict(
        driver=d.id, name=d.name, **asdict(team), supply=supply,
        rail=rail or SUPPLIES[supply][0], amps=amps or SUPPLIES[supply][1],
        box={k: v for k, v in asdict(box).items() if v not in (0, {}, None)},
        f3=round(s['f3'], 1), f6=round(s['f6'], 1), f10=round(s['f10'], 1), hump_db=round(s['hump'], 2),
        level_db=round(s['level'], 1), delay_ms=round(s['delay'], 1),
        watts=round(flat ** 2 / 2 / cap['load'], 1), limited_by=min(('supply', 'current', 'power'), key=cap.get),
        loudest_db=round(loudest, 1),
        loudest_at={str(hz): round(float(np.interp(hz, F, at_each)), 1) for hz in (50, 60, 80, 100, 200)},
        bass_held_below=round(float(held.max()), 0) if len(held) else None,
        excursion_at_full=round(worst, 2),
        settings=dict(drv=level, eq=eq),
        baffle_step_hz=round(115000 / width), notes=notes,
        curves=dict(f=[round(float(x), 1) for x in F[::4]], spl=[round(float(x), 2) for x in r['spl'][::4]],
                    most=[round(float(x), 2) for x in at_each[::4]], why=[str(x) for x in why[::4]],
                    x=[round(float(x), 3) for x in full['x'][::4]], z=[round(float(x), 2) for x in r['z'][::4]]))
    if box.kind == 'sealed':
        result['qtc'] = round(d.qts * math.sqrt(1 + d.vas * team.mates / box.net), 2)
    if box.kind == 'ported' and box.port_area:
        result['port_speed'] = round(float((simulate(d, box, 1 / math.sqrt(2), team=team)['air'] * volts)[F > .85 * box.fb].max()), 1)
        result['port_speed_unlimited'] = round(float(full['air'][F > .85 * box.fb].max()), 1)
    if box.kind == 'passive':
        total, extra = radiator_mass(box.radiator, box.fb, box.net)
        result['radiator_mass_g'] = round(total, 1)
        result['radiator_add_g'] = round(extra, 1)
        result['radiator_x_mm'] = round(float((full['xp'])[seen].max()), 1)
        if extra < 0:
            notes.append(f'The passive radiator is {-extra:.1f} g too heavy for {box.fb:.0f} Hz. Tune lower, or take a lighter one')
        if box.radiator.get('xmax') and result['radiator_x_mm'] > box.radiator['xmax']:
            notes.append(f"The passive radiator moves {result['radiator_x_mm']} mm at full level and can do {box.radiator['xmax']} mm")
    if tweeter:
        x = crossover(d, tweeter, spacing)
        result['crossover'] = x
        if not x['fits']:
            notes.append(f"No good crossover: the tweeter needs {x['low']:.0f} Hz or more, the woofer {x['high']:.0f} Hz or less")
        # The amplifier gives volts, so what counts is how loud each one is at the same voltage.
        loud = tweeter.sens + (0 if tweeter.sens_at == '2.83V' else 10 * math.log10(8 / (tweeter.z or 8)))
        gap = loud - s['level'] if tweeter.sens else 0
        safe = driver_level(math.sqrt(2 * (tweeter.pe or 5) * tweeter.z) if tweeter.z else FULL_SCALE)
        result['settings'] |= dict(drv=[level, min(safe, max(-30, round(level - gap)))], xo=x['pick'])
    else:
        result['settings']['drv'] = [level, level]
    # What scripts/firmware.py builds into custom firmware: the same settings, the bass protection, and the level it allows.
    guard, f, x = bass_guard(d, box, s['f3'], team)
    custom = dict(result['settings'], guard=guard)
    if guard:
        up = driver_level(min(top, FULL_SCALE * SPARE / float((x * 10 ** (eq_curve(f, eq) / 20)).max()))) - level
        custom['drv'] = [min(0, a + max(0, up)) for a in result['settings']['drv']]
        if tweeter:
            custom['drv'][1] = min(safe, custom['drv'][1])
    custom['loudest_db'] = round(heard(custom['drv'][0])[0], 1)
    result['custom'] = custom
    return result


def options(d, litres, kinds, supply, team=Team(), radiator=None, width=120, rail=None, amps=None, longest=None):
    out = []
    cap = limits(d, supply, team, rail, amps)
    for kind in kinds:
        if kind == 'sealed':
            box = sealed(d, litres, team)[0]
        elif kind == 'passive' and not radiator:
            continue
        else:
            box = vented(d, litres, kind, radiator, team)
            if box is None:
                continue
            if kind == 'ported':
                box.port_area, box.port_length, want = size_port(d, box, cap, team, longest)
        r = design(d, box, supply, team, width, rail, amps)
        if kind == 'ported' and box.port_area < .8 * want:
            r['notes'].append(f'A port big enough for full level would be too long. This one of {box.port_area:.1f} cm2 lets '
                              f"the bass reach {r['port_speed']:.0f} m/s, and the level at the tuning is held by it")
        if kind == 'ported' and box.port_length < 1:
            r['notes'].append('The port comes out shorter than a wall. Tune lower or make it wider')
        out.append(r)
    return out


def line(r):
    b = r['box']
    tune = f"{b['fb']:.0f} Hz" if 'fb' in b else f"Qtc {r['qtc']}"
    return (f"{r['name'][:30]:30} {b['kind']:8} {b['net']:5.2f} l  {tune:9} F3 {r['f3']:5.1f} Hz  F10 {r['f10']:5.1f} Hz  "
            f"{r['loudest_db']:5.1f} dB, {r['loudest_at']['80']:5.1f} at 80 Hz  {r['watts']:4.1f} W ({r['limited_by']})")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='do', required=True)
    for name in ('check', 'compare', 'design'):
        q = sub.add_parser(name)
        q.add_argument('drivers')
        if name == 'design':
            q.add_argument('id')
            q.add_argument('--tweeter')
            q.add_argument('--spacing', type=float, help='mm between woofer and tweeter centres')
            q.add_argument('--net', type=float, help='litres of air in one chamber, as built')
            q.add_argument('--fb', type=float)
            q.add_argument('--port-d', type=float, help='mm, inside, or --port-area for a slot')
            q.add_argument('--port-area', type=float, help='cm2')
            q.add_argument('--port-length', type=float, help='cm. Gives the tuning, in place of --fb')
        if name == 'check':
            continue
        q.add_argument('--litres', type=float, default=5, help='the most air there may be, all chambers together')
        q.add_argument('--box', choices=('auto', 'sealed', 'ported', 'passive'), default='auto')
        q.add_argument('--supply', choices=SUPPLIES, default='usb15')
        q.add_argument('--rail', type=float)
        q.add_argument('--amps', type=float)
        q.add_argument('--channels', type=int, default=2, choices=(1, 2), help='amplifier outputs that play bass: 2 for stereo, 1 for mono and 2-way')
        q.add_argument('--chambers', type=int, default=1, choices=(1, 2), help='2 if each side of a stereo speaker has air of its own')
        q.add_argument('--count', type=int, default=1, help='drivers on one output')
        q.add_argument('--series', type=int, default=1, help='of those, how many in series')
        q.add_argument('--width', type=float, default=120, help="mm, the front's width")
        q.add_argument('--radiator', help='id of a passive radiator in the same file')
        q.add_argument('--longest', type=float, help='cm, the longest port that fits')
        q.add_argument('--out')
    q = sub.add_parser('panel')
    q.add_argument('size', type=float, nargs=3, metavar=('A', 'B', 'T'))
    q.add_argument('material', choices=MATERIALS)
    q.add_argument('--skin', type=float, default=0, help='mm of solid wall on each side of the infill')
    q.add_argument('--infill', type=float, default=.2)
    q = sub.add_parser('room')
    q.add_argument('size', type=float, nargs=3, metavar=('W', 'H', 'D'))
    a = p.parse_args()

    if a.do == 'panel':
        hz = panel(*a.size, a.material, a.skin, a.infill)
        print(f'{hz:.0f} Hz. ' + ('Fine.' if hz > 350 else 'Too low, it will sing along: add a brace across the middle, or make it thicker.'))
        return
    if a.do == 'room':
        waves, clash = standing(*a.size)
        print(', '.join(f'{k} {v:.0f} Hz' for k, v in waves.items()))
        for c in clash:
            print(f'{c} share a resonance. Change one of them by a tenth or more.')
        return
    rows = json.load(open(a.drivers))
    rows = rows['drivers'] if isinstance(rows, dict) else rows
    every = {x['id']: x for x in rows}
    if a.do == 'check':
        bad = False
        for x in rows:
            if x.get('role') == 'passive':
                notes = [f'No {k}' for k in ('fs', 'mms', 'sd', 'xmax') if not x.get(k)]
            else:
                try:
                    notes = check(Driver.read(x))
                except ValueError as e:
                    notes, bad = [str(e)], True
            print(f"{x['id']}: " + ('consistent' if not notes else ''))
            for n in notes:
                print('  -', n)
        sys.exit(bad)
    radiator = every[a.radiator] if a.radiator else None
    team = Team(a.count, a.series, a.channels, a.chambers)
    kinds = ('sealed', 'ported', 'passive') if a.box == 'auto' else (a.box,)
    if a.do == 'compare':
        found = []
        for x in rows:
            if x.get('role') in ('tweeter', 'passive'):
                continue
            try:
                found += options(Driver.read(x), a.litres, kinds, a.supply, team, radiator, a.width, a.rail, a.amps, a.longest)
            except ValueError as e:
                print('skipped', e)
        for r in found:
            print(line(r))
            for n in r['notes']:
                print('    -', n)
        result = found
    else:
        d = Driver.read(every[a.id])
        tweeter = Driver.read(every[a.tweeter]) if a.tweeter else None
        if a.net:
            area = a.port_area or (math.pi * (a.port_d / 20) ** 2 if a.port_d else 0)
            fb = port_tuning(area, a.port_length, a.net) if area and a.port_length else a.fb
            kind = a.box if a.box != 'auto' else 'passive' if radiator else 'ported' if fb else 'sealed'
            if kind != 'sealed' and not fb:
                sys.exit('Give --fb, or --port-length with --port-d or --port-area')
            box = Box(kind, a.net, fb or 0, area, a.port_length or (port_length(area, fb, a.net) if area and fb else 0), radiator or {})
            result = design(d, box, a.supply, team, a.width, a.rail, a.amps, tweeter, a.spacing)
        else:
            many = options(d, a.litres, kinds, a.supply, team, radiator, a.width, a.rail, a.amps, a.longest)
            result = min(many, key=lambda r: r['f3'] * r['box']['net'] ** .12)
            if tweeter:
                b = result['box']
                result = design(d, Box(**b), a.supply, team, a.width, a.rail, a.amps, tweeter, a.spacing)
        print(line(result))
        shown = {k: v for k, v in result.items() if k != 'curves'}
        print(json.dumps(shown, indent=1))
    if a.out:
        json.dump(result, open(a.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
