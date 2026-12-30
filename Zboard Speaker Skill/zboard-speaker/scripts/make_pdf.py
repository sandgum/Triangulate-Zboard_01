"""Writes the build guide: a PDF that looks like Z_UI, with the shopping list, every building step and the settings.

    python make_pdf.py PROJECT                         # PROJECT/guide-dark.pdf for screens, guide-light.pdf for paper
    python make_pdf.py PROJECT --theme light --paper Letter
    python make_pdf.py PROJECT --list-words words.json # every fixed text, to translate: save it as PROJECT/words.json

Reads project.json, drivers.json, acoustics.json, bom_priced.json, cad/ (assembly, checks, prints or cuts), renders/ and
firmware.json from the project's folder. references/project-files.md describes them, references/pdf-style.md the look.
"""
import argparse
import datetime
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import stamp
import style
from style import CARD, INSET, ROW, ROW_GAP, TEXT_INSET, Page, backdrop, over, picture

M = 22.                 # around the page, in PDF points
GAP = 9.                # between cards
DPI = 210


def sentence(text):
    """With its full stop, if somebody forgot it."""
    text = text.strip()
    return text + '.' if text and text[-1] not in '.!?…。！？।' else text


class Guide:
    def __init__(self, folder, theme, paper, out):
        self.dir = Path(folder)
        self.p = self.load('project.json') or sys.exit(f'There is no project.json in {folder}')
        self.a = self.load('acoustics.json')
        self.bom = self.load('bom_priced.json')
        self.asm = self.load('cad/assembly.json')
        self.prints, self.cuts, self.checks = (self.load(f'cad/{n}.json') for n in ('prints', 'cuts', 'checks'))
        self.fw = self.load('firmware.json')
        built = (self.asm or {}).get('board') or {}
        for k, ours in (('power', self.p.get('power', 'usb')), ('output', 'stereo' if self.p.get('mode', 'stereo') == 'stereo' else 'mono')):
            if built.get(k, ours) != ours:
                sys.exit(f"project.json says {ours}, but the 3D model was made for {built[k]}. Run enclosure.py and render.py again")
        self.words = self.load('words.json') or {}
        self.used = {}
        drivers = (self.load('drivers.json') or {}).get('drivers', [])
        self.drivers = {d['id']: d for d in drivers}
        self.pics = self.dir / 'renders' / theme
        self.z = Page(out, theme, paper, self.t('{name}: build guide', name=self.p['name']), self.p.get('maker', ''), self.p.get('font'))
        self.k = self.z.k
        self.W = self.z.w - 2 * M
        self.foot = self.z.h - M - 44 * self.k          # where the view bar starts
        self.r = CARD * self.k
        self.gaps, self.more, self.old = [], [], []
        self.model = stamp.model(self.dir / 'cad')

    def load(self, name):
        f = self.dir / name
        return json.load(open(f, encoding='utf-8')) if f.exists() else None

    def t(self, text, **kw):
        """A fixed text, in the user's language if words.json has it."""
        self.used[text] = self.words.get(text, text)
        return self.used[text].format(**kw) if kw else self.used[text]

    # ---- Page furniture ----
    def sheet(self, title, status='', first=None):
        """A new page with one tall card. Returns the y where its content starts."""
        z, k = self.z, self.k
        z.next()
        if first is not None:
            z.c.bookmarkPage(f'tab-{first}')
            z.c.addOutlineEntry(self.tabs[first], f'tab-{first}', 0)
        z.tabs(self.tabs, self.at, self.foot, M, self.W)
        z.card(M, M, self.W, self.foot - GAP - M)
        return self.head(M, M, self.W, title, status)

    def head(self, x, y, w, title, status=''):
        z, k = self.z, self.k
        mid = y + (INSET + ROW / 2) * k
        z.kicker(x + (INSET + TEXT_INSET) * k, mid, title)
        if status:
            z.small(x + w - (INSET + TEXT_INSET) * k, mid, status.upper(), 10, align=1, track=.8)
        return y + (INSET + ROW) * k

    def money(self, v):
        r = self.bom['region']
        zero = r['currency'] in ('JPY', 'KRW', 'VND', 'CLP', 'ISK', 'HUF', 'IDR', 'TWD')
        s = f'{v:,.0f}' if zero else f'{v:,.2f}'
        sign = r.get('symbol') or r['currency'] + ' '
        return s + ' ' + sign.strip() if r.get('symbol_after') else sign + s

    # ---- Cover ----
    def cover(self):
        z = self.z
        z.c.bookmarkPage('tab-0')
        z.c.addOutlineEntry(self.tabs[0], 'tab-0', 0)
        d = min(272., self.z.h * .323)
        s = 1.12                                        # the cover is set like a phone held up close
        bottom = self.foot
        cy = bottom - 18 - d / 2
        z.wheel_at(self.z.w / 2, cy, d, .5, self.t('BUILD'))
        z.tabs(self.tabs, 0, self.foot, M, self.W)
        h = cy - d / 2 - 14 * d / 316 - 24 - M
        r, x, w = CARD * s, M, self.W
        img = self.scene('hero', w, h, light=(.55, .38), foot=.16, area=(w * .13, 12, w * .87, h - 46))
        z.card(x, M, w, h, r, img)
        i = (INSET + TEXT_INSET) * s
        mid = M + (INSET + ROW / 2) * s
        z.kicker(x + i, mid, self.t('Now building'), s)
        sup = {'usb': self.t('15 V USB-C'), 'battery': self.t('Battery')}[self.p.get('power', 'usb')]
        mode = {'stereo': self.t('Stereo'), 'mono': self.t('Mono'), 'twoway': self.t('Mono 2-way')}[self.p.get('mode', 'stereo')]
        z.small(x + w - i, mid, f"{sup} · {mode} · {self.t(self.kind())}".upper(), 10, s, align=1, track=.8, color='ink', alpha=.75)
        y = M + h - INSET * s - ROW * s
        first = self.a['f3'] if self.a else 60
        lo, hi = math.log(20), math.log(20000)
        lit = round((math.log(first) - lo) / (hi - lo) * (style.TICKS - 1))
        z.ticks(x + i, y + 4 * s, w - 2 * i, style.TICKS, first=lit, k=s)
        z.small(x + i, y + (12 + 14) * s, self.t('{hz} Hz', hz=round(first)), 11, s, 'ink', alpha=.7)
        z.small(x + w - i, y + (12 + 14) * s, self.t('20 kHz'), 11, s, 'ink', align=1, alpha=.7)
        d0 = self.drivers.get(self.p.get('driver'), {})
        size = (self.asm or {}).get('size')
        z.text(x + i, y - 18 * s, ' × '.join(f'{v:.0f}' for v in size) + ' mm' if size else '', 13 * s, 'ink', alpha=.6)
        who = (f"{'2 × ' if self.p.get('mode') == 'stereo' else ''}{d0.get('name', '')}") if d0 else self.p.get('tagline', '')
        z.text(x + i, y - 36 * s, z.cut(who, w - 2 * i, 15 * s), 15 * s, 'ink', alpha=.8)
        z.title(x + i, y - 64 * s, self.p['name'], 25, s, width=w - 2 * i)

    def kind(self):
        return {'sealed': 'Sealed', 'ported': 'Ported', 'passive': 'Passive radiator'}[(self.p.get('box') or {}).get('kind', 'sealed')]

    def scene(self, name, w, h, light=(.5, .42), foot=0., area=None):
        """A render on the soft backdrop, as large as it fits in `area` (x, y, w, h in points inside the card)."""
        z = self.z
        W, H = int(w * DPI / 72), int(h * DPI / 72)
        img = backdrop(z, W, H, light)
        f = self.pics / f'{name}.png'
        ax, ay, aw, ah = (int(v * DPI / 72) for v in (area or (0, 0, w, h)))
        self.spot = None
        if f.exists():
            top = Image.open(f)
            if self.asm and top.info.get('model') != stamp.picture(self.dir / 'cad', self.asm, name):
                self.old.append(name)
            edge = np.asarray(top)[..., 3]
            close = max((line > 9).mean() for line in (edge[:, 0], edge[:, -1], edge[0], edge[-1])) > .05
            q = W / top.width if close else min(aw / top.width, ah / top.height)
            size = (max(1, round(top.width * q)), max(1, round(top.height * q)))
            top = top.resize(size, Image.LANCZOS)
            x, y = (0, min(0, ay + (ah - size[1]) // 2)) if close else (ax + (aw - size[0]) // 2, ay + (ah - size[1]) // 2)
            if close:                                   # a close-up runs to the card's edges and fades out under the panel
                a = np.asarray(top).copy()
                fade = np.clip((size[1] - np.arange(size[1])) / (.2 * size[1]), 0, 1)
                a[..., 3] = (a[..., 3] * fade[:, None]).astype(np.uint8)
                top = Image.fromarray(a)
            u, v = max(0, -y), min(size[1], H - y)
            img[y + u:y + v, x:x + size[0]] = over(img[y + u:y + v, x:x + size[0]], top.crop((0, u, size[0], v)))
            self.spot = (x * 72 / DPI, y * 72 / DPI, q * 72 / DPI, np.asarray(top)[::6, ::6, 3] / 255)
        else:
            self.gaps.append(str(f.relative_to(self.dir)))
        if foot:                                        # shade under the title, as over the app's album art
            t = np.clip((np.arange(H) / H - (1 - 2.6 * foot)) / (2.6 * foot), 0, 1)
            a = np.interp(t, [0, .45, 1], z.shade([0, .5, .82], [0, .66, .92]))[:, None, None]
            img = img * (1 - a) + np.array(z.background) * a
        return picture(img)

    # ---- Overview ----
    def overview(self):
        z, k, a = self.z, self.k, self.a
        self.at = 0
        y = self.sheet(self.t('Your speaker'), (self.p.get('region') or {}).get('country', '') if isinstance(self.p.get('region'), dict) else self.p.get('region') or '')
        x, w = M + (INSET + TEXT_INSET) * k, self.W - 2 * (INSET + TEXT_INSET) * k
        if self.p.get('summary'):
            y = z.lines(x, y, self.p['summary'], w, 18.5 * k, lead=1.34) + 16 * k
        facts = []
        if a:
            loudest = max(a['loudest_db'], a.get('custom', {}).get('loudest_db', 0)) if self.fw else a['loudest_db']
            facts += [(self.t('Deepest bass'), f"{a['f3']:.0f}", 'Hz'), (self.t('Loudest at 1 m'), f"{loudest:.0f}", 'dB'),
                      (self.t('Power, each side') if a.get('channels') == 2 else self.t('Power'), f"{a['watts']:.0f}", 'W')]
        if self.asm:
            facts.append((self.t('Air inside'), f"{self.asm.get('air_litres', 0):.1f}", self.t('litres')))
            facts.append((self.t('Width, depth, height'), ' × '.join(f'{v:.0f}' for v in self.asm['size']), 'mm'))
        if self.p.get('weight_kg'):
            facts.append((self.t('Weight'), f"{self.p['weight_kg']:.1f}", 'kg'))
        if self.prints:
            facts.append((self.t('Printing'), f"{self.prints['total']['seconds'] / 3600:.0f}", self.t('hours')))
            facts.append((self.t('Filament'), f"{self.prints['total']['grams']:.0f}", 'g'))
        if self.cuts:
            facts.append((self.t('Panels to cut'), str(sum(len(s['panels']) for s in self.cuts['sheets'])), ''))
        if self.bom:
            more = '+' if any(q.get('state') == 'no price' for q in self.bom['lines']) else ''
            facts.append((self.t('Everything to buy'), self.money(self.bom['total']) + more, ''))
        cols = 3
        for i, (n, v, u) in enumerate(facts):
            size = z.fit(v, w / cols - 30 * k - (z.measure(u, 15 * k) if u else 0), 22 * k, 'Orbitron', least=.55) / k
            z.figure(x + w / cols * (i % cols), y + (i // cols) * 58 * k, n, v, u, size)
        y += math.ceil(len(facts) / cols) * 58 * k + 6
        end = self.foot - GAP - INSET * k
        if a and a.get('curves'):
            z.section(M + INSET * k, y + 6, self.W - 2 * INSET * k, self.t('How loud, and how low'))
            notes = self.p.get('sound_notes') or self.limits()
            lines = sum(len(z.wrap(n, w - 16 * k, 14.5 * k)) for n in notes)
            tall = min(400., end - y - 60 - lines * 14.5 * k * 1.32 - 4 * len(notes))
            self.plot(x, y + 30, w, tall - 8)
            y += 22 + tall + 26
            for n in notes:
                if y + 30 * k > end:
                    break
                z.dot(x + 3 * k, y + 10 * k, 6 * k, 'ink')
                y = z.lines(x + 16 * k, y, n, w - 16 * k, 14.5 * k, 'muted', most=2) + 4

    def limits(self):
        """What the numbers mean, in words."""
        a, out = self.a, []
        out.append({'current': self.t('How loud it gets is up to the power supply: the board takes no more than {a} A from it.', a=f"{a['amps']:g}"),
                    'supply': self.t('How loud it gets is up to the supply voltage: {v} V.', v=f"{a['rail']:g}"),
                    'power': self.t('How loud it gets is up to the driver: it can take {w} W.', w=f"{a['watts']:.0f}")}.get(a['limited_by'], ''))
        if a.get('bass_held_below'):
            out.append(self.t('Below {hz} Hz the cone runs out of travel first, so very loud bass is held back there.', hz=round(a['bass_held_below'])))
        return [v for v in out if v]

    def plot(self, x, y, w, h):
        """The two curves: at one watt, and the most that the driver, the box and the supply allow."""
        z, k, c = self.z, self.k, self.a['curves']
        f, one, most = (np.array(c[n], float) for n in ('f', 'spl', 'most'))
        x0 = np.geomspace(28, 1000, 200)
        f, one, most = x0, np.interp(x0, f, one), np.interp(x0, f, most)
        top = 5 * math.ceil((most.max() + 2) / 5)
        low = top - 50
        px = lambda q: x + w * (np.log(q / 28) / math.log(1000 / 28))          # noqa: E731
        py = lambda q: y + h * (top - np.clip(q, low, top)) / (top - low)       # noqa: E731
        for v in range(int(low), int(top) + 1, 10):
            z.line([(x, py(v)), (x + w, py(v))], 'ink', .5, .10)
            z.small(x + 2, py(v) - 6, f'{v} dB' if v == max(range(int(low), int(top) + 1, 10)) else str(v), 9.5, color='dim')
        for q, name in ((50, '50'), (100, '100'), (200, '200'), (500, '500'), (1000, '1 kHz')):
            z.line([(px(q), y), (px(q), y + h)], 'ink', .5, .10)
            z.small(px(q), y + h + 9, name, 9.5, color='dim', align=1 if q == 1000 else .5)
        area = [(px(a), py(b)) for a, b in zip(f, most)]
        path = z.c.beginPath()
        path.moveTo(area[0][0], z.y(y + h))
        for q in area:
            path.lineTo(q[0], z.y(q[1]))
        path.lineTo(area[-1][0], z.y(y + h))
        path.close()
        z.color('ink', .05)
        z.c.drawPath(path, stroke=0, fill=1)
        z.line(area, 'ink', 2.2 * k)
        z.line([(px(a), py(b)) for a, b in zip(f, one)], 'muted', 1.8 * k, dash=((4 * k, 4 * k), 0))
        # Each name goes to the outer side of its own curve, clear of it over the name's whole width.
        s, mid = 14 * k, x + w * .72
        over = most.max() >= one[np.argmax(most)]
        for name, curve, above, look in ((self.t('The most it plays cleanly'), most, over, dict(color='ink', strong=True)),
                                         (self.t('At 1 watt'), one, not over, dict(color='muted'))):
            half = z.measure(name, s, strong=look.get('strong', False)) / 2 + 6
            under = [py(b) for a, b in zip(f, curve) if abs(px(a) - mid) <= half]
            z.text(mid, min(under) - 7 * k if above else max(under) + s + 4 * k, name, s, look['color'], strong=look.get('strong', False), align=.5)
        f3 = self.a['f3']
        if f3 > 28:
            v = float(np.interp(f3, f, one))
            z.line([(px(f3), py(v)), (px(f3), y + h)], 'ink', 1.2 * k, .5, dash=((2, 3), 0))
            z.dot(px(f3), py(v), 11 * k, 'background', .6)
            z.dot(px(f3), py(v), 7 * k, 'ink')
            text = self.t('{hz} Hz', hz=round(f3))
            lw, lh = z.label_size(text)
            z.label(px(f3) + 10, min(py(v) + 10, y + h - lh - 6), text, strong=True)

    # ---- Buying ----
    def buy(self):
        z, k = self.z, self.k
        b = self.bom
        dates = sorted({o['checked'] for q in b['lines'] for o in [q] if q.get('checked')} or {b.get('checked', '')})
        day = datetime.date.fromisoformat(dates[-1]) if dates and dates[-1] else None
        status = self.t('Prices of {day}', day=f'{day.day} {day:%b %Y}') if day else ''
        names = dict(part=self.t('Drivers and electronics'), hardware=self.t('Hardware'), consumable=self.t('Consumables'), tool=self.t('Tools'))
        rows = []
        for kind, title in names.items():
            lines = [q for q in b['lines'] if q['kind'] == kind]
            if lines:
                rows.append(('section', title))
                rows += [('line', q) for q in lines]
        rows.append(('section', self.t('Total')))
        rows += [('shop', s) for s in b['shops']]
        rows.append(('total', None))
        x, w = M + INSET * k, self.W - 2 * INSET * k
        end = self.foot - GAP - INSET * k
        y, first = None, True
        for n, (kind, q) in enumerate(rows):
            need = (ROW + ROW_GAP) * k + (22 * k if kind == 'section' else 0)
            if y is None or y + need > end:
                y = self.sheet(self.t('What to buy'), status, first=self.at if first else None)
                first = False
            if kind == 'section':
                z.section(x, y + 9 * k, w, q)
                y += 22 * k
            elif kind == 'line':
                have = q.get('have')
                unit = q.get('unit', 'pcs')
                amount = f"{q['need']:g}" if unit == 'pcs' else f"{q['need']:g} {unit}"
                if have:
                    detail = self.t('You need {n}. You have it', n=amount)
                elif q.get('state') == 'no price':
                    detail = self.t('You need {n}. No price found, so it isn\'t in the total', n=amount)
                elif unit == 'pcs' and q.get('pack', 1) == 1:
                    detail = self.t('{n} pieces', n=q['buy']) if q['buy'] != 1 else self.t('1 piece')
                else:
                    size = f"{q.get('pack', 1):g}" if unit == 'pcs' else f"{q.get('pack', 1):g} {unit}"
                    detail = self.t('{n} × pack of {size}, uses {need}', n=q['buy'], size=size, need=amount)
                shop = q.get('shop_name') or ''
                if q.get('state') == 'stock unknown':
                    detail += ' · ' + self.t('ask if it\'s in stock')
                detail = ' · '.join(v for v in (q.get('spec', ''), detail, shop + ' ↗' if shop and q.get('url') else shop) if v)
                y = z.row(x, y, w, q['name'], self.t('In hand') if have else '?' if q.get('state') == 'no price' else self.money(q['cost']), detail=detail, link=q.get('url'))
                if q.get('url') and not have:
                    z.c.linkURL(q['url'], (x, z.y(y - ROW_GAP * k), x + w, z.y(y - (ROW + ROW_GAP) * k)), relative=0)
            elif kind == 'shop':
                ship = self.t('look up the shipping cost') if not q.get('shipping_known') else self.t('{cost} of it shipping', cost=self.money(q['shipping'])) \
                    if q['shipping'] else self.t('free shipping')
                n = sum(v.get('shop') == q['id'] for v in b['lines'])
                y = z.row(x, y, w, q['name'], self.money(q['goods'] + q['shipping']), detail=f"{self.t('{n} things', n=n) if n > 1 else self.t('1 thing')} · {ship}")
            else:
                left = self.t('What is left over is worth {cost}', cost=self.money(b['goods'] - b['used'])) if b.get('used') is not None and b['goods'] - b['used'] > .01 * b['goods'] else ''
                y = z.row(x, y, w, self.t('Everything'), self.money(b['total']), chosen=True, detail=left, strong=True)
        note = self.t('Tap a row to open the shop. Prices and stock change, so look before you order.')
        if y + 24 < end:
            z.lines(x + TEXT_INSET * k, y + 6, note, w - 2 * TEXT_INSET * k, 14 * k, 'muted')

    # ---- Printing or cutting ----
    def make(self):
        self.cut() if self.cuts else self.print_()

    def print_(self):
        z, k, p = self.z, self.k, self.prints
        y = self.sheet(self.t('Print the parts'), p['printer'], first=self.at)
        x, w = M + (INSET + TEXT_INSET) * k, self.W - 2 * (INSET + TEXT_INSET) * k
        facts = [(self.t('Material'), p['material'], ''), (self.t('Layer'), f"{p['layer']:g}", 'mm'), (self.t('Walls'), str(p['walls']), ''),
                 (self.t('Infill'), f"{p['infill']}", '%'), (self.t('Supports'), self.t('On') if p['supports'] else self.t('None'), '')]
        for i, (n, v, u) in enumerate(facts):
            z.figure(x + w / 5 * i, y, n, v, u, 20)
        y += 54 * k
        test = p.get('test')
        first = self.t('Print Test_piece.stl first ({time}). The inserts, the pins and a driver have to fit it, before you start the big parts.',
                       time=f"{test['seconds'] // 3600} h {test['seconds'] % 3600 // 60:02} min") if test else \
            self.t('Print one of the small parts first and try the fits before you start the big ones.')
        tips = self.p.get('print_notes') or [first,
                                             self.t('Don\'t use filament with carbon or metal in it: the antenna sits inside.')]
        parts = p['parts']
        notes = sum(len(z.wrap(t, w - 16 * k, 14.5 * k)) * 14.5 * k * 1.32 + 4 for t in tips)
        cols = 2
        rows = math.ceil(len(parts) / cols)
        top, bottom = y + 4, self.foot - GAP - INSET * k - notes - 10
        gap = 7.
        each = min(200., (bottom - top - gap * (rows - 1)) / rows)
        bw = (self.W - 2 * INSET * k - gap) / cols
        r = self.r - INSET * k
        for i, q in enumerate(parts):
            bx, by = M + INSET * k + (i % cols) * (bw + gap), top + (i // cols) * (each + gap)
            words = 42 * k
            z.card(bx, by, bw, each, r, self.scene('part-' + q['name'].replace(' ', '_').replace('/', '-'), bw, each, area=(10, 8, bw - 20, each - words - 12)))
            ty = by + each - words
            inside = 16 * k
            hours = f"{q['seconds'] // 3600} h {q['seconds'] % 3600 // 60:02} min"
            t = z.small(bx + bw - inside, ty + 9 * k, hours, 11, align=1)
            z.text(bx + inside, ty + 9 * k + z.middle(12.5 * k, 'Orbitron'), z.cut(q['name'], bw - 2 * inside - t - 8, 12.5 * k, 'Orbitron'), 12.5 * k, 'ink', 'Orbitron')
            z.small(bx + inside, ty + 26 * k, ' × '.join(f'{v:.0f}' for v in q['size']) + ' mm', 11)
            if q.get('grams') is not None:
                z.small(bx + bw - inside, ty + 26 * k, f"{q['grams']:.0f} g" if q['grams'] >= 10 else f"{q['grams']:.1f} g", 11, align=1)
        y = top + rows * (each + gap) + 4
        for t in tips:
            z.dot(x + 3 * k, y + 9.6 * k, 6 * k, 'ink')
            y = z.lines(x + 16 * k, y, t, w - 16 * k, 14.5 * k, 'muted') + 4

    def cut(self):
        z, k = self.z, self.k
        x, w = M + (INSET + TEXT_INSET) * k, self.W - 2 * (INSET + TEXT_INSET) * k
        first = True
        for n, s in enumerate(self.cuts['sheets']):
            W, H = s['size']
            y = self.sheet(self.t('Cut the panels'), f"{s['material']} · {s['thickness']:g} mm", first=self.at if first else None)
            first = False
            q = min(w / W, 290 / H)
            sx, sy = x + (w - W * q) / 2, y
            at = lambda p: (sx + p[0] * q, sy + (H - p[1]) * q)                  # noqa: E731
            z.fill((sx, sy, W * q, H * q), 'ink', .05, r=5, edge='ink', edge_alpha=.35, line=.8)
            letters = {}
            for i, p in enumerate(s['panels']):
                letters[p['name']] = chr(65 + i)
                pts = [at(c) for c in p['outline']]
                path = z.c.beginPath()
                path.moveTo(pts[0][0], z.y(pts[0][1]))
                for c in pts[1:]:
                    path.lineTo(c[0], z.y(c[1]))
                path.close()
                z.color('ink', .10)
                z.c.drawPath(path, stroke=0, fill=1)
                for shape in [pts] + [[at(c) for c in o] for o in p['openings']]:
                    z.line(shape, 'ink', 1, close=True)
                for c in p['holes']:
                    cx, cy = at((c['x'], c['y']))
                    if c['d'] * q > 3:
                        z.color('ink', 1, stroke=True)
                        z.c.setLineWidth(.8)
                        z.c.circle(cx, z.y(cy), c['d'] * q / 2, stroke=1, fill=0)
                    else:
                        z.dot(cx, cy, max(1.4, c['d'] * q), 'ink')
                bx, by = at((p['x'], p['y'] + p['h']))
                z.round_button(bx + 13, by + 13, letters[p['name']], 24, strong=True)
            y = sy + H * q + 12
            z.small(sx, y - 3, f'{W:g} mm', 10, color='dim')
            z.small(sx + W * q, y - 3, self.t('{used} of the sheet used', used=f"{s['used']:.0%}"), 10, color='dim', align=1)
            y += 12
            z.section(M + INSET * k, y, self.W - 2 * INSET * k, self.t('Panels'))
            y += 12 * k
            for p in s['panels']:
                info = next(v for v in self.asm['parts'] if v['name'] == p['name'])
                a, b = info['size'][:2]
                big = [c for c in info['holes'] if not c.get('blind')]
                small = [c for c in info['holes'] if c.get('blind')]
                words = [self.holes(d, [c for c in big if c['d'] == d]) for d in sorted({c['d'] for c in big}, reverse=True)]
                words += [self.holes(d, [c for c in small if c['d'] == d]) + ', ' + self.t('not through') for d in sorted({c['d'] for c in small}, reverse=True)]
                if info['openings']:
                    words.append(self.t('{n} openings, see the DXF file', n=len(info['openings'])) if len(info['openings']) > 1 else self.t('1 opening, see the DXF file'))
                left, right = x + 40 * k, x + w
                lines = z.wrap(' · '.join(words) or self.t('No holes'), right - left, 13.5 * k)
                tall = 26 * k + len(lines) * 13.5 * k * 1.3 + 7 * k
                if y + tall > self.foot - GAP - INSET * k:
                    y = self.sheet(self.t('Cut the panels'), f"{s['material']} · {s['thickness']:g} mm")
                z.round_button(x + 14 * k, y + 19 * k, letters[p['name']], 28, strong=True)
                z.text(left, y + 17 * k, p['name'], 13 * k, 'ink', 'Orbitron')
                z.text(right, y + 17 * k, f'{a:g} × {b:g} mm', 14 * k, 'ink', align=1)
                y = z.lines(left, y + 22 * k, ' · '.join(words) or self.t('No holes'), right - left, 13.5 * k, 'muted', lead=1.3) + 9 * k
            if y + 30 < self.foot - GAP - INSET * k:
                z.lines(x, y + 6, self.t('Positions are across/up from the lower left corner of each panel, in mm. The saw cut is counted as {kerf} mm. A DXF file for every sheet is in cad/cut.',
                                         kerf=f"{self.cuts['kerf']:g}"), w, 14 * k, 'muted')

    def holes(self, d, spots):
        """Holes of one size and where they go, without naming each hole of a grid."""
        xs, ys = sorted({round(c['x'], 1) for c in spots}), sorted({round(c['y'], 1) for c in spots})
        steps = {round(b - a, 1) for v in (xs, ys) for a, b in zip(v, v[1:])}
        if len(spots) > 8 and len(spots) == len(xs) * len(ys) and steps and max(steps) - min(steps) < .3:
            return self.t('{n} × Ø{d} in a grid of {a} by {b}, {step} mm apart, the first at {x}/{y}', n=len(spots), d=f'{d:g}', a=len(xs), b=len(ys),
                          step=f'{min(steps):g}', x=f'{xs[0]:g}', y=f'{ys[0]:g}')
        return self.t('{n} × Ø{d} at {spots}', n=len(spots), d=f'{d:g}', spots=', '.join(f"{round(c['x'], 1):g}/{round(c['y'], 1):g}" for c in spots)) if len(spots) <= 12 \
            else self.t('{n} × Ø{d}, see the DXF file', n=len(spots), d=f'{d:g}')

    # ---- Building ----
    def build(self):
        steps = self.asm['steps']
        seen = set()
        group = {}
        for q in self.asm['parts']:
            group.setdefault(q['group'], []).append(q)
            group.setdefault(q['name'], []).append(q)
        tall = (self.foot - GAP - M - GAP) / 2
        for i, s in enumerate(steps):
            if i % 2 == 0:
                self.z.next()
                if i == 0:
                    self.z.c.bookmarkPage(f'tab-{self.at}')
                    self.z.c.addOutlineEntry(self.tabs[self.at], f'tab-{self.at}', 0)
                self.z.tabs(self.tabs, self.at, self.foot, M, self.W)
            count, order = Counter(), []
            for n in s['add']:
                if n == (self.asm.get('board') or {}).get('name') and n not in seen:
                    order.append(n)
                    count[n] = 1
                for q in group.get(n, []):
                    label = q['label']
                    if q['name'] in seen or q['group'].lower().startswith('wire'):
                        continue
                    if label == q['group'] and len(group[q['group']]) > 1:       # one thing of several meshes, like a driver
                        count[label] = 1
                    else:
                        count[label] += 1
                    if label not in order:
                        order.append(label)
            for n in [*s['add'], *s['only']]:
                seen |= {n} | {q['name'] for q in group.get(n, [])}
            self.step(i, s, [(count[n], n) for n in order], M, M + (i % 2) * (tall + GAP), self.W, tall)
        if len(steps) % 2:
            self.before_power(M, M + tall + GAP, self.W, tall)

    def step(self, i, s, parts, x, y, w, h):
        z, k = self.z, self.k
        edge, pad = 11 * k, 15 * k
        pw = w - 2 * edge
        inner = pw - 2 * pad
        body = 18 * k
        lines = z.wrap(s['text'], inner, body)
        foot = bool(parts or s['tools'])
        ph = pad + 36 * k + 9 * k + len(lines) * body * 1.3 + (12 * k + 30 * k if foot else 0) + pad - 2 * k
        name = f'step-{i + 1:02}'
        room = (6., 8., w - 12., h - ph - edge - 10)
        img = self.scene(name, w, h, light=(.5, .36), area=room)
        img = self.glass(img, edge, h - edge - ph, pw, ph, self.r - edge, w)
        z.card(x, y, w, h, self.r, img)
        px, py = x + edge, y + h - edge - ph
        z.outline((px, py, pw, ph), 'ink', z.shade(.16, .12), self.r - edge, .8)
        f = self.pics / f'{name}.json'
        if self.spot and f.exists():
            self.marks(json.load(open(f)), x, y, room)
        mid = py + pad + 18 * k
        z.round_button(px + pad + 18 * k, mid, str(i + 1))
        of = self.t('{i} of {n}', i=i + 1, n=len(self.asm['steps']))
        t = z.text(px + pw - pad, mid + z.middle(15 * k), of, 15 * k, 'muted', align=1)
        z.title(px + pad + 46 * k, mid, self.t(s['title']), 21, width=inner - 46 * k - t - 10)
        ty = z.lines(px + pad, mid + 27 * k, self.t(s['text']), inner, body, lead=1.3)
        if foot:
            cx, cy = px + pad, ty + 12 * k + 15 * k
            right = px + pw - pad
            tools = ' · '.join(self.t(v) for v in s['tools'])
            tw = z.measure(tools, 14 * k) if tools else 0
            for n, label in parts:
                need = z.measure(f'{n} ×', 14 * k, strong=True) + z.measure(label, 14 * k) + 40 * k
                if cx + need > right - (tw + 16 if tw < inner * .6 else 0):
                    break
                cx = z.chip(cx, cy, f'{n} ×' if n > 1 else label, label if n > 1 else '')
            if tools:
                z.text(right, cy + z.middle(14 * k), z.cut(tools, right - cx - 6, 14 * k), 14 * k, 'muted', align=1)

    def glass(self, img, x, y, w, h, r, card):
        """Blurs and tints what lies under a panel, as Liquid Glass does."""
        z = self.z
        q = img.width / card
        a = np.asarray(img, float) / 255
        X, Y, X2, Y2 = (int(round(v * q)) for v in (x, y, x + w, y + h))
        under = a[Y:Y2, X:X2]
        soft = under
        for _ in range(3):
            soft = style.ndimage.uniform_filter(soft, (int(9 * q), int(9 * q), 1), mode='nearest')
        tint = np.array(z.mix('shell', 'ink', z.shade(.055, 0.)))
        soft = soft * .2 + tint * .8
        # Its corners are drawn as a mask four times as fine.
        n = 4
        yy, xx = np.mgrid[0:(Y2 - Y) * n, 0:(X2 - X) * n] / n / q
        dx, dy = np.maximum(r - np.minimum(xx, w - xx), 0), np.maximum(r - np.minimum(yy, h - yy), 0)
        mask = (np.hypot(dx, dy) <= r).reshape(Y2 - Y, n, X2 - X, n).mean((1, 3))[..., None]
        a = a.copy()
        a[Y:Y2, X:X2] = under * (1 - mask) + soft * mask
        return picture(a)

    def marks(self, m, x, y, room):
        """Arrows, outlines and labels over a step's picture."""
        z, k = self.z, self.k
        ox, oy, q, alpha = self.spot
        at = lambda p: (x + ox + p[0] * q, y + oy + p[1] * q)                    # noqa: E731
        arrows = [(at(a['from']), at(a['to'])) for a in m['arrows']]
        for a, b in arrows:
            z.arrow(a, b)
        labels = []
        for c in m['labels']:
            hull = [at(p) for p in c['hull']]
            p = at(c['at'])
            size = max((max(v[i] for v in hull) - min(v[i] for v in hull) for i in (0, 1)), default=0) if len(hull) > 2 else 0
            ring = 0 < size < 62
            labels.append(dict(text=self.t(c['label']), detail=self.t(c['detail']) if c.get('detail') else '', strong=bool(c.get('strong')), at=p,
                               hull=style.grown(hull, 7 * k) if ring else [p], ring=hull if ring else None))
        step = q * 6 * 72 / DPI / (q * 72 / DPI) * 72 / DPI

        def cover(bx, by, bw, bh):
            i0, i1 = (int((v - y - oy) / step) for v in (by, by + bh))
            j0, j1 = (int((v - x - ox) / step) for v in (bx, bx + bw))
            i0, j0 = max(0, i0), max(0, j0)
            part = alpha[i0:max(i0, i1) + 1, j0:max(j0, j1) + 1]
            return float(part.mean()) if part.size else 0.
        X0, Y0, X1, Y1 = x + room[0] + 6, y + room[1] + 6, x + room[0] + room[2] - 6, y + room[1] + room[3] - 2
        dots = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in arrows for t in np.linspace(0, 1, 9)]
        rest = [v for c in labels for v in c['hull']]

        def best(c, others):
            w, h = z.label_size(c['text'], c['detail'])
            top = None
            for a in range(24):
                u = (math.cos(math.radians(15 * a)), math.sin(math.radians(15 * a)))
                reach = max((p[0] - c['at'][0]) * u[0] + (p[1] - c['at'][1]) * u[1] for p in c['hull'])
                for gap in (12, 20, 30, 42, 58, 78, 104, 136, 172):
                    d = max(0, reach) + gap + abs(u[0]) * w / 2 + abs(u[1]) * h / 2
                    bx, by = c['at'][0] + u[0] * d - w / 2, c['at'][1] + u[1] * d - h / 2
                    if bx < X0 or by < Y0 or bx + w > X1 or by + h > Y1:
                        continue
                    cost = gap * .5 + 46 * cover(bx, by, w, h) + (6 if u[1] > .2 else 0)
                    for o in others:
                        if bx < o[0] + o[2] + 6 and o[0] < bx + w + 6 and by < o[1] + o[3] + 5 and o[1] < by + h + 5:
                            cost += 1000
                    cost += 60 * sum(bx - 3 < p[0] < bx + w + 3 and by - 3 < p[1] < by + h + 3 for p in dots)
                    cost += 90 * sum(bx - 3 < p[0] < bx + w + 3 and by - 3 < p[1] < by + h + 3 for p in rest)
                    mid = [(bx + w / 2 + (c['at'][0] - bx - w / 2) * t, by + h / 2 + (c['at'][1] - by - h / 2) * t) for t in (.3, .5, .7, .9)]
                    cost += 200 * sum(o[0] < p[0] < o[0] + o[2] and o[1] < p[1] < o[1] + o[3] for p in mid for o in others)
                    if top is None or cost < top[0]:
                        top = (cost, (bx, by, w, h))
            return top[1] if top else (min(max(c['at'][0] - w / 2, X0), X1 - w), Y0, w, h)
        boxes = {}
        for _ in range(3):
            for i, c in enumerate(labels):
                boxes[i] = best(c, [b for j, b in boxes.items() if j != i])
        for i, c in enumerate(labels):
            bx, by, w, h = boxes[i]
            cx, cy = bx + w / 2, by + h / 2
            dx, dy = c['at'][0] - cx, c['at'][1] - cy
            f = min(w / 2 / abs(dx) if dx else 9e9, h / 2 / abs(dy) if dy else 9e9, 1)
            a = (cx + dx * f, cy + dy * f)
            if c['ring']:
                z.hoop(c['ring'])
                b = min(c['hull'], key=lambda p: (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2)
                z.leader(a, b, dot=False)
            else:
                z.leader(a, c['at'])
        for i, c in enumerate(labels):
            z.label(*boxes[i][:2], c['text'], c['detail'], c['strong'])

    def before_power(self, x, y, w, h):
        z, k = self.z, self.k
        z.card(x, y, w, h)
        ty = self.head(x, y, w, self.t('Before you plug it in'))
        tx, tw = x + (INSET + TEXT_INSET) * k, w - 2 * (INSET + TEXT_INSET) * k
        rows = [self.t('No bare wire sticks out of the green terminals, and none touches its neighbour.'),
                self.t('Nothing metal lies loose in the bay. The metal tab between the terminals carries the supply\'s full voltage.')]
        rows += [self.t('The fuse of 3 A sits in the battery\'s red wire, close to the battery.'), self.t('The battery has its own protection board and charger. The Zboard can\'t charge it.')] \
            if self.p.get('power') == 'battery' else [self.t('Your charger offers 15 V: a USB-C charger of 45 to 100 W with PD. One that only gives 5 V doesn\'t start the board.')]
        rows += [self.t('Both volume buttons click. You need them for updates.')]
        for t in rows:
            z.dot(tx + 3 * k, ty + 12 * k, 6 * k, 'ink')
            ty = z.lines(tx + 18 * k, ty, t, tw - 18 * k, 17.5 * k) + 8 * k

    # ---- Sound ----
    def sound(self):
        z, k = self.z, self.k
        y = self.sheet(self.t('First start'), 'Z_UI', first=self.at)
        x, w = M + (INSET + TEXT_INSET) * k, self.W - 2 * (INSET + TEXT_INSET) * k
        ours = self.fw and (self.a or {}).get('custom')                 # the firmware sets these by itself
        steps = [self.t('Plug it in. The lights come on and it plays a chime.') if self.p.get('power') != 'battery' else self.t('Switch the battery on. The lights come on and it plays a chime.'),
                 self.t('On your phone, pair with Zboard_01 in the Bluetooth settings. That is for the music.'),
                 self.t('Open Z_UI and tap the triangle on the wheel. Pick Zboard_01 App-Control. That is for the controls.')]
        if ours:
            steps.append(self.t('Install the firmware, as the next page shows. Then play something quietly.'))
        elif self.p.get('mode') == 'twoway':
            steps.append(self.t('On the Mode card, set Output to Mono 2-way. Until then the tweeter stays silent. Then play something quietly.'))
        else:
            steps.append(self.t('Play something quietly. It starts at 8% volume.'))
        for i, t in enumerate(steps):
            z.round_button(x + 13 * k, y + 14 * k, str(i + 1), 28)
            y = max(z.lines(x + 38 * k, y + 2 * k, t, w - 38 * k, 17 * k), y + 28 * k) + 6 * k
        app = self.p.get('app_link', 'https://github.com/sandgum/Triangulate-Zboard_01')
        text = self.t("Don't have Z_UI yet? It's here for iPhone and Android:")
        shown = app.split('://')[-1]
        z.text(x + 38 * k, y + 11 * k, text, 14.5 * k, 'muted')
        at = x + 38 * k + z.measure(text, 14.5 * k) + 5 * k
        if at + z.measure(shown, 14.5 * k) > x + w:
            at, y = x + 38 * k, y + 19 * k
        z.text(at, y + 11 * k, shown, 14.5 * k, 'ink', strong=True, link=app)
        y += 24 * k
        s = ours or (self.a or {}).get('settings')
        if not s:
            return
        y += 2
        z.section(M + INSET * k, y + 4, self.W - 2 * INSET * k, self.t('What your firmware sets') if ours else self.t('Settings for this speaker'))
        y += 16
        tall = 236 * k
        gains = [int(v) for v in s.get('eq', [0] * 5)]
        half, col = 12, w / 5
        for i, g in enumerate(gains):
            cx = x + col * (i + .5)
            for row in range(2 * half + 1):
                r = half - row
                level = round(g / 2)
                on = r == 0 or 0 < r <= level or level <= r < 0
                ww = (22 if on else 18) * k
                z.color('tick_active' if on else 'tick_idle', 1 if on else .28)
                z.c.roundRect(cx - ww / 2, z.y(y + tall * row / (2 * half) + 1 * k), ww, 2 * k, .7, stroke=0, fill=1)
            z.small(cx, y + tall + 14 * k, ['60', '250', '1k', '4k', '12k'][i], 10, align=.5)
            z.small(cx, y + tall + 28 * k, f'+{g}' if g > 0 else f'−{-g}' if g < 0 else '0', 11, color='ink', align=.5, strong=True)
        y += tall + 44 * k
        level = lambda v: f'−{abs(v):g} dB' if v else '0 dB'                     # noqa: E731
        mode = dict(stereo='Stereo 1-way', mono='Mono 1-way', twoway='Mono 2-way')[self.p.get('mode', 'stereo')]
        rows = [('Output', mode, '')]
        if s.get('xo'):
            rows.append(('Crossover', f"{s['xo'] / 1000:.1f} kHz", ''))
        rows.append(('Speaker A level', level(s['drv'][0]), ''))
        if self.p.get('mode') != 'mono':
            rows.append(('Speaker B level', level(s['drv'][1]), ''))
        rx, rw = M + INSET * k, self.W - 2 * INSET * k
        z.section(rx, y + 8 * k, rw, self.t('On the Mode card'))
        y += 20 * k
        for n, v, d in rows:
            y = z.row(rx, y, rw, n, v, h=42)
        text = self.t('It sets these the first time it starts, and then leaves them to you.') + ' ' if ours else ''
        text += self.t('At these levels, 100% volume is the most that your power supply and the driver play cleanly. Higher levels only add distortion.')
        text += ' ' + self.t('The equaliser evens out what the box and its front do to the sound. Then measure your room: EQ card, Room.')
        z.lines(x, y + 5, text, w, 15.5 * k, 'muted')

    # ---- Updates ----
    def update(self):
        z, k, fw = self.z, self.k, self.fw
        y = self.sheet(self.t('Install your firmware'), fw['version'] if fw else '', first=self.at)
        x, w = M + (INSET + TEXT_INSET) * k, self.W - 2 * (INSET + TEXT_INSET) * k
        mw = 212.
        left = w - mw - 18
        file = Path(fw['file']).name if fw else 'zboard_01.bin'
        size = f" ({fw['size'] / 1e6:.1f} MB)" if fw and fw.get('size') else ''
        steps = [(self.t('Put the file on your phone'), self.t('{file}: send it with AirDrop, or save it in Files or Downloads.', file=file + size)),
                 (self.t('Connect, and stop the music'), self.t('Open Z_UI and tap the triangle on the wheel. The board has to say Connected.')),
                 (self.t('Hold both volume buttons'), self.t('Keep them down for 3 seconds, until the lights turn amber. You now have 60 seconds.')),
                 (self.t('Choose the file'), self.t('Tap ⋯, then Choose a file…, and pick {file}.', file=file).replace('⋯', '•••')),
                 (self.t('Wait a minute and a half'), self.t('Keep Z_UI open and the speaker on. The board restarts, and Z_UI says Updated.'))]
        top = y
        for i, (a, b) in enumerate(steps):
            z.round_button(x + 16 * k, y + 16 * k, str(i + 1), 32)
            z.title(x + 44 * k, y + 13 * k, a, 17, width=left - 44 * k)
            y = z.lines(x + 44 * k, y + 27 * k, b, left - 44 * k, 16 * k, lead=1.3) + 13 * k
        self.menu(x + w - mw, top + 2, mw, max(y - top - 14 * k, mw * 1.3))
        y = max(y, top + mw * 1.3 + 14 * k)
        y += 2
        if fw:
            text = self.t('If the new version doesn\'t start properly, the board goes back to the old one by itself. Z_UI won\'t replace your version with an official '
                          'one. To return to that, install the official zboard_01.bin in the same way.')
        else:
            text = self.t('You only need this for a firmware of your own. Z_UI finds official updates by itself and installs them when nothing is playing.')
        y = z.lines(x, y, text, w, 15.5 * k, 'muted') + 12 * k
        end = self.foot - GAP - INSET * k
        if fw and fw.get('changes'):
            z.section(M + INSET * k, y, self.W - 2 * INSET * k, self.t('What is new in it'))
            y += 14 * k
            for c in fw['changes']:
                c = c if isinstance(c, dict) else dict(name=c)
                if y + ROW * k > end:
                    break
                z.title(x, y + 10 * k, c['name'], 15, width=w * .72)
                z.small(x + w, y + 10 * k, c.get('where', '').upper(), 10, align=1, track=.8)
                y = z.lines(x, y + 21 * k, sentence(c.get('what', '')), w, 15 * k, 'muted', lead=1.3, most=3) + 11 * k
        y += 4 * k
        rows = [(self.t('There is no Choose a file…'), self.t('The board isn\'t connected. Tap Find boards first.')),
                (self.t('It says that it isn\'t a firmware image'), self.t('Pick {file} itself, not the .zip or .json next to it.', file=file)),
                (self.t('The lights are no longer amber'), self.t('The 60 seconds are over. Hold both buttons again.'))]
        if y + 14 * k + len(rows) * (ROW + ROW_GAP) * k < end:
            z.section(M + INSET * k, y, self.W - 2 * INSET * k, self.t('If it doesn\'t work'))
            y += 14 * k
            for a, b in rows:
                y = z.row(M + INSET * k, y, self.W - 2 * INSET * k, a, detail=b)
        else:
            self.more = rows                            # the last page has room

    def menu(self, x, y, w, h):
        """Z_UI's board sheet on a small phone, with its menu open."""
        z = self.z
        m = w / 390                                     # an iPhone is 390 points wide
        r = 38 * m
        z.fill((x, y, w, h), 'page', r=r)
        f = self.pics / 'board.png'
        top = 30 * m
        if f.exists():
            img = Image.open(f)
            bw = w * .86
            bh = min(bw * img.height / img.width, h - 190 * m)
            z.image(img, (x + (w - bh * img.width / img.height) / 2, y + top, bh * img.width / img.height, bh))
        else:
            self.gaps.append(str(f.relative_to(self.dir)))
        z.outline((x, y, w, h), 'ink', .25, r, .9)
        z.fill((x + w / 2 - 18 * m, y + 6 * m, 36 * m, 5 * m), 'ink', .3, r=2.5 * m)
        i, row = 18 * m, 50 * m
        by = y + h - i - row
        z.text(x + i + 4 * m, by + 20 * m, 'Zboard_01', 16 * m, 'ink', 'Orbitron', track=2 * m)
        z.text(x + i + 4 * m, by + 38 * m, 'Connected', 13 * m, 'muted')
        z.fill((x + w - i - row, by, row, row), 'ink', .1, r=row / 2, edge='ink', edge_alpha=.18, line=.7)
        z.glyph('dots', x + w - i - row / 2, by + row / 2, 24 * m)
        dw = 132 * m
        z.fill((x + w - i - row - 8 * m - dw, by, dw, row), 'ink', .1, r=row / 2, edge='ink', edge_alpha=.18, line=.7)
        z.text(x + w - i - row - 8 * m - dw / 2, by + row / 2 + z.middle(13 * m, 'Orbitron'), 'Disconnect', 13 * m, 'ink', 'Orbitron', align=.5)
        items = [('Check for updates', ''), ('Update automatically', 'on'), ('Choose a file…', 'pick')]
        line = 50 * m
        mw, mh = 268 * m, 34 * m + 3 * line + 8 * m
        mx, my = x + w - i - mw, by - mh - 10 * m
        q = 26 * m
        for grow, a in ((7, .05), (4.5, .07), (2, .10)):
            z.fill((mx - grow * m, my + (6 - grow) * m, mw + 2 * grow * m, mh + 2 * grow * m), 'background', a * z.shade(2.2, 1), r=q + grow * m)
        z.fill((mx, my, mw, mh), z.mix('shell', 'ink', z.shade(.12, 0.)), r=q)
        z.outline((mx, my, mw, mh), 'ink', .16, q, .7)
        z.text(mx + 22 * m, my + 22 * m, 'Firmware', 13 * m, 'muted')
        yy = my + 34 * m
        for text, what in items:
            pick = what == 'pick'
            if pick:
                z.fill((mx + 6 * m, yy + 2 * m, mw - 12 * m, line - 2 * m), 'ink', r=q - 6 * m)
            z.text(mx + 22 * m, yy + line / 2 + z.middle(18 * m), text, 18 * m, 'page' if pick else 'ink', strong=pick)
            if what == 'on':
                z.glyph('check', mx + mw - 28 * m, yy + line / 2, 20 * m)
            yy += line

    # ---- Help ----
    def help(self):
        z, k = self.z, self.k
        y = self.sheet(self.t('If something isn\'t right'))
        x, w = M + (INSET + TEXT_INSET) * k, self.W - 2 * (INSET + TEXT_INSET) * k
        battery = self.p.get('power') == 'battery'
        rows = [(self.t('No lights'), self.t('The small switch SW1 has to be on Battery, and the pack above 9 V. Check the fuse.') if battery else
                 self.t('The charger has to offer 15 V with USB PD, and the small switch SW1 has to be on USB.')),
                (self.t('Lights, but no sound'), self.t('Turn it up in Z_UI, look at the Input card, and check the wires in the green terminals.')),
                (self.t('Thin sound, voices from nowhere'), self.t('One driver has its two wires the wrong way round. Red goes to + on both ends.')),
                (self.t('Hissing or puffing with the bass'), self.t('Air leaks. Press around the drivers, the front and the cable gland while it plays, and seal the place that changes the sound.')),
                (self.t('A buzz on some notes'), self.t('Something is loose and touches: a wire, a screw, a rib. Hold parts with a finger to find it.')),
                (self.t('"Driver levels automatically clamped"'), self.t('The music asked for more than the supply gives, so the board lowered the levels to stay clean. Nothing is broken.')),
                (self.t('Z_UI doesn\'t find the board'), self.t('Switch Bluetooth on and stay within a few metres. Only one phone at a time can control it.'))]
        if self.a and (self.p.get('box') or {}).get('kind') == 'ported':
            rows.insert(4, (self.t('The port whistles'), self.t('Smooth its edges with fine sandpaper, inside and out.')))
        end = self.foot - GAP - (INSET + 78) * k
        for a, b in rows + self.more:
            if y + (23 + 16.5 * 1.3 * len(z.wrap(b, w, 16.5 * k))) * k > end:
                break
            z.title(x, y + 10 * k, a, 17, width=w)
            y = z.lines(x, y + 23 * k, b, w, 16.5 * k, 'muted', lead=1.3) + 13 * k
        y = self.foot - GAP - (INSET + 40) * k
        z.logo(self.z.w / 2, y, 30 * k, alpha=.6)
        z.small(self.z.w / 2, y + 26 * k, self.t('Made for the Zboard_01 · {day}', day=f'{datetime.date.today():%d.%m.%Y}'), 10.5, align=.5, color='dim')

    def write(self):
        parts = [(self.t('Overview'), self.overview)]
        if self.bom:
            parts.append((self.t('Buy'), self.buy))
        if self.cuts or self.prints:
            parts.append((self.t('Cut') if self.cuts else self.t('Print'), self.make))
        if self.asm and self.asm.get('steps'):
            parts.append((self.t('Build'), self.build))
        parts.append((self.t('Sound'), self.sound))
        parts.append((self.t('Update'), self.update))
        self.tabs = [n for n, _ in parts]
        self.cover()
        for i, (_, draw) in enumerate(parts):
            self.at = i
            draw()
        self.help()
        self.z.save()


    def doubts(self):
        """What has to be put right, or said, before somebody builds from this guide."""
        if not self.asm:
            return ['there is no 3D model, so the guide has no steps']
        out, c = [], self.checks
        if not c or c.get('model') != self.model:
            out.append(f"the enclosure {'changed after its check' if c else 'was never checked'}: check_parts.py")
        else:
            out += [f'the enclosure: {q}' for q in c['problems']] + [f'not checked: {q}' for q in c.get('skipped', [])]
        for data, what, tool in ((self.prints, 'the print times and weights', 'slicer.py slice'), (self.cuts, 'the panels to cut', 'cut.py'),
                                 (self.bom, 'the shopping list and the model', 'bom.py')):
            if data and data.get('model') != self.model:
                out.append(f'{what} belong to different versions of it: {tool}')
        if self.old:
            out.append(f"pictures of another version of the model: render.py --only {' '.join(sorted(set(self.old)))}")
        if self.gaps:
            out.append('missing pictures: ' + ', '.join(sorted(set(self.gaps))))
        kinds = {q['what'] for q in self.asm['parts']}
        if 'printed' in kinds and not self.prints and not (self.p.get('printer') or {}).get('service'):
            out.append('no print times and weights: slicer.py slice')
        if 'sheet' in kinds and not self.cuts:
            out.append('no plan for cutting the panels: cut.py')
        if not self.bom:
            out.append('no shopping list with prices: bom.py')
        elif (self.dir / 'bom.json').exists() and self.bom.get('list') != stamp.short((self.dir / 'bom.json').read_bytes()):
            out.append('bom.json changed after it was priced: bom.py')
        if self.fw:
            want = dict(mode=self.p.get('mode', 'stereo'), **((self.a or {}).get('custom') or (self.a or {}).get('settings') or {}))
            if self.fw.get('made_for') and self.fw['made_for'] != want:
                out.append('the firmware was made for other values than those in acoustics.json: firmware.py build')
            if not (self.dir / self.fw['file']).exists():
                out.append(f"{self.fw['file']} isn't in the folder, and the guide tells the reader to install it: firmware.py build")
        return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('project', type=Path)
    p.add_argument('--theme', choices=('dark', 'light', 'both'), default='both')
    p.add_argument('--paper', choices=tuple(style.PAPER))
    p.add_argument('--out', type=Path, help='with one theme: the file to write')
    p.add_argument('--list-words', type=Path)
    a = p.parse_args()
    paper = a.paper or json.load(open(a.project / 'project.json', encoding='utf-8')).get('paper', 'A4')
    for theme in ('dark', 'light') if a.theme == 'both' else (a.theme,):
        out = a.out if a.out and a.theme != 'both' else a.project / f'guide-{theme}.pdf'
        g = Guide(a.project, theme, paper, out)
        g.write()
        print(f'{out}  {g.z.pages} pages, {out.stat().st_size / 1e6:.1f} MB')
        doubts = g.doubts()
        print('  its checks, pictures, prices and firmware all belong to this model' if not doubts else
              '  BEFORE YOU HAND IT OVER:\n' + '\n'.join(f'  - {q}' for q in doubts))
        if g.z.missing:
            print('  letters that no font has:', ' '.join(sorted(g.z.missing)), '- give project.json a "font" that has them')
        if a.list_words:
            json.dump(g.used, open(a.list_words, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
            print('wrote', a.list_words)
            return


if __name__ == '__main__':
    main()
